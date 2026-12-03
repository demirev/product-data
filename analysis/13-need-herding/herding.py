"""Herding of launches in need space: whether launches that are close in time serve closer
needs than launches that are far apart in time -> gap.csv, index.csv, clusters.csv,
launches.parquet.

A launch is a release of 08-need-map/releases.parquet with at least one need; its point is
the vector of its first need (07-need-space/emb/<EMB>.parquet). Two launches are close if
their cosine distance is at most the radius. Every count is over pairs of launches from
different senders. A sender is its name with any "Related Links" tail removed, lower-cased
and stripped to letters and digits, so that "ResMed Inc." and the uploader link
"/news/resmed-inc./" are one sender.

Time-gap curve. Pairs are grouped by the number of days between the two launches, in bins
of BIN days. `ratio` is the share of a bin's pairs that are close, over the share of all
pairs that are close. It is 1 at every gap if needs and dates are unrelated.

Herding index. For calendar quarter t, `rate` is the share of close pairs among pairs of
launches both in t. `baseline` is the same share among pairs of one launch in t and one in
the quarter 4, 8 or 12 quarters before t: the same season one to three years earlier, where
the data has those quarters. `index` is rate over baseline; `index_4q` is its mean over t
and the three quarters before it. The first four quarters have no baseline. The null columns are the 2.5% and 97.5% quantiles
of the same statistics when the launches are reassigned to the dates at random, SHUFFLES
times.

Excess share. A launch belongs to the need cluster of its first need
(11-ai-needs/clusters.parquet, named in ai_needs.xlsx), at each number of clusters in
LEVELS. For a cluster and quarter, `share` is the cluster's share of the quarter's
launches and `baseline` its share of the launches in the baseline quarters of the index.

Local excess. For each launch, `near` counts the close launches (radius LOCAL) dated
within WINDOW days of it. `expected` is the number of close launches dated within WINDOW
days of the same date one, two or three years earlier, times the ratio of all launches in
the first window to all launches in those windows. It is missing for a launch with no
launches in those windows.

gap.csv: radius, gap (first day of the bin), pairs, close, ratio
index.csv: quarter (its first day), radius, n, pairs, close, rate, baseline, index, null_lo,
  null_hi, index_4q, null_4q_lo, null_4q_hi
clusters.csv: level, cluster, name, quarter, n, share, baseline
launches.parquet: row (of releases.parquet), id, date, sender (normalised), c<level>, near,
  expected

    python herding.py
"""
from pathlib import Path
from urllib.parse import unquote

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
# Quarters and launches without earlier years have no baseline
np.seterr(invalid="ignore")
EMB = "sentence-transformers__all-mpnet-base-v2"
RADII, BIN, LAGS, SHUFFLES, CHUNK = [0.3, 0.4, 0.5], 7, [4, 8, 12], 200, 1024
LEVELS, LOCAL, WINDOW = [16, 32, 64, 128], 0.4, 45

r = pd.read_parquet(HERE.parent / "08-need-map" / "releases.parquet", columns=["row", "id", "date", "sender", "needs"])
r = r[r.needs.str.len() > 0].sort_values(["date", "id"]).reset_index(drop=True)
r["need"] = r.needs.str[0]
r["sender"] = (r.sender.fillna(r.id).map(unquote).str.replace(r"\s*Related Links.*", "", regex=True)
	.str.replace(r"^/news/|/$", "", regex=True).str.lower().str.replace(r"[^a-z0-9]", "", regex=True))
e = pd.read_parquet(HERE.parent / "07-need-space" / "emb" / f"{EMB}.parquet")
X = np.stack(e.set_index("text").vec.loc[r.need])
N = len(X)
g = pd.factorize(r.sender)[0]
day = (r.date.dt.normalize() - r.date.dt.normalize().min()).dt.days.to_numpy()
quarters = pd.period_range(r.date.min(), r.date.max(), freq="Q")
q = quarters.get_indexer(r.date.dt.to_period("Q"))
Q = len(quarters)
n_q = np.bincount(q)
print(N, "launches,", g.max() + 1, "senders,", quarters[0], "to", quarters[-1], flush=True)

# Close pairs (i before j) at the largest radius, and all pairs of one sender
pairs = []
for c in range(0, N, CHUNK):
	S = X[c:c + CHUNK] @ X.T
	i, j = np.nonzero(S >= 1 - RADII[-1])
	keep = (i + c < j) & (g[i + c] != g[j])
	pairs.append((i[keep] + c, j[keep], 1 - S[i[keep], j[keep]]))
pi, pj, pd_ = (np.concatenate(a) for a in zip(*pairs))
members = pd.Series(np.arange(N)).groupby(g).agg(list)
own = [np.array(m)[np.stack(np.triu_indices(len(m), 1))] for m in members[members.str.len() > 1]]
si, sj = np.concatenate(own, axis=1)
print(len(pi), "pairs within", RADII[-1], "and", len(si), "pairs of one sender", flush=True)

# Pairs at each day gap: all pairs from the daily counts, less the pairs of one sender
per_day = np.bincount(day).astype(float)
at_gap = np.correlate(per_day, per_day, "full")[len(per_day) - 1:]
at_gap[0] = (per_day * (per_day - 1) / 2).sum()
at_gap -= np.bincount(day[sj] - day[si], minlength=len(at_gap))
bins = len(at_gap) // BIN
den = at_gap[:bins * BIN].reshape(bins, BIN).sum(1)
rows = []
for radius in RADII:
	m = pd_ <= radius
	num = np.bincount((day[pj] - day[pi])[m] // BIN, minlength=bins + 1)[:bins]
	rows.append(pd.DataFrame({"radius": radius, "gap": np.arange(bins) * BIN, "pairs": den, "close": num, "ratio": num / den / (m.sum() / at_gap.sum())}))
pd.concat(rows).to_csv(HERE / "gap.csv", index=False)

# base[t, b]: quarter b is a baseline quarter of t
base = np.isin(np.subtract.outer(np.arange(Q), np.arange(Q)), LAGS)
rng = np.random.default_rng(0)
orders = [np.arange(N)] + [rng.permutation(N) for _ in range(SHUFFLES)]
rows = []
for radius in RADII:
	a, b = pi[pd_ <= radius], pj[pd_ <= radius]
	stat = np.empty((len(orders), 2, Q))
	for s, pos in enumerate(orders):
		# A launch at position p takes the quarter of the p-th date
		qs = q[pos]
		close = np.bincount(qs[a] * Q + qs[b], minlength=Q * Q).reshape(Q, Q)
		close = close + close.T
		total = np.outer(n_q, n_q) - np.bincount(qs[si] * Q + qs[sj], minlength=Q * Q).reshape(Q, Q) - np.bincount(qs[sj] * Q + qs[si], minlength=Q * Q).reshape(Q, Q)
		# The diagonal holds each pair of one quarter twice, and each launch paired with itself
		rate = np.diag(close) / (np.diag(total) - n_q)
		stat[s, 0] = rate / ((close * base).sum(1) / (total * base).sum(1))
		stat[s, 1] = pd.Series(stat[s, 0]).rolling(4).mean()
		if s == 0:
			real = [np.diag(total - np.diag(n_q)) // 2, np.diag(close) // 2, rate, rate / stat[s, 0]]
	lo, hi = np.quantile(stat[1:], [0.025, 0.975], axis=0)
	rows.append(pd.DataFrame({"quarter": quarters.to_timestamp(), "radius": radius, "n": n_q, "pairs": real[0], "close": real[1], "rate": real[2], "baseline": real[3],
		"index": stat[0, 0], "null_lo": lo[0], "null_hi": hi[0], "index_4q": stat[0, 1], "null_4q_lo": lo[1], "null_4q_hi": hi[1]}))
pd.concat(rows).to_csv(HERE / "index.csv", index=False)

cl = pd.read_parquet(HERE.parent / "11-ai-needs" / "clusters.parquet").set_index("text")
rows = []
for K in LEVELS:
	r[f"c{K}"] = cl[f"c{K}"].loc[r.need].to_numpy()
	names = pd.read_excel(HERE.parent / "11-ai-needs" / "ai_needs.xlsx", sheet_name=str(K)).set_index(f"c{K}").name
	n = np.bincount(r[f"c{K}"] * Q + q, minlength=K * Q).reshape(K, Q)
	d = pd.DataFrame({"level": K, "cluster": np.repeat(np.arange(K), Q), "name": np.repeat(names.loc[np.arange(K)].to_numpy(), Q), "quarter": np.tile(quarters.to_timestamp(), K),
		"n": n.ravel(), "share": (n / n_q).ravel(), "baseline": ((n @ base.T) / (n_q @ base.T)).ravel()})
	rows.append(d)
pd.concat(rows).to_csv(HERE / "clusters.csv", index=False)

# Windows of each launch: its own, and the same days one to three years earlier
gap = (day[pj] - day[pi])[pd_ <= LOCAL]
a, b = pi[pd_ <= LOCAL], pj[pd_ <= LOCAL]
sgap = day[sj] - day[si]
near = np.bincount(np.r_[a, b][np.tile(gap <= WINDOW, 2)], minlength=N)
window = np.searchsorted(day, day + WINDOW, "right") - np.searchsorted(day, day - WINDOW) - 1 - np.bincount(np.r_[si, sj][np.tile(sgap <= WINDOW, 2)], minlength=N)
ref_near, ref = np.zeros(N), np.zeros(N)
for k in (1, 2, 3):
	# In each pair the second launch is the later one
	ref_near += np.bincount(b[np.abs(gap - 365 * k) <= WINDOW], minlength=N)
	ref += np.searchsorted(day, day - 365 * k + WINDOW, "right") - np.searchsorted(day, day - 365 * k - WINDOW) - np.bincount(sj[np.abs(sgap - 365 * k) <= WINDOW], minlength=N)
r["near"], r["expected"] = near, ref_near * window / ref
r.drop(columns=["needs", "need"]).to_parquet(HERE / "launches.parquet")

i = pd.read_csv(HERE / "index.csv")
print(i.pivot(index="quarter", columns="radius", values=["index", "index_4q"]).round(3).to_string())
print("near", r.near.mean().round(2), "expected", r.expected.mean().round(2))
