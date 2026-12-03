"""Penetration of technologies in need space over time -> penetration.csv.

Needs are the 128 need clusters of 11-ai-needs (clusters.parquet). A launch belongs to a
cluster if one of its need statements does; launches come from 08-need-map/releases.parquet.
Technologies are the AI classifier's flag (`ai_model`) and the narrow keyword series of
03-tech-waves (the `waves` column). Each technology's wave starts in the first month in
which its launch rate is at least half its peak (03-tech-waves/waves.txt, launch group);
`ai_model` takes the start of `ai`.

For each centred 12-month window lying wholly inside the data, from the sixth month before
the centre to the fifth after, a cluster is penetrated at level k if it has at least MIN
launches in the window and at least a share k of them match the technology.

penetration.csv: technology, k, month (window centre), onset (wave start),
  years (month minus onset, in years), penetrated (clusters), share (penetrated over all
  clusters), judged (clusters with at least MIN launches in the window)
penetration_full.csv: the same for these technologies and the extra series of
  03-tech-waves (EXTRA_SERIES, matched per launch in extra/launches.csv), with non_tech
  (the series is in NON_TECH). Extra series have no onset, so onset and years are empty.

    python penetration.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "03-tech-waves"))
from wave_terms import EXTRA_SERIES, NON_TECH  # noqa: E402

K, MIN = [0.2, 0.5], 10

r = pd.read_parquet(HERE.parent / "08-need-map" / "releases.parquet", columns=["row", "id", "date", "ai", "waves"])
x = pd.read_csv(HERE.parent / "03-tech-waves" / "extra" / "launches.csv", usecols=["id", "series"])
r = r.merge(x, on="id", how="left")
r["extra"] = r.series.fillna("").str.split(";")
n = pd.read_parquet(HERE.parent / "08-need-map" / "needs.parquet", columns=["row", "text"])
c = pd.read_parquet(HERE.parent / "11-ai-needs" / "clusters.parquet", columns=["text", "c128"])
m = n.merge(c, on="text").drop_duplicates(["row", "c128"]).merge(r, on="row")
m["month"] = m.date.dt.to_period("M")
clusters = c.c128.nunique()

waves = [l.split() for l in open(HERE.parent / "03-tech-waves" / "waves.txt")]
onset = {w[0]: pd.Period(w[4], "M") for w in waves if len(w) == 8 and w[1] == "launch" and not w[0].endswith("_broad")}
onset["ai_model"] = onset["ai"]
member = {s: m.waves.map(lambda h: s in h) for s in onset if s != "ai_model"}
member["ai_model"] = m.ai
member |= {s: m.extra.map(lambda h: s in h) for s in EXTRA_SERIES}

# Months whose launches are all in the data: the first and last months are partial
months = pd.period_range(r.date.min().to_period("M") + 1, r.date.max().to_period("M") - 1, freq="M")
total = m.groupby(["c128", "month"]).size().unstack(fill_value=0).reindex(columns=months, fill_value=0)
# Sum over the window [t-6, t+5], assigned to its centre t
tot = total.T.rolling(12).sum().shift(-5).T.iloc[:, 6:-5]
judged = tot >= MIN
rows = []
for tech, is_tech in member.items():
	hits = m[is_tech].groupby(["c128", "month"]).size().unstack(fill_value=0).reindex(index=total.index, columns=months, fill_value=0)
	hits = hits.T.rolling(12).sum().shift(-5).T.iloc[:, 6:-5]
	for k in K:
		pen = (judged & (hits >= k * tot)).sum()
		rows.append(pd.DataFrame({"technology": tech, "k": k, "month": tot.columns.astype(str), "onset": str(onset.get(tech, "")),
			"years": [(t - onset[tech]).n / 12 if tech in onset else np.nan for t in tot.columns], "penetrated": pen.to_numpy(),
			"share": pen.to_numpy() / clusters, "judged": judged.sum().to_numpy()}))
full = pd.concat(rows)
out = full[full.technology.isin(onset)]
out.to_csv(HERE / "penetration.csv", index=False)
full.assign(non_tech=full.technology.isin(NON_TECH)).to_csv(HERE / "penetration_full.csv", index=False)
print(out[out.month == out.month.max()].sort_values(["k", "share"]).to_string(index=False))
peak = full.groupby(["technology", "k"]).penetrated.max().unstack().sort_values([0.5, 0.2], ascending=False)
print("\nmost clusters penetrated in any window, all series:")
print(peak.assign(non_tech=peak.index.isin(NON_TECH)).to_string())
