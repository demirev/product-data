"""Launches in the four quadrants of Abernathy and Clark (1985), by technology wave and by
type of sender -> launches.parquet, waves.csv, senders.csv.

Launches are those of 18-isolation-vs-differentiation/launches.parquet. A new need is high
isolation, a new technology high differentiation (both as defined there). A measure is high
when the launch is above the measure's quantile Q among the sample's launches of the same
calendar year that have it, under two rules: `median` (Q 0.5) and `q75` (Q 0.75). The
quadrants are:
  incremental    isolation low, differentiation low
  niche          isolation high, differentiation low
  revolutionary  isolation low, differentiation high
  architectural  isolation high, differentiation high
  no peers       no differentiation: no earlier launch of another sender within need
                 distance 0.4

Waves are the narrow series of 03-tech-waves/wave_terms.py matched in the release
(`waves` of 08-need-map/releases.parquet). A launch counts in every wave it matches. Extra
rows: `ai_classifier` (the AI classifier's flag), `none` (no narrow series matched) and
`all`. Sender groups: `public` (listed, private, unknown), `releases_prior` (the sender's
earlier releases), `age` (years since founding), `revenue` (SEC filers only).

waves.csv and senders.csv, per group, rule and category: n (the group's launches), senders,
  share (% of the group's launches in the category), lo, hi (95% from BOOT bootstrap
  resamples of senders), share_all (% of all launches in the category), diff (share minus
  share_all, points), ratio (share over share_all, with ratio_lo, ratio_hi), share_years
  (% the group would have in the category with its own mix of years and the all-launch
  shares of each year); senders.csv also has feature
waves_full.csv: the rows of waves.csv followed by the same for the extra series of
  03-tech-waves (EXTRA_SERIES, matched per launch in extra/launches.csv), with non_tech
  (the series is in NON_TECH)
launches.parquet: id, date, uploader_link, isolation, differentiation, peers, quadrant
  (median rule), quadrant_q75, waves (narrow series matched), waves_extra (extra series
  matched), ai, releases_prior, age, public, revenue

The log also compares each wave's shares over all years with those inside its active
window (the half-peak window of the launch series in 03-tech-waves/waves.txt).

    python quadrants.py
"""
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "03-tech-waves"))
from wave_terms import EXTRA_SERIES, NON_TECH  # noqa: E402

BOOT = 500
RULES = {"median": 0.5, "q75": 0.75}
CATS = ["incremental", "niche", "revolutionary", "architectural", "no peers"]
WAVES = ["mobile", "cloud", "saas", "crypto", "iot", "wearables", "xr", "big_data", "printing_3d", "metaverse", "ai", "genai", "agentic"]
GROUPS = {
	"releases_prior": ([-1, 0, 9, 49, np.inf], ["0", "1-9", "10-49", "50+"]),
	"age": ([-1, 5, 20, np.inf], ["0-5", "6-20", "21+"]),
	"revenue": ([-np.inf, 1e8, 1e9, 1e10, np.inf], ["under $100M", "$100M-1B", "$1B-10B", "$10B and over"]),
}

l = pd.read_parquet(HERE.parent / "18-isolation-vs-differentiation" / "launches.parquet",
	columns=["id", "date", "uploader_link", "isolation", "differentiation", "peers", "ai", "releases_prior", "age", "public", "revenue"])
w = pd.read_parquet(HERE.parent / "08-need-map" / "releases.parquet", columns=["id", "waves"])
l = l.merge(w, on="id", how="left")
l["waves"] = l.waves.map(lambda v: [s for s in v if s in WAVES])
x = pd.read_csv(HERE.parent / "03-tech-waves" / "extra" / "launches.csv", usecols=["id", "series"])
l = l.merge(x, on="id", how="left")
l["waves_extra"] = l.pop("series").fillna("").map(lambda v: v.split(";") if v else [])
year = l.date.dt.year
for rule, q in RULES.items():
	hi = {m: l[m] > l.groupby(year)[m].transform("quantile", q) for m in ("isolation", "differentiation")}
	col = "quadrant" if rule == "median" else f"quadrant_{rule}"
	l[col] = np.select([hi["isolation"] & hi["differentiation"], hi["isolation"], hi["differentiation"]], ["architectural", "niche", "revolutionary"], "incremental")
	l.loc[l.differentiation.isna(), col] = "no peers"
l[["id", "date", "uploader_link", "isolation", "differentiation", "peers", "quadrant", "quadrant_q75", "waves", "waves_extra", "ai", "releases_prior", "age", "public", "revenue"]].to_parquet(HERE / "launches.parquet")
print(len(l), "launches,", l.uploader_link.nunique(), "senders", flush=True)

sender = pd.factorize(l.uploader_link)[0]
rng = np.random.default_rng(0)
base = {rule: 100 * l["quadrant" if rule == "median" else f"quadrant_{rule}"].value_counts(normalize=True).reindex(CATS) for rule in RULES}
by_year = {rule: 100 * pd.crosstab(year, l["quadrant" if rule == "median" else f"quadrant_{rule}"], normalize="index").reindex(columns=CATS) for rule in RULES}

def table(masks):
	"""Shares per category with sender bootstrap intervals for each group mask."""
	rows = []
	for key, m in masks.items():
		m = m.to_numpy()
		gs = pd.factorize(sender[m])[0]
		s = gs.max() + 1
		w = rng.multinomial(s, np.full(s, 1 / s), BOOT)
		mix = year[m].value_counts(normalize=True).reindex(by_year["median"].index, fill_value=0)
		for rule in RULES:
			k = pd.Categorical(l.loc[m, "quadrant" if rule == "median" else f"quadrant_{rule}"], CATS).codes
			c = np.zeros((s, len(CATS)))
			np.add.at(c, (gs, k), 1)
			boot = 100 * (w @ c) / (w @ c.sum(1))[:, None]
			share = 100 * c.sum(0) / m.sum()
			lo, hi = np.quantile(boot, [0.025, 0.975], axis=0)
			for j, cat in enumerate(CATS):
				rows.append([*key, rule, m.sum(), s, cat, share[j], lo[j], hi[j], base[rule][cat], mix @ by_year[rule][cat]])
	return rows

COLS = ["group", "rule", "n", "senders", "category", "share", "lo", "hi", "share_all", "share_years"]
masks = {(s,): l.waves.map(lambda v: s in v) for s in WAVES}
masks |= {("ai_classifier",): l.ai, ("none",): l.waves.map(len) == 0, ("all",): pd.Series(True, index=l.index)}
waves = pd.DataFrame(table(masks), columns=COLS)
feats = {k: pd.cut(l[k], e, labels=lab).cat.add_categories("unknown").fillna("unknown") for k, (e, lab) in GROUPS.items()}
feats["public"] = l.public.map({True: "public", False: "private"}).fillna("unknown")
order = {"public": ["public", "private", "unknown"], "releases_prior": GROUPS["releases_prior"][1], "age": GROUPS["age"][1] + ["unknown"], "revenue": GROUPS["revenue"][1]}
senders = pd.DataFrame(table({(f, g): feats[f] == g for f, gs in order.items() for g in gs}), columns=["feature", *COLS])
extra = pd.DataFrame(table({(s,): l.waves_extra.map(lambda v: s in v) for s in EXTRA_SERIES}), columns=COLS)
for t, name in ((waves, "waves"), (senders, "senders"), (extra, "extra")):
	t["diff"] = t.share - t.share_all
	t["ratio"], t["ratio_lo"], t["ratio_hi"] = t.share / t.share_all, t.lo / t.share_all, t.hi / t.share_all
	if name != "extra":
		t.to_csv(HERE / f"{name}.csv", index=False)
full = pd.concat([waves, extra])
full.assign(non_tech=full.group.isin(NON_TECH)).to_csv(HERE / "waves_full.csv", index=False)

pd.set_option("display.width", 250)
print("all-launch shares (%):", {r: b.round(2).to_dict() for r, b in base.items()})
print("high isolation among no-peers launches (median rule):", round((l.isolation > l.groupby(year).isolation.transform("median"))[l.differentiation.isna()].mean(), 3))
print("quadrant shares by year, median rule (%):")
print(by_year["median"].round(1).to_string())
for t, idx in ((waves, ["group"]), (senders, ["feature", "group"])):
	for rule in RULES:
		print(f"\n{rule}: share (%) [95% interval], and ratio to all launches")
		t2 = t[t.rule == rule].assign(cell=lambda d: d.share.round(1).astype(str) + " [" + d.lo.round(1).astype(str) + ", " + d.hi.round(1).astype(str) + "] x" + d.ratio.round(2).astype(str))
		p = t2.pivot(index=idx, columns="category", values="cell")[CATS]
		p.insert(0, "n", t2.groupby(idx, sort=False).n.first())
		print(p.reindex(t2[idx].drop_duplicates().apply(tuple, axis=1) if len(idx) > 1 else t2.group.unique()).to_string())

# Active window check: launch series' half-peak windows
win = {m[1]: (m[2], m[3]) for m in re.finditer(r"^\s*(\w+)\s+launch\s+\S+\s+\S+\s+(\S+)\s+(\S+)", (HERE.parent / "03-tech-waves" / "waves.txt").read_text(), re.M)}
month = l.date.dt.strftime("%Y-%m")
check = []
for s in WAVES:
	m = l.waves.map(lambda v: s in v)
	a = m & (month >= win[s][0]) & (month <= win[s][1])
	check.append([s, *win[s], m.sum(), a.sum(), *(100 * l.quadrant[m].value_counts(normalize=True).reindex(CATS)).round(1), *(100 * l.quadrant[a].value_counts(normalize=True).reindex(CATS)).round(1)])
print("\nmedian rule, all years against the active window (%):")
print(pd.DataFrame(check, columns=["wave", "from", "to", "n", "n_active", *[c[:5] for c in CATS], *[c[:5] + "_act" for c in CATS]]).to_string(index=False))

print("\nmedian rule, share (%) against the share with the group's mix of years:")
for t in (waves, senders):
	print(t[t.rule == "median"].assign(cell=lambda d: d.share.round(1).astype(str) + " / " + d.share_years.round(1).astype(str)).pivot_table(index=[c for c in ("feature", "group") if c in t], columns="category", values="cell", aggfunc="first", sort=False)[CATS].to_string())
