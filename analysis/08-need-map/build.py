"""Interactive map of product space -> map.html, data.json, hover/NNN.js and labels.json.

Three views: releases placed by their needs, releases placed by their `what_it_is`
description, and single need statements; each with a t-SNE or PCA layout (points.py).
Points are coloured by the AI model's prediction, its probability, or a chosen
technology-wave series, and filtered by year. Need statements on the t-SNE layout can also
be coloured by cluster, with the cluster labels drawn on the map.

Clusters group the unique need statements by their embedding vectors: k-means into MICRO
groups, then a Ward tree over the group centroids, cut at each number of clusters in
LEVELS, so every cluster at a level lies inside one cluster of each coarser level. Each
cluster's colour is one of eight, chosen so that clusters that are near each other on the
map differ. CLAUDE names the need each cluster shares, from up to 40 of its statements
(with the product of each) and 10 from each of the three clusters closest in embedding
space; labels are cached in labels.json by the exact request, so only clusters whose
members changed are sent again.

The page is template.html with coordinates, AI probabilities, wave matches, years and
clusters inlined as base64 typed arrays. Hover text (header, product, users, description,
needs, date, sender, URL) is in hover/NNN.js, SHARD releases per file, each loaded the
first time a point in it is hovered, so map.html must stay next to hover/. It opens from
disk with no server; deck.gl loads from a public CDN. Clicking a point opens the release.

    python build.py
"""
import base64
import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import anthropic
import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import fcluster, linkage
from sklearn.cluster import KMeans
from sklearn.neighbors import NearestNeighbors

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "03-tech-waves"))
from wave_terms import SERIES  # noqa: E402

SHARD, LEVELS, MICRO, COLORS = 5000, [8, 16, 32, 64, 128], 1000, 8
CLAUDE = "claude-opus-5-5"
LABELS = {
	"mobile": "Mobile apps", "cloud": "Cloud", "saas": "SaaS", "big_data": "Big data", "iot": "Internet of things",
	"printing_3d": "3D printing", "wearables": "Wearables", "xr": "VR / AR", "metaverse": "Metaverse", "crypto": "Crypto",
	"genai": "Generative AI (excl. agents)", "agentic": "Agentic AI", "ai": "Any AI",
	"cloud_broad": "Cloud, broad terms", "iot_broad": "Internet of things, broad terms",
	"wearables_broad": "Wearables, broad terms", "crypto_broad": "Crypto, broad terms",
	"genai_broad": "Generative AI, broad terms", "ai_broad": "Any AI, broad terms",
}
SYSTEM = ("You name clusters of customer needs. Each need is a job someone is trying to get done, written without "
	"reference to technology; the product that serves it is given in brackets for context. You see a sample of "
	"needs from one cluster and samples from its closest neighbouring clusters. Name the overarching need that the "
	"cluster's needs share and that sets it apart from the neighbours. Write it as a short verb phrase of two to six "
	"plain words, like the needs themselves, without naming technologies, products or companies.")
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["label"], "properties": {"label": {"type": "string"}}}

r = pd.read_parquet(HERE / "releases.parquet")
n = pd.read_parquet(HERE / "needs.parquet")
b64 = lambda a: base64.b64encode(np.ascontiguousarray(a).tobytes()).decode()
bit = {s: 1 << i for i, s in enumerate(SERIES)}
mask = np.array([sum(bit[s] for s in w) for w in r.waves], dtype=np.uint32)
year = r.date.dt.year.to_numpy(np.uint16)

texts, inv = np.unique(n.text, return_inverse=True)
e = pd.read_parquet(HERE.parent / "07-need-space" / "emb" / f"{r.attrs['embedding']}.parquet").set_index("text")
X = np.stack(e.vec.loc[texts])
product = pd.Series(r["product"].to_numpy()[n.row], index=n.text).groupby(level=0).first()
micro = KMeans(min(MICRO, len(texts) // 5), n_init=1, random_state=0).fit(X)
tree = linkage(micro.cluster_centers_, "ward")
xy = n[["tsne_x", "tsne_y"]].to_numpy()
near_xy = NearestNeighbors(n_neighbors=11).fit(xy).kneighbors(xy, return_distance=False)[:, 1:]
cell = np.clip(((xy - xy.min(0)) / np.ptp(xy, 0) * 40).astype(int), 0, 39)

cache_file = HERE / "labels.json"
cache = json.loads(cache_file.read_text()) if cache_file.exists() else {}
levels, jobs = [], {}
for K in LEVELS:
	lab = fcluster(tree, K, "maxclust")[micro.labels_] - 1
	# Number clusters by size, largest first
	rank = np.argsort(-np.bincount(lab[inv]))
	lab = np.argsort(rank)[lab]
	occ, k = lab[inv], lab.max() + 1
	cent = np.stack([X[lab == c].mean(0) for c in range(k)])
	cent /= np.linalg.norm(cent, axis=1, keepdims=True)
	sim = cent @ cent.T
	np.fill_diagonal(sim, -np.inf)
	contrast = np.argsort(-sim, axis=1)[:, :3]
	# Map adjacency: how often a point's nearest neighbours on the map are in the other cluster
	adj = np.zeros((k, k))
	np.add.at(adj, (np.repeat(occ, near_xy.shape[1]), occ[near_xy].ravel()), 1)
	adj += adj.T
	np.fill_diagonal(adj, 0)
	color = np.full(k, -1)
	for c in range(k):
		cost = [adj[c, color == j].sum() + 1e-3 * (color == j).sum() for j in range(COLORS)]
		color[c] = int(np.argmin(cost))
	clusters = []
	for c in range(k):
		# Label sits on the cluster's densest part of the map
		m = occ == c
		best = np.unravel_index(np.bincount(cell[m, 0] * 40 + cell[m, 1], minlength=1600).argmax(), (40, 40))
		x, y = np.median(xy[m][(np.abs(cell[m] - best) <= 1).all(1)], axis=0)
		samples = []
		for o, size in [(c, 40), *((o, 10) for o in contrast[c])]:
			members = texts[lab == o]
			rng = np.random.default_rng(int(hashlib.sha256("\n".join(members).encode()).hexdigest()[:15], 16))
			samples.append("\n".join(f"- {members[i]} ({product[members[i]]})" for i in sorted(rng.choice(len(members), min(size, len(members)), replace=False))))
		prompt = (f"Cluster ({len(texts[lab == c])} distinct needs), sample:\n{samples[0]}\n\nNeighbouring clusters:\n\n"
			+ "\n\n".join(f"Neighbour {i + 1}:\n{s}" for i, s in enumerate(samples[1:])))
		key = hashlib.sha256(f"{CLAUDE}\n{SYSTEM}\n{prompt}".encode()).hexdigest()[:20]
		jobs[key] = prompt
		clusters.append([key, round(float(x), 3), round(float(y), 3), int(m.sum()), int(color[c])])
	levels.append({"k": int(k), "of": b64(occ.astype(np.uint16)), "clusters": clusters})

todo = [key for key in jobs if key not in cache]
print(len(jobs), "clusters,", len(todo), "to label with", CLAUDE, flush=True)
if todo:
	env = {k: v.strip().strip("'\"") for k, v in (l.strip().split("=", 1) for l in open(HERE.parents[1] / ".env") if "=" in l and not l.startswith("#"))}
	client = anthropic.Anthropic(api_key=env["ANTHROPIC_API_KEY"])

	def label(key):
		resp = client.beta.messages.create(
			model=CLAUDE, max_tokens=16000, system=SYSTEM, messages=[{"role": "user", "content": jobs[key]}],
			output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
			betas=["server-side-fallback-2026-07-01"], fallbacks="default")
		if resp.stop_reason == "refusal":
			print(key, "refused", flush=True)
			return key, None
		return key, json.loads(next(b.text for b in resp.content if b.type == "text"))["label"]

	try:
		with ThreadPoolExecutor(8) as pool:
			for i, (key, text) in enumerate(pool.map(label, todo)):
				if text:
					cache[key] = text
				if i % 25 == 0:
					print(i + 1, "of", len(todo), text, flush=True)
	finally:
		cache_file.write_text(json.dumps(cache, indent=0, sort_keys=True, ensure_ascii=False))
for lv in levels:
	for c in lv["clusters"]:
		c[0] = cache.get(c[0], "(no label)")

data = {
	"n": len(r), "shard": SHARD, "years": [int(year.min()), int(year.max())], "source": r.attrs,
	"series": [[s, LABELS[s], int((mask & bit[s] > 0).sum())] for s in SERIES],
	"releases": {
		**{f"{s}_{m}": b64(r[[f"{s}_{m}_x", f"{s}_{m}_y"]].to_numpy(np.float32)) for s in ("needs", "desc") for m in ("pca", "tsne")},
		"p_ai": b64(r.p_ai.to_numpy(np.float32)), "waves": b64(mask), "year": b64(year),
	},
	"needs": {
		"row": b64(n.row.to_numpy(np.uint32)), "k": b64(n.k.to_numpy(np.uint8)),
		**{m: b64(n[[f"{m}_x", f"{m}_y"]].to_numpy(np.float32)) for m in ("pca", "tsne")},
	},
	"levels": levels,
}
html = (HERE / "template.html").read_text().replace("/*__DATA__*/null", json.dumps(data, separators=(",", ":")))
(HERE / "map.html").write_text(html)
# The same data for the explorer's need map (py/api/import_needs.py)
(HERE / "data.json").write_text(json.dumps(data, separators=(",", ":")))

out = HERE / "hover"
out.mkdir(exist_ok=True)
for f in out.glob("*.js"):
	f.unlink()
recs = [[h, p, u, w, list(ns), d.strftime("%Y-%m-%d"), s, url] for h, p, u, w, ns, d, s, url
	in zip(r.header, r["product"], r.users, r.what_it_is, r.needs, r.date, r.sender, r.url)]
for c in range(0, len(recs), SHARD):
	(out / f"{c // SHARD:03d}.js").write_text(f"HOVER({c // SHARD},{json.dumps(recs[c:c + SHARD], ensure_ascii=False, separators=(',', ':'))});\n")
print(len(r), "releases,", len(n), "needs ->", HERE / "map.html", "and", -(-len(recs) // SHARD), "hover files")
