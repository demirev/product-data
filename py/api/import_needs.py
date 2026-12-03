"""Load the need map built in analysis/08-need-map into `need_releases` and `need_map`.

`need_releases` holds one document per release on the map, keyed by article id: its `row`
in the map's arrays and the extraction's `product`, `users`, `what_it_is` and `needs`.
`need_map` is one document: per need statement, its t-SNE position (`xy`, float32 pairs),
its release's row (`row`, uint32), its position in that release's needs (`k`, uint8) and
its cluster at each level (`levels[].of`, uint16), as packed little-endian arrays; per
level, the clusters as [name, x, y, size, colour 0-7]; and the snapshot's sources. Both are
replaced whole. Rebuild the read model after (`readmodel.py --force`), which copies the
release fields onto `fe_releases` and the map onto `fe_need_map`.

Reads data.json (written by build.py) and releases.parquet (points.py).

    PYTHONPATH=py venv/bin/python py/api/import_needs.py [analysis/08-need-map]
"""
import base64
import json
import os
import sys
from datetime import datetime, timezone

import pandas as pd
from bson import Binary

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from db import get_db

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "analysis", "08-need-map")

data = json.load(open(os.path.join(src, "data.json")))
r = pd.read_parquet(os.path.join(src, "releases.parquet"), columns=["row", "id", "product", "users", "what_it_is", "needs"])
assert len(r) == data["n"], "data.json and releases.parquet are from different runs of points.py"

releases = [{"_id": i, "row": int(row), "product": product, "users": users, "what_it_is": what, "needs": list(needs)}
	for row, i, product, users, what, needs in r.itertuples(index=False)]
xy = base64.b64decode(data["needs"]["tsne"])
need_map = {
	"_id": "current",
	"imported_at": datetime.now(timezone.utc),
	"source": {**data["source"], "n_releases": data["n"]},
	"years": data["years"],
	"n": len(xy) // 8,
	"xy": Binary(xy),
	"row": Binary(base64.b64decode(data["needs"]["row"])),
	"k": Binary(base64.b64decode(data["needs"]["k"])),
	"levels": [{"k": lv["k"], "of": Binary(base64.b64decode(lv["of"])), "clusters": lv["clusters"]} for lv in data["levels"]],
}

db = get_db()
db["need_releases_new"].drop()
db["need_releases_new"].insert_many(releases)
db["need_releases_new"].rename("need_releases", dropTarget=True)
db["need_map"].replace_one({"_id": "current"}, need_map, upsert=True)
print(len(releases), "releases,", need_map["n"], "need statements,", [lv["k"] for lv in data["levels"]], "clusters ->", db.name)
