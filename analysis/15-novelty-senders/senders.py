"""Novelty, impact and importance of launches by the release history and age of their sender
-> launches.parquet, bins.csv, persistence.csv.

Launches are those of 14-product-novelty/launches.parquet that have importance_<H>, sent by
an operating company: `org_type` operating_company in `companies`, not blacklisted and not
a market-research sender dropped by 03-tech-waves. The sender is the release's
`uploader_link`. Scores are those of 14, centred on the launches of the same calendar year.

Per launch:
  releases_prior  the sender's releases dated before the launch, counted as in 03-tech-waves:
                  scraped, dated, English
  age             launch year minus `founded_year`; missing when unknown or negative
  isolated        no similar earlier launch (`back` of 14 is zero)
  top             importance_<H> in the top decile of the sample's launches of the same year

bins.csv gives, for each bin of releases_prior and of age (`unknown` included), the mean of
each measure over the bin's launches:
  novelty, impact, importance  the scores, in log points
  isolated, top, ai            share of launches in %, `ai` by the AI classifier
  top_isolated, top_ai, top_other
                               share of launches in % that are in the top decile and are
                               isolated, AI with a similar earlier launch, or neither; they
                               sum to `top`

persistence.csv gives the correlation, across launches, between a launch's importance and
the mean importance of its sender's launches dated within each range of years before it.

Intervals are 95% from BOOT bootstrap resamples of senders.

launches.parquet: id, date, uploader_link, releases_prior, age, back, novelty, impact,
  importance, ai, isolated, top
bins.csv: feature, bin, n, senders, measure, mean, lo, hi
persistence.csv: gap, n, senders, corr, lo, hi

    python senders.py
"""
import re
from pathlib import Path

import numpy as np
import pandas as pd
from pymongo import MongoClient

HERE = Path(__file__).resolve().parent
H, BOOT = "2y", 500
BINS = {
	"releases_prior": ([-1, 0, 2, 9, 49, 199, np.inf], ["0", "1-2", "3-9", "10-49", "50-199", "200+"]),
	"age": ([-1, 2, 5, 10, 20, 50, np.inf], ["0-2", "3-5", "6-10", "11-20", "21-50", "51+"]),
}
GAPS = ([0, 0.25, 1, 2, 4, np.inf], ["under 3 months", "3 to 12 months", "1 to 2 years", "2 to 4 years", "over 4 years"])

db = MongoClient("mongodb://localhost:27017")["prn"]
l = pd.read_parquet(HERE.parent / "14-product-novelty" / "launches.parquet", columns=["id", "date", "ai", "back", "novelty", f"impact_{H}", f"importance_{H}"])
l = l.rename(columns={f"impact_{H}": "impact", f"importance_{H}": "importance"}).dropna(subset="importance")
ids = l.id.tolist()
link = {}
for i in range(0, len(ids), 5000):
	link.update((d["_id"], d.get("uploader_link")) for d in db["articles"].find({"_id": {"$in": ids[i:i + 5000]}}, {"uploader_link": 1}))
co = pd.DataFrame(db["companies"].find({"org_type": "operating_company"}, {"founded_year": 1})).set_index("_id")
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
l["age"] = (year - l.uploader_link.map(co.founded_year)).where(lambda a: a >= 0)
l["isolated"] = l.back == 0
l["top"] = l.groupby(year).importance.rank(pct=True) > 0.9
l.to_parquet(HERE / "launches.parquet")

m = l[["novelty", "impact", "importance"]].assign(
	isolated=100.0 * l.isolated, top=100.0 * l.top, ai=100.0 * l.ai,
	top_isolated=100.0 * (l.top & l.isolated), top_ai=100.0 * (l.top & ~l.isolated & l.ai), top_other=100.0 * (l.top & ~l.isolated & ~l.ai))
rng = np.random.default_rng(0)
bins = []
for f, (edges, labels) in BINS.items():
	b = pd.cut(l[f], edges, labels=labels).cat.add_categories("unknown").fillna("unknown")
	for lab, g in m.groupby(b, observed=True):
		gs = pd.factorize(l.uploader_link[g.index])[0]
		w = rng.multinomial(gs.max() + 1, np.full(gs.max() + 1, 1 / (gs.max() + 1)), BOOT)[:, gs]
		lo, hi = np.quantile(w @ g.to_numpy() / w.sum(1)[:, None], [0.025, 0.975], axis=0)
		bins += [[f, lab, len(g), gs.max() + 1, c, g[c].mean(), lo[j], hi[j]] for j, c in enumerate(g.columns)]
bins = pd.DataFrame(bins, columns=["feature", "bin", "n", "senders", "measure", "mean", "lo", "hi"])
bins.to_csv(HERE / "bins.csv", index=False)

p = l[["id", "uploader_link", "date", "importance"]].merge(l[["uploader_link", "date", "importance"]], on="uploader_link", suffixes=("", "_earlier"))
p["gap"] = pd.cut((p.date - p.date_earlier).dt.days / 365.25, GAPS[0], labels=GAPS[1])
p = p.dropna(subset="gap").groupby(["gap", "uploader_link", "id"], observed=True).agg(own=("importance", "first"), earlier=("importance_earlier", "mean")).reset_index()
persistence = []
for gap, g in p.groupby("gap", observed=True):
	gs = pd.factorize(g.uploader_link)[0]
	w = rng.multinomial(gs.max() + 1, np.full(gs.max() + 1, 1 / (gs.max() + 1)), BOOT)[:, gs]
	x, y = g.own.to_numpy(), g.earlier.to_numpy()
	mx, my = w @ x / w.sum(1), w @ y / w.sum(1)
	r = (w @ (x * y) / w.sum(1) - mx * my) / np.sqrt((w @ x ** 2 / w.sum(1) - mx ** 2) * (w @ y ** 2 / w.sum(1) - my ** 2))
	persistence.append([gap, len(g), gs.max() + 1, np.corrcoef(x, y)[0, 1], *np.quantile(r, [0.025, 0.975])])
persistence = pd.DataFrame(persistence, columns=["gap", "n", "senders", "corr", "lo", "hi"])
persistence.to_csv(HERE / "persistence.csv", index=False)

print("age known:", round(l.age.notna().mean(), 3))
for f in BINS:
	print(bins[bins.feature == f].pivot(index="bin", columns="measure", values="mean").reindex([*BINS[f][1], "unknown"]).dropna(how="all").round(2).to_string())
print(persistence.round(3).to_string(index=False))
