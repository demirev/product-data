"""Points of the need map, with PCA and t-SNE layouts -> releases.parquet, needs.parquet.

A release is a line of the needs run files (data/needs/<prompt version>/, by default every
pass-1 file), the first line per id. Its needs point is the mean of its need-statement
vectors, rescaled to unit length; releases without needs have no needs point. Its
description point is the vector of its `what_it_is` sentence. A need point is one need
statement of one release. Vectors come from 07-need-space/emb/<EMB>.parquet; releases
with a text not embedded yet are left out.

Each space (release needs, release descriptions, need statements) gets its own layout: the
first two principal components, and an openTSNE embedding of the first 50 (perplexity 30,
PCA initialisation, seed 0). Need statements are laid out once per unique text.

Release metadata comes from Mongo: date, sender, URL, the AI model's probability (latest
`ai` run) and the technology-wave series whose terms match the header and lede, matched as
in 03-tech-waves (wave_terms.py).

releases.parquet: row, id, date, sender, url, header, product, users, what_it_is, needs,
  p_ai, ai, waves, {needs,desc}_{pca,tsne}_{x,y}
  (sources in the table's attrs: embedding, ai_model, runs, prompt)
needs.parquet: row (the release's), k (position in its needs), text, pca_{x,y}, tsne_{x,y}

    python points.py [RUN ...]
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from openTSNE import TSNE
from pymongo import MongoClient
from sklearn.decomposition import PCA

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "03-tech-waves"))
from wave_terms import match  # noqa: E402

EMB = "sentence-transformers__all-mpnet-base-v2"
runs = [Path(p) for p in sys.argv[1:]] or sorted((ROOT / "data" / "needs" / "8a7e67b1").glob("*_r1.jsonl"))

e = pd.read_parquet(HERE.parent / "07-need-space" / "emb" / f"{EMB}.parquet")
vec = dict(zip(e.text, e.vec))
rows, seen = [], set()
for p in runs:
	for line in open(p):
		if not line.endswith("\n"):
			continue
		r = json.loads(line)
		o = r["output"]
		if r["id"] not in seen and all(t in vec for t in o["needs"] + [o["what_it_is"]]):
			seen.add(r["id"])
			rows.append({"id": r["id"], "product": o["product"], "users": o["users"], "what_it_is": o["what_it_is"], "needs": o["needs"]})
r = pd.DataFrame(rows)
print(len(r), "releases with every text embedded, from", len(runs), "run files", flush=True)

db = MongoClient("mongodb://localhost:27017")["prn"]
ai_version = db["model_runs"].find_one({"task": "ai"}, sort=[("trained_at", -1)])["_id"]
meta, p_ai = {}, {}
for c in range(0, len(r), 5000):
	ids = r.id[c:c + 5000].tolist()
	for d in db["articles"].aggregate([
		{"$match": {"_id": {"$in": ids}}},
		{"$project": {"header": 1, "published_at": 1, "source_org": 1, "uploader_link": 1, "url": 1, "lede": {"$substrCP": [{"$ifNull": ["$body", ""]}, 0, 1001]}}},
	]):
		d, english, hits = match(d)
		meta[d["_id"]] = (d["published_at"], d.get("source_org") or d.get("uploader_link"), d.get("url"), d.get("header") or "", sorted(hits))
	for q in db["predictions"].find({"model_version": ai_version, "article_id": {"$in": ids}}, {"article_id": 1, "class_probabilities": 1}):
		p_ai[q["article_id"]] = q["class_probabilities"][1]
r = r[r.id.isin(meta.keys())].reset_index(drop=True)
r["date"], r["sender"], r["url"], r["header"], r["waves"] = zip(*(meta[i] for i in r.id))
r["p_ai"] = r.id.map(p_ai)
r["ai"] = r.p_ai >= 0.5
r.insert(0, "row", range(len(r)))
print(len(r), "releases in Mongo;", r.p_ai.isna().sum(), "without an AI prediction from", ai_version, flush=True)

n = r[r.needs.str.len() > 0].explode("needs").rename(columns={"needs": "text"})[["row", "text"]]
n["k"] = n.groupby("row").cumcount()
texts = n.text.unique()
spaces = {
	"needs": np.stack([np.mean([vec[t] for t in ts], axis=0) if ts else np.full(len(e.vec[0]), np.nan) for ts in r.needs]),
	"desc": np.stack([vec[t] for t in r.what_it_is]),
	"unique_needs": np.stack([vec[t] for t in texts]),
}
spaces["needs"] /= np.linalg.norm(spaces["needs"], axis=1, keepdims=True)

coords = {}
for name, X in spaces.items():
	ok = ~np.isnan(X).any(axis=1)
	X50 = PCA(50, random_state=0).fit_transform(X[ok])
	xy = {"pca": X50[:, :2], "tsne": np.asarray(TSNE(perplexity=30, initialization="pca", n_jobs=8, random_state=0).fit(X50))}
	for method, v in xy.items():
		full = np.full((len(X), 2), np.nan, dtype=np.float32)
		full[ok] = v
		coords[name, method] = full
	print(name, ok.sum(), "points laid out", flush=True)

for s in ("needs", "desc"):
	for m in ("pca", "tsne"):
		r[f"{s}_{m}_x"], r[f"{s}_{m}_y"] = coords[s, m].T
pos = pd.Series(range(len(texts)), index=texts)[n.text].to_numpy()
for m in ("pca", "tsne"):
	n[f"{m}_x"], n[f"{m}_y"] = coords["unique_needs", m][pos].T
r.attrs = {"embedding": EMB, "ai_model": ai_version, "runs": [p.name for p in runs], "prompt": runs[0].parent.name}
r.to_parquet(HERE / "releases.parquet")
n[["row", "k", "text", "pca_x", "pca_y", "tsne_x", "tsne_y"]].to_parquet(HERE / "needs.parquet")
print(len(r), "releases,", len(n), "needs ->", HERE)
