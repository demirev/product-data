"""SIC code of the sender of each launch in need space -> launch_sic.parquet.

Launches are those of 09-need-expansion/launches.parquet; the sender is the release's
`uploader_link` in `articles`. Senders and their SIC codes follow panel.py: operating
companies (`org_type` in `companies`) with a SIC code, not blacklisted and not a
market-research sender dropped by 03-tech-waves. Launches of other senders are left out.

launch_sic.parquet: id, sender (uploader link), sic (four digits)

    python launch_sic.py
"""
from pathlib import Path

import pandas as pd
from pymongo import MongoClient

HERE = Path(__file__).resolve().parent

db = MongoClient("mongodb://localhost:27017")["prn"]
dropped = set(pd.read_csv(HERE.parent / "03-tech-waves" / "senders.csv").query("dropped").uploader_link) | set(db["sender_blacklist"].distinct("_id"))
sic = {d["_id"]: d["sic"].zfill(4) for d in db["companies"].find({"org_type": "operating_company", "sic": {"$nin": [None, ""]}}, {"sic": 1}) if d["_id"] not in dropped and d["sic"] != "0000"}
ids = pd.read_parquet(HERE.parent / "09-need-expansion" / "launches.parquet", columns=["id"]).id.unique().tolist()
link = {}
for i in range(0, len(ids), 5000):
	link.update({d["_id"]: d.get("uploader_link") for d in db["articles"].find({"_id": {"$in": ids[i:i + 5000]}}, {"uploader_link": 1})})
d = pd.DataFrame({"id": ids, "sender": [link.get(i) for i in ids]})
d["sic"] = d.sender.map(sic)
d = d.dropna(subset=["sic"])
d.to_parquet(HERE / "launch_sic.parquet", index=False)
print(len(ids), "launches;", len(d), "with a SIC code, of", d.sender.nunique(), "senders")
