"""Launches of SEC-registered senders by SIC industry and year, next to the industry's Lerner
index -> panel.csv.

Senders are operating companies (`org_type` in `companies`) with a SIC code, not
blacklisted and not a market-research sender dropped by 03-tech-waves. Their releases are
counted with the rules of 03-tech-waves: scraped, dated, English. A launch is a positive of
the newest `launch` run. A scored launch is one with importance_<H> in
14-product-novelty/launches.parquet; it is `top` if that importance is in the top decile of
the scored launches of its calendar year.

Per industry (two- and three-digit SIC) and calendar year:
  senders   senders with a release in the year
  releases, launches, scored, top
                counts over those senders
  firms, lerner, ...
                the industry-year of lerner.csv, all its columns; missing where no filer
                qualifies

panel.csv: digits, sic, year, senders, releases, launches, scored, top, then the columns of
  lerner.csv from `firms` on

    python panel.py
"""
import re
from pathlib import Path

import pandas as pd
from pymongo import MongoClient

HERE = Path(__file__).resolve().parent
H = "2y"

db = MongoClient("mongodb://localhost:27017")["prn"]
dropped = set(pd.read_csv(HERE.parent / "03-tech-waves" / "senders.csv").query("dropped").uploader_link) | set(db["sender_blacklist"].distinct("_id"))
sic = {d["_id"]: d["sic"].zfill(4) for d in db["companies"].find({"org_type": "operating_company", "sic": {"$nin": [None, ""]}}, {"sic": 1}) if d["_id"] not in dropped and d["sic"] != "0000"}
version = db["model_runs"].find_one({"task": "launch"}, sort=[("trained_at", -1)])["_id"]
launch = {p["article_id"] for p in db["predictions"].find({"model_version": version, "predicted_class": 1}, {"article_id": 1})}
s = pd.read_parquet(HERE.parent / "14-product-novelty" / "launches.parquet", columns=["id", "date", f"importance_{H}"]).dropna()
top = dict(zip(s.id, s.groupby(s.date.dt.year)[f"importance_{H}"].rank(pct=True) > 0.9))
print(len(sic), "senders,", len(launch), "launches,", len(top), "scored", flush=True)

links, rows = list(sic), []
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
			rows.append((d["uploader_link"], d["published_at"].year, d["_id"] in launch, d["_id"] in top, top.get(d["_id"], False)))
	print(i, len(rows), flush=True)
r = pd.DataFrame(rows, columns=["sender", "year", "launches", "scored", "top"])
r["sic4"] = r.sender.map(sic)

lerner = pd.read_csv(HERE / "lerner.csv", dtype={"sic": str})
out = []
for digits in (2, 3):
	g = r.groupby([r.sic4.str[:digits].rename("sic"), "year"])
	p = g[["launches", "scored", "top"]].sum().assign(digits=digits, senders=g.sender.nunique(), releases=g.size()).reset_index()
	out.append(p.merge(lerner[lerner.digits == digits], on=["digits", "sic", "year"], how="left"))
pd.concat(out)[["digits", "sic", "year", "senders", "releases", "launches", "scored", "top"] + list(lerner.columns[3:])].to_csv(HERE / "panel.csv", index=False)
print(len(r), "releases,", r.launches.sum(), "launches,", r.sender.nunique(), "senders")
