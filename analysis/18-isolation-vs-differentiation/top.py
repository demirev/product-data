"""Who makes the most isolated and the most differentiated launches -> top.csv, top_pooled.csv.

Launches are those of launches.parquet (correlates.py). A launch is top for a measure when
it is in the top decile of that measure among the launches of its calendar year that have
it. Senders are grouped by how established they are at the launch: by earlier releases
(GROUPS) and by age, where age is known.

top.csv, per feature, group, year and measure: n (the group's launches), top (its top
  launches), share_top (its share of the year's top launches, %), share_all (its share of
  the year's launches, %)
top_pooled.csv, per feature, group and measure over all years: n, top, rate (% of the
  group's launches that are top; 10 for every group if the measure is unrelated to the
  grouping), lo, hi (95% from BOOT bootstrap resamples of senders)

    python top.py
"""
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
BOOT = 500
GROUPS = {
	"releases_prior": ([-1, 0, 9, 49, np.inf], ["0", "1-9", "10-49", "50+"]),
	"age": ([-1, 5, 20, np.inf], ["0-5", "6-20", "21+"]),
}

l = pd.read_parquet(HERE / "launches.parquet", columns=["date", "uploader_link", "isolation", "differentiation", "releases_prior", "age"])
l["year"] = l.date.dt.year
rng = np.random.default_rng(0)
rows, pooled = [], []
for m in ("isolation", "differentiation"):
	d = l.dropna(subset=m).copy()
	d["top"] = d.groupby("year")[m].rank(pct=True) > 0.9
	for f, (edges, labels) in GROUPS.items():
		d["group"] = pd.cut(d[f], edges, labels=labels)
		g = d.dropna(subset="group").groupby(["year", "group"], observed=True).agg(n=("top", "size"), top=("top", "sum")).reset_index()
		g["share_top"] = 100 * g.top / g.groupby("year").top.transform("sum")
		g["share_all"] = 100 * g.n / g.groupby("year").n.transform("sum")
		rows.append(g.assign(feature=f, measure=m))
		for lab, s in d.dropna(subset="group").groupby("group", observed=True):
			gs = pd.factorize(s.uploader_link)[0]
			w = rng.multinomial(gs.max() + 1, np.full(gs.max() + 1, 1 / (gs.max() + 1)), BOOT)[:, gs]
			pooled.append([f, lab, m, len(s), s.top.sum(), 100 * s.top.mean(), *np.quantile(100 * w @ s.top.to_numpy() / w.sum(1), [0.025, 0.975])])
rows = pd.concat(rows)[["feature", "group", "year", "measure", "n", "top", "share_top", "share_all"]]
rows.to_csv(HERE / "top.csv", index=False)
pooled = pd.DataFrame(pooled, columns=["feature", "group", "measure", "n", "top", "rate", "lo", "hi"])
pooled.to_csv(HERE / "top_pooled.csv", index=False)
print(pooled.round(2).to_string(index=False))
print(rows[rows.feature == "releases_prior"].pivot(index="year", columns=["measure", "group"], values="share_top").round(1).to_string())
print(rows[(rows.feature == "releases_prior") & (rows.measure == "isolation")].pivot(index="year", columns="group", values="share_all").round(1).to_string())
