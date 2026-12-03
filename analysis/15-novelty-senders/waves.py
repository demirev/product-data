"""Launches of launches.parquet tagged by technology wave and period of the wave -> waves.parquet.

A launch belongs to a wave when its header and lede match the wave's terms
(03-tech-waves/wave_terms.py, the same text and English rule). A launch can belong to
several waves. Periods are those of the launch variant of 05-wave-senders
(by_technology_launch.xlsx, sheet peaks), under both definitions:
  level  early before the run of months at 80% or more of the peak rate, peak within it,
         late after it; early or late is missing where the run reaches the end of the data
  time   peak month +/- 6 months
A launch's period is set by its calendar month.

waves.parquet: id, uploader_link, date, releases_prior, age, isolated, top, importance,
  series, definition, period

    python waves.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from pymongo import MongoClient

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "03-tech-waves"))
from wave_terms import match  # noqa: E402

l = pd.read_parquet(HERE / "launches.parquet", columns=["id", "uploader_link", "date", "releases_prior", "age", "isolated", "top", "importance"])
# Labels of 05-wave-senders/senders.py
SERIES = {
	"Mobile apps": "mobile", "Cloud": "cloud", "SaaS": "saas", "Big data": "big_data", "Internet of things": "iot",
	"3D printing": "printing_3d", "Wearables": "wearables", "VR / AR": "xr", "Metaverse": "metaverse", "Crypto": "crypto",
	"Generative AI (excl. agents)": "genai", "Agentic AI": "agentic", "Any AI": "ai",
}
peaks = pd.read_excel(HERE.parent / "05-wave-senders" / "by_technology_launch.xlsx", sheet_name="peaks")
peaks = peaks.set_index(peaks.technology.map(SERIES))

db = MongoClient("mongodb://localhost:27017")["prn"]
ids = l.id.tolist()
hits = []
for i in range(0, len(ids), 5000):
	for d in db["articles"].find({"_id": {"$in": ids[i:i + 5000]}}, {"header": 1, "lede": {"$substrCP": [{"$ifNull": ["$body", ""]}, 0, 1001]}}):
		hits += [(d["_id"], s) for s in match(d)[2] if s in peaks.index]
	print(i, len(hits), flush=True)
w = l.merge(pd.DataFrame(hits, columns=["id", "series"]), on="id")

month = w.date.dt.strftime("%Y-%m").to_numpy()
p = peaks.loc[w.series]
out = []
for definition in ["level", "time"]:
	period = pd.Series(np.select(
		[month < p[f"{definition}_from"].to_numpy(), month <= p[f"{definition}_to"].to_numpy()],
		["early", "peak"], "late"), index=w.index)
	if definition == "level":
		period[(period == "early") & p.level_open_start.to_numpy()] = None
		period[(period == "late") & p.level_open_end.to_numpy()] = None
	out.append(w.assign(definition=definition, period=period).dropna(subset="period"))
out = pd.concat(out, ignore_index=True)
out.to_parquet(HERE / "waves.parquet")

print(l.id.isin(w.id).mean().round(3), "of launches in a wave")
print(out.groupby(["definition", "series", "period"]).size().unstack().reindex(columns=["early", "peak", "late"]).fillna(0).astype(int).to_string())
