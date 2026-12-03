"""Flat Parquet copies of release metadata, companies and need extractions, for analysis outside Mongo.

Writes to OUT_DIR:
  meta.parquet       one row per scraped article: id, url, header, date, category, sender, dateline, tickers, vocab flags
  companies.parquet  the `companies` collection; nested fields as JSON strings
  sender_blacklist.parquet  senders the explorer and the need extraction leave out
  needs.parquet      id, product, users, what_it_is, needs, from a need-extraction run file (NEEDS_JSONL)

    venv/bin/python py/export/export_flat.py OUT_DIR NEEDS_JSONL
"""
import json
import os
import sys

import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from db import get_db

out_dir, needs_path = sys.argv[1], sys.argv[2]
os.makedirs(out_dir, exist_ok=True)
db = get_db()

META = pa.schema([
	("id", pa.string()), ("url", pa.string()), ("header", pa.string()), ("published_at", pa.timestamp("ms")),
	("category", pa.string()), ("uploader", pa.string()), ("uploader_link", pa.string()), ("source_org", pa.string()),
	("dateline_city", pa.string()), ("dateline_region", pa.string()), ("tickers", pa.string()), ("domains", pa.list_(pa.string())),
	("fwd_looking", pa.bool_()), ("litigation_vocab", pa.bool_()), ("report_vocab", pa.bool_()),
])
fields = [f.name for f in META if f.name != "id"]
cursor = db["articles"].find({"status": "scraped"}, {f: 1 for f in fields}, batch_size=10000)
with pq.ParquetWriter(os.path.join(out_dir, "meta.parquet"), META) as w:
	rows = []
	for d in cursor:
		d["id"] = d.pop("_id")
		for k in ("header", "uploader"):
			d[k] = " ".join((d.get(k) or "").split()) or None
		d["tickers"] = json.dumps(d["tickers"]) if d.get("tickers") else None
		rows.append(d)
		if len(rows) == 100_000:
			w.write_table(pa.Table.from_pylist(rows, schema=META))
			print(len(rows), "meta rows", flush=True)
			rows = []
	if rows:
		w.write_table(pa.Table.from_pylist(rows, schema=META))

companies = []
for d in db["companies"].find({}, {"aliases": 0, "name_norm": 0}):
	d["uploader_link"] = d.pop("_id")
	companies.append({k: json.dumps(v, default=str) if isinstance(v, (dict, list)) else v for k, v in d.items()})
# from_pylist would take the columns from the first row only
keys = sorted({k for c in companies for k in c})
pq.write_table(pa.Table.from_pydict({k: [c.get(k) for c in companies] for k in keys}), os.path.join(out_dir, "companies.parquet"))
print(len(companies), "companies", flush=True)

blacklist = [{"uploader_link": d["_id"], "name": d.get("name"), "reason": d.get("reason")} for d in db["sender_blacklist"].find()]
pq.write_table(pa.Table.from_pylist(blacklist), os.path.join(out_dir, "sender_blacklist.parquet"))

needs = []
for line in open(needs_path):
	r = json.loads(line)
	needs.append({"id": r["id"], **r["output"]})
pq.write_table(pa.Table.from_pylist(needs), os.path.join(out_dir, "needs.parquet"))
print(len(needs), "need rows", flush=True)
