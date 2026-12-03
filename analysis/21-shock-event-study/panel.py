"""Launch-level panel for the shock event studies, and raw monthly means of each measure
-> panel.parquet, monthly.csv.

Launches are those of 18-isolation-vs-differentiation/launches.parquet (operating
companies, 2012 to 2026), with its sender (`uploader_link`), `releases_prior`, `age`,
`public` and `ai`. Measures:
  isolation_day    mean need distance to the 5 nearest launches of other senders dated on
                   an earlier day (isolation_day.py)
  isolation_lag365 the same against launches dated more than 365 days earlier
  isolation_other  the same against launches dated in earlier calendar years (09)
  percentile       isolation as a percentile of the stock's members, measured like for
                   like (09; own sender included)
  differentiation  `differentiation_net_0.4` of 09: product distance to earlier launches of
                   other senders within 0.4 in need distance, net of what need distance
                   predicts
  differentiation_raw  `differentiation_0.4` of 09, the same without the netting
A launch is COVID-related if its needs, `what_it_is` or header match COVID. `c16` and `c64`
are its need clusters (13-need-herding), named in 11-ai-needs/ai_needs.xlsx.

monthly.csv gives, for each month and group of launches, the mean of each measure with a
95% interval from BOOT bootstrap resamples of the month's senders: month, group, measure,
n, mean, lo, hi. Groups: all, ai, not_ai, covid, not_covid.

panel.parquet: id, date, month, sender, the measures, peers, stock (launches dated on an
  earlier day), ai, covid, releases_prior, age, public, c16, c64, need (the first need),
  what_it_is, header

    python panel.py
"""
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
BOOT = 300
COVID = (r"covid|coronavirus|sars-cov|pandemic|social distanc|\bppe\b|contactless|touchless|touch-free|quarantin|lockdown"
	r"|stay-at-home|work from home|remote work|disinfect|saniti[sz]|face mask|facemask|\bn95\b|ventilator|\bvirus(?:es)?\b")
MEASURES = ["isolation_day", "isolation_lag365", "isolation_other", "percentile", "differentiation", "differentiation_raw"]

l = pd.read_parquet(HERE.parent / "18-isolation-vs-differentiation" / "launches.parquet",
	columns=["id", "date", "uploader_link", "ai", "releases_prior", "age", "public"]).rename(columns={"uploader_link": "sender"})
l = l.merge(pd.read_parquet(HERE.parent / "09-need-expansion" / "launches.parquet",
	columns=["id", "isolation_other", "percentile", "differentiation_net_0.4", "differentiation_0.4", "peers_0.4"])
	.rename(columns={"differentiation_net_0.4": "differentiation", "differentiation_0.4": "differentiation_raw", "peers_0.4": "peers"}), on="id")
l = l.merge(pd.read_parquet(HERE / "isolation_day.parquet", columns=["id", "stock", "isolation_day", "isolation_lag365"]), on="id")
l = l.merge(pd.read_parquet(HERE.parent / "13-need-herding" / "launches.parquet", columns=["id", "c16", "c64"]), on="id")
r = pd.read_parquet(HERE.parent / "08-need-map" / "releases.parquet", columns=["id", "needs", "what_it_is", "header"])
r["need"] = r.needs.str[0]
r["covid"] = (r.needs.str.join(" | ") + " | " + r.what_it_is.fillna("") + " | " + r.header.fillna("")).str.lower().str.contains(COVID)
l = l.merge(r.drop(columns="needs"), on="id").sort_values(["date", "id"]).reset_index(drop=True)
l["month"] = l.date.dt.to_period("M").dt.to_timestamp()
l.to_parquet(HERE / "panel.parquet")
print(len(l), "launches,", l.sender.nunique(), "senders; COVID-related", l.covid.sum(), "; AI", l.ai.sum(), flush=True)

rng = np.random.default_rng(0)
groups = {"all": slice(None), "ai": l.ai, "not_ai": ~l.ai, "covid": l.covid, "not_covid": ~l.covid}
rows = []
for name, sel in groups.items():
	for month, g in l[sel].groupby("month"):
		s = pd.factorize(g.sender)[0]
		w = rng.multinomial(s.max() + 1, np.full(s.max() + 1, 1 / (s.max() + 1)), BOOT)[:, s]
		for m in MEASURES:
			ok = g[m].notna().to_numpy()
			if ok.sum() < 2:
				continue
			v = g[m].to_numpy()[ok]
			with np.errstate(invalid="ignore"):
				rows.append([month, name, m, ok.sum(), v.mean(), *np.nanquantile(w[:, ok] @ v / w[:, ok].sum(1), [0.025, 0.975])])
monthly = pd.DataFrame(rows, columns=["month", "group", "measure", "n", "mean", "lo", "hi"])
monthly.to_csv(HERE / "monthly.csv", index=False)
print(monthly[monthly.group == "all"].pivot(index="month", columns="measure", values="mean").round(4).to_string())
