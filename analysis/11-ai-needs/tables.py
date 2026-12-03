"""AI launches by need cluster -> ai_needs.xlsx (launches from 2017), ai_needs_post_nov2022.xlsx
and clusters.parquet.

Clusters are those of the need map (08-need-map/build.py), rebuilt here with the same
k-means and Ward tree and named from its labels.json. Levels nest: each of the 128
clusters lies inside one cluster at 64, 32, 16 and 8. Ids are size ranks within a level
(0 is the largest).

Launches are those of 08-need-map/releases.parquet with at least one need statement; AI
launches are those the classifier flags (`ai`). A launch belongs to a cluster if one of
its need statements does. One sheet per level, one row per cluster:

  c<K>, name             cluster id and label at this level
  c<coarser>             ids of the clusters it lies in
  ai                     AI launches in the cluster
  nonai                  non-AI launches in the cluster
  ai_share_of_all        ai over all AI launches
  ai_share_in_cluster    ai over ai + nonai
  lift                   ai_share_of_all over the non-AI share, the share of non-AI launches
                         in the cluster averaged across years with each year weighted by
                         its share of AI launches (Dec 2022 counts as 2023)

clusters.parquet: text (a need statement), c128, c64, c32, c16, c8 (its cluster ids).

    python tables.py
"""
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import fcluster, linkage
from sklearn.cluster import KMeans

HERE = Path(__file__).resolve().parent
MAP = HERE.parent / "08-need-map"
LEVELS = [128, 64, 32, 16, 8]
# Must match 08-need-map/build.py, which keys labels.json by model, system prompt and prompt
CLAUDE = "claude-opus-5-5"
SYSTEM = ("You name clusters of customer needs. Each need is a job someone is trying to get done, written without "
	"reference to technology; the product that serves it is given in brackets for context. You see a sample of "
	"needs from one cluster and samples from its closest neighbouring clusters. Name the overarching need that the "
	"cluster's needs share and that sets it apart from the neighbours. Write it as a short verb phrase of two to six "
	"plain words, like the needs themselves, without naming technologies, products or companies.")

r = pd.read_parquet(MAP / "releases.parquet")
n = pd.read_parquet(MAP / "needs.parquet")
cache = json.loads((MAP / "labels.json").read_text())
texts, inv = np.unique(n.text, return_inverse=True)
e = pd.read_parquet(HERE.parent / "07-need-space" / "emb" / f"{r.attrs['embedding']}.parquet").set_index("text")
X = np.stack(e.vec.loc[texts])
product = pd.Series(r["product"].to_numpy()[n.row], index=n.text).groupby(level=0).first()
micro = KMeans(min(1000, len(texts) // 5), n_init=1, random_state=0).fit(X)
tree = linkage(micro.cluster_centers_, "ward")

names = {}
for K in LEVELS:
	lab = fcluster(tree, K, "maxclust")[micro.labels_] - 1
	rank = np.argsort(-np.bincount(lab[inv]))
	lab = np.argsort(rank)[lab]
	k = lab.max() + 1
	cent = np.stack([X[lab == c].mean(0) for c in range(k)])
	cent /= np.linalg.norm(cent, axis=1, keepdims=True)
	sim = cent @ cent.T
	np.fill_diagonal(sim, -np.inf)
	contrast = np.argsort(-sim, axis=1)[:, :3]
	names[K] = []
	for c in range(k):
		samples = []
		for o, size in [(c, 40), *((o, 10) for o in contrast[c])]:
			members = texts[lab == o]
			rng = np.random.default_rng(int(hashlib.sha256("\n".join(members).encode()).hexdigest()[:15], 16))
			samples.append("\n".join(f"- {members[i]} ({product[members[i]]})" for i in sorted(rng.choice(len(members), min(size, len(members)), replace=False))))
		prompt = (f"Cluster ({len(texts[lab == c])} distinct needs), sample:\n{samples[0]}\n\nNeighbouring clusters:\n\n"
			+ "\n\n".join(f"Neighbour {i + 1}:\n{s}" for i, s in enumerate(samples[1:])))
		names[K].append(cache[hashlib.sha256(f"{CLAUDE}\n{SYSTEM}\n{prompt}".encode()).hexdigest()[:20]])
	n[f"c{K}"] = lab[inv]
	print(K, "clusters,", len(set(names[K])), "distinct names", flush=True)

# Parent ids of each 128-level cluster
n.drop_duplicates("text")[["text"] + [f"c{K}" for K in LEVELS]].to_parquet(HERE / "clusters.parquet", index=False)
tree_ids = n[[f"c{K}" for K in LEVELS]].drop_duplicates()
assert tree_ids.c128.is_unique
r["period_year"] = (r.date + pd.DateOffset(months=1)).dt.year
r = r[r.needs.str.len() > 0]
for out, start in [("ai_needs.xlsx", "2017-01-01"), ("ai_needs_post_nov2022.xlsx", "2022-12-01")]:
	s = r[r.date >= start]
	w = s[s.ai].period_year.value_counts(normalize=True)
	m = n[n.row.isin(s.row)].merge(s[["row", "ai", "period_year"]], on="row")
	with pd.ExcelWriter(HERE / out) as xw:
		for i, K in enumerate(LEVELS):
			col = f"c{K}"
			u = m.drop_duplicates(["row", col])
			hits = u.groupby([col, "ai", "period_year"]).size().unstack("period_year", fill_value=0)
			nonai_year = hits.xs(False, level="ai").div(s[~s.ai].period_year.value_counts(), axis=1)
			t = tree_ids.drop_duplicates(col)[[col] + [f"c{L}" for L in LEVELS[i + 1:]]].sort_values(col).set_index(col)
			t.insert(0, "name", np.array(names[K])[t.index])
			t["ai"] = hits.xs(True, level="ai").sum(axis=1)
			t["nonai"] = hits.xs(False, level="ai").sum(axis=1)
			t[["ai", "nonai"]] = t[["ai", "nonai"]].fillna(0).astype(int)
			t["ai_share_of_all"] = t.ai / s.ai.sum()
			t["ai_share_in_cluster"] = t.ai / (t.ai + t.nonai)
			t["lift"] = t.ai_share_of_all / (nonai_year[w.index] * w).sum(axis=1).reindex(t.index)
			t.reset_index().to_excel(xw, sheet_name=str(K), index=False)
	print(out, s.ai.sum(), "AI and", (~s.ai).sum(), "non-AI launches", flush=True)
