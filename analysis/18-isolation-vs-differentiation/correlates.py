"""Isolation and differentiation of launches by features of the launch and its sender
-> launches.parquet, bins.csv.

Launches are those of 09-need-expansion/launches.parquet with an isolation, sent by an
operating company: `org_type` operating_company in `companies`, not blacklisted and not a
market-research sender dropped by 03-tech-waves. The sender is the release's
`uploader_link`. Isolation is `isolation_other`, the mean need distance to the 5 nearest
launches of other senders dated in earlier years;
differentiation is `differentiation_net_<R>`, the mean distance between the launch's product
description and those of earlier launches of other senders whose need lies within R of its
need, less the distance that their need distance predicts, missing for a launch without
such launches. Both are taken minus their mean over the
sample's launches of the same calendar year.

Per launch:
  releases_prior  the sender's releases dated before the launch, counted as in 03-tech-waves:
                  scraped, dated, English
  age             launch year minus `founded_year`; missing when unknown or negative
  public          `is_public` of `companies`
  ai              the AI classifier's flag
  rd_industry     R&D expense over revenue of the SEC filers of the sender's three-digit SIC
                  industry in the launch year (`rd` of 17-competition-innovation/lerner.csv),
                  where at least MIN_FIRMS filers are behind it
  rd_firm         the sender's R&D expense over revenue in the launch year, from
                  17-competition-innovation/firms.csv by `cik`; zero for a filer that
                  reports revenue and no R&D
  revenue         the sender's revenue in the launch year, same source, in USD
  margin_firm, gross_firm
                  the sender's operating income and gross profit over revenue in the launch
                  year, same source, limited to the range from -1 to 1
  margin_industry, gross_industry
                  mean operating and gross margin of the filers of the sender's three-digit
                  SIC industry in the launch year (`lerner` and `gross` of lerner.csv), where
                  at least MIN_FIRMS filers are behind each
  car             the launch-day return of the sender's stock minus the market's (`R` of
                  16-launch-value/launches.parquet), for launches not near earnings
  value           the launch's stock-market value in $m (`value` of the same file)

bins.csv gives, for each bin of each feature (`unknown` where the value is missing), the
mean of each measure over the bin's launches that have it: feature, bin, measure, n,
senders, mean, lo, hi. Feature `isolation` bins launches by deciles of isolation within
their year. Intervals are 95% from BOOT bootstrap resamples of senders.

launches.parquet: id, date, uploader_link, isolation, differentiation, peers, and the
  features above

    python correlates.py
"""
import re
from pathlib import Path

import numpy as np
import pandas as pd
from pymongo import MongoClient

HERE = Path(__file__).resolve().parent
R, MIN_FIRMS, BOOT = 0.4, 5, 500
BINS = {
	"releases_prior": ([-1, 0, 2, 9, 49, 199, np.inf], ["0", "1-2", "3-9", "10-49", "50-199", "200+"]),
	"age": ([-1, 2, 5, 10, 20, 50, np.inf], ["0-2", "3-5", "6-10", "11-20", "21-50", "51+"]),
	"rd_industry": ([-np.inf, 0.01, 0.03, 0.07, 0.12, np.inf], ["under 1%", "1-3%", "3-7%", "7-12%", "12% and over"]),
	"rd_firm": ([-np.inf, 0, 0.03, 0.07, 0.15, 0.3, np.inf], ["none", "under 3%", "3-7%", "7-15%", "15-30%", "30% and over"]),
	"revenue": ([-np.inf, 1e7, 1e8, 1e9, 1e10, np.inf], ["under $10M", "$10M-100M", "$100M-1B", "$1B-10B", "$10B and over"]),
	"margin_firm": ([-np.inf, -0.2, 0, 0.1, 0.2, np.inf], ["under -20%", "-20-0%", "0-10%", "10-20%", "20% and over"]),
	"gross_firm": ([-np.inf, 0.2, 0.4, 0.6, 0.8, np.inf], ["under 20%", "20-40%", "40-60%", "60-80%", "80% and over"]),
	"margin_industry": ([-np.inf, -0.1, 0, 0.05, 0.1, np.inf], ["under -10%", "-10-0%", "0-5%", "5-10%", "10% and over"]),
	"gross_industry": ([-np.inf, 0.2, 0.3, 0.4, 0.5, np.inf], ["under 20%", "20-30%", "30-40%", "40-50%", "50% and over"]),
	"car": ([-np.inf, -0.02, -0.005, 0.005, 0.02, np.inf], ["under -2%", "-2 to -0.5%", "-0.5 to 0.5%", "0.5 to 2%", "2% and over"]),
	"value": ([-np.inf, 10, 50, 200, np.inf], ["under $10M", "$10M-50M", "$50M-200M", "$200M and over"]),
}

db = MongoClient("mongodb://localhost:27017")["prn"]
l = pd.read_parquet(HERE.parent / "09-need-expansion" / "launches.parquet", columns=["id", "date", "isolation_other", f"differentiation_net_{R}", f"peers_{R}"])
l = l.rename(columns={"isolation_other": "isolation", f"differentiation_net_{R}": "differentiation", f"peers_{R}": "peers"}).dropna(subset="isolation")
l = l.merge(pd.read_parquet(HERE.parent / "08-need-map" / "releases.parquet", columns=["id", "ai"]), on="id")
ids = l.id.tolist()
link = {}
for i in range(0, len(ids), 5000):
	link.update((d["_id"], d.get("uploader_link")) for d in db["articles"].find({"_id": {"$in": ids[i:i + 5000]}}, {"uploader_link": 1}))
co = pd.DataFrame(db["companies"].find({"org_type": "operating_company"}, {"founded_year": 1, "is_public": 1, "cik": 1, "sic": 1})).set_index("_id")
dropped = set(pd.read_csv(HERE.parent / "03-tech-waves" / "senders.csv").query("dropped").uploader_link) | set(db["sender_blacklist"].distinct("_id"))
l["uploader_link"] = l.id.map(link)
l = l[l.uploader_link.isin(co.index) & ~l.uploader_link.isin(dropped)].sort_values(["date", "id"]).reset_index(drop=True)
print(len(l), "launches,", l.uploader_link.nunique(), "senders", flush=True)

links = l.uploader_link.unique().tolist()
hist = []
for i in range(0, len(links), 2000):
	cursor = db["articles"].find(
		{"uploader_link": {"$in": links[i:i + 2000]}, "status": "scraped", "published_at": {"$type": "date"}},
		{"header": 1, "published_at": 1, "uploader_link": 1, "lede": {"$substrCP": [{"$ifNull": ["$body", ""]}, 0, 1001]}},
		batch_size=5000)
	for d in cursor:
		# English rule from 03-tech-waves/keywords.py
		lede = d["lede"]
		lede = re.sub(r"\S*$", "", lede) if len(lede) > 1000 else lede
		text = re.sub(r"\s+", " ", (d.get("header") or "") + " " + lede).strip()
		if len(re.findall(r" (the|and|of|to) ", text.lower())) >= 4:
			hist.append((d["uploader_link"], d["published_at"]))
	print(i, len(hist), flush=True)
hist = pd.DataFrame(hist, columns=["uploader_link", "date"]).sort_values("date")
hist["releases_prior"] = hist.groupby("uploader_link").cumcount() + 1
# The last release strictly before the launch carries the count
l = pd.merge_asof(l, hist, on="date", by="uploader_link", allow_exact_matches=False)
l["releases_prior"] = l.releases_prior.fillna(0).astype(int)

year = l.date.dt.year
c = co.reindex(l.uploader_link).reset_index(drop=True)
l["age"] = (year - c.founded_year).where(lambda a: a >= 0)
l["public"] = c.is_public
sic3 = c.sic.where(c.sic.fillna("0000") != "0000").str.zfill(4).str[:3]
rd = pd.read_csv(HERE.parent / "17-competition-innovation" / "lerner.csv", dtype={"sic": str}).query("digits == 3 and firms >= @MIN_FIRMS")
ind = pd.Series(zip(sic3, year))
l["rd_industry"] = ind.map(dict(zip(zip(rd.sic.str.zfill(3), rd.year), rd.rd)))
l["margin_industry"] = ind.map(dict(zip(zip(rd.sic.str.zfill(3), rd.year), rd.lerner)))
g = rd[rd.gross_firms >= MIN_FIRMS]
l["gross_industry"] = ind.map(dict(zip(zip(g.sic.str.zfill(3), g.year), g.gross)))
f = pd.read_csv(HERE.parent / "17-competition-innovation" / "firms.csv").drop_duplicates(["cik", "year"]).set_index(["cik", "year"])
key = pd.MultiIndex.from_arrays([pd.to_numeric(c.cik, errors="coerce").fillna(-1).astype(int), year])
l["revenue"] = f.revenue.reindex(key).to_numpy()
l["rd_firm"] = f.rd.reindex(key).fillna(0).to_numpy() / l.revenue
l["margin_firm"] = (f.operating_income.reindex(key).to_numpy() / l.revenue).clip(-1, 1)
l["gross_firm"] = (f.gross_profit.reindex(key).to_numpy() / l.revenue).clip(-1, 1)
v = pd.read_parquet(HERE.parent / "16-launch-value" / "launches.parquet", columns=["id", "R", "value"]).dropna(subset="value")
l = l.merge(v.rename(columns={"R": "car"}), on="id", how="left")
for m in ("isolation", "differentiation"):
	l[m] -= l.groupby(year)[m].transform("mean")
l.to_parquet(HERE / "launches.parquet")

feats = {k: pd.cut(l[k], e, labels=lab).cat.add_categories("unknown").fillna("unknown") for k, (e, lab) in BINS.items()}
feats["public"] = l.public.map({True: "public", False: "private"}).fillna("unknown")
feats["ai"] = l.ai.map({True: "AI", False: "other"})
feats["isolation"] = pd.cut(l.groupby(year).isolation.rank(pct=True), np.linspace(0, 1, 11), labels=[str(k) for k in range(1, 11)])
rng = np.random.default_rng(0)
bins = []
for k, b in feats.items():
	for m in ("isolation", "differentiation"):
		ok = l[m].notna()
		for lab, g in l[ok].groupby(b[ok], observed=True):
			gs = pd.factorize(g.uploader_link)[0]
			w = rng.multinomial(gs.max() + 1, np.full(gs.max() + 1, 1 / (gs.max() + 1)), BOOT)[:, gs]
			bins.append([k, lab, m, len(g), gs.max() + 1, g[m].mean(), *np.quantile(w @ g[m].to_numpy() / w.sum(1), [0.025, 0.975])])
bins = pd.DataFrame(bins, columns=["feature", "bin", "measure", "n", "senders", "mean", "lo", "hi"])
bins.to_csv(HERE / "bins.csv", index=False)

print("known:", l[["age", "public", "rd_industry", "revenue", "gross_industry", "car"]].notna().mean().round(3).to_dict(), "| with differentiation:", round(l.differentiation.notna().mean(), 3))
print("rank correlation of isolation and differentiation:", round(l.isolation.corr(l.differentiation, method="spearman"), 3))
print(bins.pivot(index=["feature", "bin"], columns="measure", values="mean").round(4).to_string())
