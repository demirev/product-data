"""Differentiation, isolation and product variety of launches by the age of their need cluster
-> age.csv, summary.csv, variety.parquet, examples.csv.

Launches are those of 09-need-expansion/launches.parquet, in the clusters of clusters.parquet at
each level of LEVELS. Differentiation is `differentiation_net_<R>`: the mean product distance
to earlier launches of other senders whose need lies within R, net of what their need
distance predicts, missing for a launch without such launches. Isolation is
`isolation_other`, the mean need distance to the 5 nearest launches of other senders in
earlier years. `_rel` versions are the launch's value minus the mean over all launches of its
calendar year; for the sample without AI launches the mean is over non-AI launches.
`differentiation_rel_peers` is differentiation minus the mean over launches of the same
calendar year and bin of `peers_<R>` (PEERS). `differentiation_within` is
`differentiation_rel` minus its mean over the launch's cluster.

A cluster's birth is the date of its first launch. A launch's age is the whole years from
its cluster's birth to its date. `earlier` counts the launches of its cluster dated before
it (ties by id). A launch is an entrant if its sender has no earlier launch in the cluster,
an incumbent otherwise; the sender is the normalised `sender` of 09.

Variety. For a cluster and calendar year with at least MIN_LAUNCHES launches from at least
MIN_SENDERS senders, variety is the mean over pairs of its launches from different senders
of the cosine distance between their product vectors (`what_it_is`, mpnet), minus the mean
product distance of all such pairs at the level with the same need distance (bins of BIN).
Its age is the calendar year minus the cluster's birth year; `variety_rel` is variety minus
the mean over the level's cluster-years of the same calendar year.

Samples: `all clusters`; `born 2013+` (clusters born in 2013 or later), the main sample; the
birth cohorts of COHORTS; and, within born 2013+, `<MIN_SIZE>+ launches` (clusters with at
least MIN_SIZE launches in all), `no AI` (launches the AI classifier does not flag),
`entrants`, `incumbents`, and `peers <bin>`. Intervals are 95% from DRAWS bootstrap
resamples of the level's clusters.

age.csv: level, sample, x (`age` in years, or `earlier` in bins of EARLIER), bin, measure
  (differentiation, isolation and their _rel versions, differentiation_rel_peers,
  differentiation_within, peers (mean `peers_<R>`), entrant (share of launches), variety,
  variety_rel), n (launches or cluster-years with the measure), clusters, mean, lo, hi
summary.csv: level, sample, measure, first (mean at age 0), first_lo, first_hi, late (mean at
  age 5 and over), late_lo, late_hi, diff (first minus late), diff_lo, diff_hi
variety.parquet: level, cluster, year, birth_year, launches, senders, pairs, variety
examples.csv: the EXAMPLES clusters born in EXAMPLE_FROM or later with the most launches, at
  levels 2048 and 8192: level, cluster, birth (date), launches, senders, ai_share, parent
  (name of the 128-level cluster most of its launches lie in), first_need (need of its first
  launch), needs (the NEEDS first needs closest to the cluster's mean, joined by " | ")

    python age.py
"""
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
EMB = "sentence-transformers__all-mpnet-base-v2"
LEVELS, R, DRAWS, SEED = [128, 512, 2048, 8192], 0.4, 500, 0
COHORTS = {"born 2013-2016": (2013, 2016), "born 2017-2020": (2017, 2020), "born 2021+": (2021, 2026)}
EARLIER = ([-1, 0, 2, 9, 29, 99, 299, 999, np.inf], ["0", "1-2", "3-9", "10-29", "30-99", "100-299", "300-999", "1000+"])
PEERS = ([0, 9, 29, 99, np.inf], ["1-9", "10-29", "30-99", "100+"])
MIN_LAUNCHES, MIN_SENDERS, BIN, MIN_SIZE = 5, 3, 0.01, 30
EXAMPLES, EXAMPLE_FROM, NEEDS = 12, 2019, 5
np.seterr(invalid="ignore", divide="ignore")
warnings.filterwarnings("ignore", "All-NaN slice")

l = pd.read_parquet(HERE / "clusters.parquet")
l = l.merge(pd.read_parquet(HERE.parent / "09-need-expansion" / "launches.parquet",
	columns=["id", "sender", "isolation_other", f"peers_{R}", f"differentiation_net_{R}"]), on="id")
l = l.rename(columns={"isolation_other": "isolation", f"peers_{R}": "peers", f"differentiation_net_{R}": "differentiation"})
r = pd.read_parquet(HERE.parent / "08-need-map" / "releases.parquet", columns=["id", "ai", "needs", "what_it_is"])
l = l.merge(r.assign(need=r.needs.str[0])[["id", "ai", "need", "what_it_is"]], on="id").sort_values(["date", "id"]).reset_index(drop=True)
l["year"] = l.date.dt.year
for m in ["differentiation", "isolation"]:
	l[f"{m}_rel"] = l[m] - l.groupby("year")[m].transform("mean")
	l[f"{m}_rel_nonai"] = l[m] - l.year.map(l[~l.ai].groupby("year")[m].mean())
l["peers_bin"] = pd.cut(l.peers.where(l.differentiation.notna()), PEERS[0], labels=PEERS[1])
l["differentiation_rel_peers"] = l.differentiation - l.groupby(["year", "peers_bin"], observed=True).differentiation.transform("mean")
e = pd.read_parquet(HERE.parent / "07-need-space" / "emb" / f"{EMB}.parquet")
vec = dict(zip(e.text, e.vec))
X = np.stack([vec[t] for t in l.need]).astype(np.float32)
P = np.stack([vec[t] for t in l.what_it_is]).astype(np.float32)
X /= np.linalg.norm(X, axis=1, keepdims=True)
P /= np.linalg.norm(P, axis=1, keepdims=True)
snd = pd.factorize(l.sender)[0]
print(len(l), "launches", flush=True)


def curve(cl, b, v, B, W):
	"""Mean of v by bin b (0 to B-1, -1 left out) and its bootstrap draws over clusters cl with weights W."""
	ok = ~np.isnan(v) & (b >= 0)
	K = W.shape[1]
	i = cl[ok] * B + b[ok]
	S = np.bincount(i, v[ok], K * B).reshape(K, B)
	N = np.bincount(i, minlength=K * B).reshape(K, B)
	return N.sum(0), (N > 0).sum(0), S.sum(0) / N.sum(0), (W @ S) / (W @ N)


rng = np.random.default_rng(SEED)
rows, summ, var = [], [], []
for k in LEVELS:
	cl = l[f"c{k}"].to_numpy()
	birth = l.groupby(cl).date.transform("min")
	by = birth.dt.year.to_numpy()
	age = ((l.date - birth).dt.days // 365.25).astype(int).to_numpy()
	earlier = l.groupby(cl).cumcount().to_numpy()
	entrant = ~l.duplicated([f"c{k}", "sender"]).to_numpy()
	ai = l.ai.to_numpy()
	l["differentiation_within"] = l.differentiation_rel - l.groupby(cl).differentiation_rel.transform("mean")
	W = rng.multinomial(k, np.full(k, 1 / k), size=DRAWS).astype(float)
	main = by >= 2013
	size = l.groupby(cl).id.transform("size").to_numpy()
	# Clusters expected to show no launch before 2013 if dates were unrelated to clusters
	pre = (l.year < 2013).mean()
	n = np.bincount(cl)
	print(k, "clusters born 2013+:", np.unique(cl[main]).size, "observed,", round(((1 - pre) ** n[n > 0]).sum()), "expected by chance;",
		"with", MIN_SIZE, "or more launches:", np.unique(cl[main & (size >= MIN_SIZE)]).size, "observed,",
		round(((1 - pre) ** n[n >= MIN_SIZE]).sum()), "expected", flush=True)
	samples = {"all clusters": by > 0, "born 2013+": main, **{c: (by >= a) & (by <= z) for c, (a, z) in COHORTS.items()},
		f"born 2013+, {MIN_SIZE}+ launches": main & (size >= MIN_SIZE), "born 2013+, no AI": main & ~ai, "born 2013+, entrants": main & entrant, "born 2013+, incumbents": main & ~entrant,
		**{f"born 2013+, peers {p}": main & (l.peers_bin == p).to_numpy() for p in PEERS[1]}}
	xs = {"age": (age, [str(a) for a in range(age.max() + 1)]),
		"earlier": (pd.cut(earlier, EARLIER[0], labels=False).astype(int), EARLIER[1])}
	for s, mask in samples.items():
		ms = ["differentiation", "differentiation_rel"]
		if not s.startswith("born 2013+, peers"):
			ms += ["isolation", "isolation_rel"]
		if s in ["all clusters", "born 2013+"]:
			ms += ["differentiation_rel_peers", "peers", "entrant"]
		if s in ["all clusters", "born 2013+", f"born 2013+, {MIN_SIZE}+ launches", "born 2013+, no AI"]:
			ms += ["differentiation_within"]
		for m in ms:
			col = f"{m}_nonai" if s.endswith("no AI") and m.endswith("_rel") else m
			v = np.where(mask, entrant if m == "entrant" else l[col].to_numpy(dtype=float), np.nan)
			for x, (b, labels) in xs.items():
				if x == "earlier" and (s not in ["all clusters", "born 2013+", *COHORTS] or m in ["peers", "entrant"]):
					continue
				n, ncl, mean, D = curve(cl, b, v, len(labels), W)
				rows.append(pd.DataFrame({"level": k, "sample": s, "x": x, "bin": labels, "measure": m, "n": n, "clusters": ncl,
					"mean": mean, "lo": np.nanquantile(D, 0.025, 0), "hi": np.nanquantile(D, 0.975, 0)}))
			if m in ["peers", "entrant"]:
				continue
			n, ncl, mean, D = curve(cl, np.where(age == 0, 0, np.where(age >= 5, 1, -1)), v, 2, W)
			d = D[:, 0] - D[:, 1]
			summ.append({"level": k, "sample": s, "measure": m, "first": mean[0], "first_lo": np.nanquantile(D[:, 0], 0.025),
				"first_hi": np.nanquantile(D[:, 0], 0.975), "late": mean[1], "late_lo": np.nanquantile(D[:, 1], 0.025),
				"late_hi": np.nanquantile(D[:, 1], 0.975), "diff": mean[0] - mean[1], "diff_lo": np.nanquantile(d, 0.025),
				"diff_hi": np.nanquantile(d, 0.975)})

	# Variety: pair counts and product-distance sums by need-distance bin for each cluster-year
	g = l.assign(cl=cl, snd=snd).groupby(["cl", "year"])
	q = g.agg(launches=("id", "size"), senders=("snd", "nunique"))
	q = q[(q.launches >= MIN_LAUNCHES) & (q.senders >= MIN_SENDERS)]
	NB = int(2 / BIN) + 1
	cnt, sm = np.zeros((len(q), NB)), np.zeros((len(q), NB))
	for j, key in enumerate(q.index):
		i = g.indices[key]
		u, w = np.triu_indices(len(i), 1)
		keep = snd[i][u] != snd[i][w]
		u, w = u[keep], w[keep]
		nd = np.clip(1 - (X[i] @ X[i].T)[u, w], 0, 2)
		pdist = 1 - (P[i] @ P[i].T)[u, w]
		bins = np.minimum((nd / BIN).astype(int), NB - 1)
		cnt[j] = np.bincount(bins, minlength=NB)
		sm[j] = np.bincount(bins, pdist, NB)
	f = np.nan_to_num(sm.sum(0) / cnt.sum(0))
	q = q.reset_index().rename(columns={"cl": "cluster"})
	q["pairs"] = cnt.sum(1).astype(int)
	q["variety"] = (sm.sum(1) - cnt @ f) / q.pairs
	q["birth_year"] = q.cluster.map(pd.Series(by, index=cl).groupby(level=0).first())
	q["variety_rel"] = q.variety - q.groupby("year").variety.transform("mean")
	q.insert(0, "level", k)
	var.append(q.drop(columns="variety_rel"))
	vage = (q.year - q.birth_year).to_numpy()
	qcl = q.cluster.to_numpy()
	labels = [str(a) for a in range(vage.max() + 1)]
	for s, (a, z) in {"all clusters": (0, 9999), "born 2013+": (2013, 9999), **COHORTS}.items():
		vm = ((q.birth_year >= a) & (q.birth_year <= z)).to_numpy()
		for m in ["variety", "variety_rel"]:
			v = np.where(vm, q[m].to_numpy(), np.nan)
			n, ncl, mean, D = curve(qcl, vage, v, len(labels), W)
			rows.append(pd.DataFrame({"level": k, "sample": s, "x": "age", "bin": labels, "measure": m, "n": n, "clusters": ncl,
				"mean": mean, "lo": np.nanquantile(D, 0.025, 0), "hi": np.nanquantile(D, 0.975, 0)}))
			n, ncl, mean, D = curve(qcl, np.where(vage == 0, 0, np.where(vage >= 5, 1, -1)), v, 2, W)
			d = D[:, 0] - D[:, 1]
			summ.append({"level": k, "sample": s, "measure": m, "first": mean[0], "first_lo": np.nanquantile(D[:, 0], 0.025),
				"first_hi": np.nanquantile(D[:, 0], 0.975), "late": mean[1], "late_lo": np.nanquantile(D[:, 1], 0.025),
				"late_hi": np.nanquantile(D[:, 1], 0.975), "diff": mean[0] - mean[1], "diff_lo": np.nanquantile(d, 0.025),
				"diff_hi": np.nanquantile(d, 0.975)})
	print(k, "clusters:", int(main.sum()), "launches in clusters born 2013+;", len(q), "cluster-years with variety;",
		"product distance by need distance", np.round(f[[0, 10, 20, 30, 40, 60]], 3), flush=True)

pd.concat(rows).to_csv(HERE / "age.csv", index=False)
s = pd.DataFrame(summ)
s.to_csv(HERE / "summary.csv", index=False)
pd.concat(var).to_parquet(HERE / "variety.parquet", index=False)
with pd.option_context("display.width", 250, "display.max_rows", 500, "display.float_format", "{:.4f}".format):
	print(s[s.measure.isin(["differentiation", "differentiation_rel", "isolation_rel", "variety", "variety_rel", "differentiation_rel_peers"])]
		[["level", "sample", "measure", "first", "late", "diff", "diff_lo", "diff_hi"]].to_string(index=False))

names = pd.read_excel(HERE.parent / "11-ai-needs" / "ai_needs.xlsx", sheet_name="128").set_index("c128").name
ex = []
for k in [2048, 8192]:
	c = f"c{k}"
	t = l.groupby(c).agg(birth=("date", "min"), launches=("id", "size"), senders=("sender", "nunique"), ai_share=("ai", "mean"),
		parent=("c128", lambda v: names[v.mode()[0]]), first_need=("need", "first"))
	t = t[t.birth.dt.year >= EXAMPLE_FROM].nlargest(EXAMPLES, "launches")
	for cid in t.index:
		i = np.flatnonzero(l[c].to_numpy() == cid)
		cen = X[i].mean(0)
		near = pd.unique(l.need.to_numpy()[i][np.argsort(-(X[i] @ cen))])[:NEEDS]
		ex.append({"level": k, "cluster": cid, **t.loc[cid].to_dict(), "needs": " | ".join(near)})
ex = pd.DataFrame(ex)
ex.to_csv(HERE / "examples.csv", index=False)
with pd.option_context("display.width", 250, "display.max_colwidth", 200):
	print(ex.to_string(index=False))
