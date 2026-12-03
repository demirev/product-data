"""Need clusters finer than the 128 of 11-ai-needs, and the birth of every cluster at every level
-> clusters.parquet, births.csv.

A launch is a row of 09-need-expansion/launches.parquet; its point is the vector of its first
need (07-need-space/emb/<EMB>.parquet, first entry of `needs` in 08-need-map/releases.parquet),
scaled to unit length. Levels 16 to 128 are the nested clusters of 11-ai-needs, as assigned
to launches in 13-need-herding/launches.parquet. Levels in FINE are k-means on the launch
points (MiniBatchKMeans, seed SEED), one fit per level, so they are not nested.

A cluster's birth is the date of its first launch.

clusters.parquet: id, date, c16, c32, c64, c128, c<k> for k in FINE
births.csv: level, birth_year, clusters (born that year), launches (in those clusters), and
  per level the median cluster size in launches (`median_size`, the same on every row)

    python clusters.py
"""
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.cluster import MiniBatchKMeans

HERE = Path(__file__).resolve().parent
EMB = "sentence-transformers__all-mpnet-base-v2"
COARSE, FINE, SEED = [16, 32, 64, 128], [512, 2048, 8192], 0

l = pd.read_parquet(HERE.parent / "09-need-expansion" / "launches.parquet", columns=["id", "date"])
l = l.merge(pd.read_parquet(HERE.parent / "13-need-herding" / "launches.parquet", columns=["id"] + [f"c{k}" for k in COARSE]), on="id")
r = pd.read_parquet(HERE.parent / "08-need-map" / "releases.parquet", columns=["id", "needs"])
l = l.merge(r.assign(need=r.needs.str[0])[["id", "need"]], on="id")
e = pd.read_parquet(HERE.parent / "07-need-space" / "emb" / f"{EMB}.parquet")
vec = dict(zip(e.text, e.vec))
X = np.stack([vec[n] for n in l.need]).astype(np.float32)
X /= np.linalg.norm(X, axis=1, keepdims=True)
print(len(l), "launches,", l.need.nunique(), "distinct first needs", flush=True)

for k in FINE:
	km = MiniBatchKMeans(k, batch_size=max(4096, 2 * k), n_init=1, max_iter=100, random_state=SEED).fit(X)
	# Ids are size ranks (0 is the largest)
	rank = np.argsort(np.argsort(-np.bincount(km.labels_, minlength=k), kind="stable"))
	l[f"c{k}"] = rank[km.labels_]
	print(k, "clusters, inertia", round(km.inertia_, 1), flush=True)

cols = [f"c{k}" for k in COARSE + FINE]
l[["id", "date"] + cols].to_parquet(HERE / "clusters.parquet", index=False)

rows = []
for c in cols:
	g = l.groupby(c).agg(birth=("date", "min"), n=("id", "size"))
	t = g.groupby(g.birth.dt.year).agg(clusters=("n", "size"), launches=("n", "sum")).reset_index(names="birth_year")
	rows.append(t.assign(level=int(c[1:]), median_size=g.n.median()))
	print(c, "median size", g.n.median(), "share born 2013 or later", round((g.birth.dt.year >= 2013).mean(), 3), flush=True)
pd.concat(rows)[["level", "birth_year", "clusters", "launches", "median_size"]].to_csv(HERE / "births.csv", index=False)
