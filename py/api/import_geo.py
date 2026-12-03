"""Load city coordinates per sender from analysis/04-wave-map/geo.csv into `company_geo`.

One document per sender, keyed by `uploader_link`, holding the `place` sub-document the
read model copies onto each of the sender's releases. Replaces the collection whole; the
next refresh picks it up, and a full one (`readmodel.py --force`) re-places every release.

    MONGO_URI=mongodb://localhost:27017 PYTHONPATH=py venv/bin/python py/api/import_geo.py [geo.csv]
"""
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from db import get_db

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "analysis", "04-wave-map", "geo.csv")

docs = [{
	"_id": r["uploader_link"],
	"place": {
		"id": int(r["geonameid"]),
		"lon": round(float(r["lon"]), 4),
		"lat": round(float(r["lat"]), 4),
		# State or province only where readers expect one: "Austin, TX, US", "Paris, FR"
		"label": ", ".join(x for x in (r["place"], r["admin1"] if r["cc"] in ("US", "CA") else "", r["cc"]) if x),
	},
} for r in csv.DictReader(open(path)) if r["lat"]]

db = get_db()
db["company_geo_new"].drop()
db["company_geo_new"].insert_many(docs)
db["company_geo_new"].rename("company_geo", dropTarget=True)
print(len(docs), "senders in", len({d["place"]["id"] for d in docs}), "places ->", db.name + ".company_geo")
