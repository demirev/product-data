"""Isolation of each launch against the launches dated before its day, and against those
dated more than LAG days before it -> isolation_day.parquet.

A launch is a release of 08-need-map/releases.parquet with at least one need, as in
09-need-expansion; its point is the vector of its first need (07-need-space/emb/<EMB>.parquet).
`isolation_day` is the mean cosine distance to its K nearest launches by other senders dated
on an earlier day; `isolation_lag<LAG>` the same over launches dated more than LAG days
earlier. Each is missing for a launch with fewer than K such launches. A sender is
its name with any "Related Links" tail removed, lower-cased and stripped to letters and
digits, as in 09. `stock` counts the launches dated on an earlier day.

isolation_day.parquet: id, date, stock, isolation_day, isolation_lag<LAG>

    python isolation_day.py
"""
from pathlib import Path
from urllib.parse import unquote

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
EMB = "sentence-transformers__all-mpnet-base-v2"
K, LAG, CHUNK = 5, 365, 512

r = pd.read_parquet(HERE.parent / "08-need-map" / "releases.parquet", columns=["id", "date", "sender", "needs"])
r = r[r.needs.str.len() > 0].sort_values(["date", "id"]).reset_index(drop=True)
first = r.needs.str[0]
e = pq.read_table(HERE.parent / "07-need-space" / "emb" / f"{EMB}.parquet")
e = e.filter(pc.is_in(e["text"], value_set=pa.array(first.unique())))
pos = pd.Series(np.arange(len(e)), index=e["text"].to_pylist())
V = e["vec"].combine_chunks().flatten().to_numpy().reshape(len(e), -1).astype(np.float32)
X = V[pos[first].to_numpy()]
del e, V
N = len(X)
snd = pd.factorize(r.sender.fillna(r.id).map(unquote).str.replace(r"\s*Related Links.*", "", regex=True)
	.str.replace(r"^/news/|/$", "", regex=True).str.lower().str.replace(r"[^a-z0-9]", "", regex=True))[0]
day = r.date.dt.normalize().to_numpy()
# First index of each launch's day: the launches before it are those dated on earlier days
dstart = np.searchsorted(day, day, side="left")
lstart = np.searchsorted(day, day - np.timedelta64(LAG, "D"), side="left")
print(N, "launches", flush=True)

iso = {"isolation_day": np.full(N, np.nan, np.float32), f"isolation_lag{LAG}": np.full(N, np.nan, np.float32)}
for c in range(0, N, CHUNK):
	rows = np.arange(c, min(c + CHUNK, N))
	hi = dstart[rows].max()
	if hi < K:
		continue
	S = X[rows] @ X[:hi].T
	S[snd[rows, None] == snd[:hi]] = -np.inf
	for name, first in ((f"isolation_lag{LAG}", lstart), ("isolation_day", dstart)):
		hi = first[rows].max()
		if hi < K:
			continue
		# Launches dated from each row's cut-off on are left out
		T = S[:, :hi] if name == "isolation_day" else S[:, :hi].copy()
		lo = first[rows].min()
		T[:, lo:][np.arange(lo, hi)[None, :] >= first[rows, None]] = -np.inf
		top = np.partition(T, -K, axis=1)[:, -K:] if hi > K else T
		iso[name][rows] = np.where(np.isfinite(top).all(1), 1 - top.mean(1), np.nan)
	if c % (100 * CHUNK) == 0:
		print(c, flush=True)

out = pd.DataFrame({"id": r.id, "date": r.date, "stock": dstart, **iso})
out.to_parquet(HERE / "isolation_day.parquet")
print(out.groupby(out.date.dt.year)[list(iso)].agg(["count", "mean", "std"]).round(4).to_string())
