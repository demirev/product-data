"""Competition and launches in need-space markets by year -> markets.csv.

A market is a need cluster of 11-ai-needs at one of LEVELS; a launch belongs to the cluster
of its first need (13-need-herding/launches.parquet, which also gives the normalised
sender). Launch descriptions and scores come from 14-product-novelty/launches.parquet, so
launches start in 2011.

For market m and year t, the window is the three calendar years before t. The incumbents
are the senders with a launch in m in the window; a launch of year t in m is an incumbent's
or an entrant's.

Competition, from the window's launches in m:
  window      launches
  incumbents  senders
  subst       substitutability: mean cosine similarity of `what_it_is` vectors over pairs of
              launches from different senders
  entry       share of launches by senders whose first launch in m is in the window
  ai          share of launches flagged by the AI classifier

Outcomes, from the launches of year t in m, for incumbents (`_inc`) and entrants (`_ent`):
  launches    launches
  scored      launches with importance_<H>
  top         scored launches in the top decile of importance_<H> among the scored launches
              of the same year and the same ventile of `back`, the similarity to earlier
              launches

markets.csv: level, cluster, year, window, incumbents, subst, entry, ai, launches_inc,
  launches_ent, scored_inc, scored_ent, top_inc, top_ent

    python markets.py
"""
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
EMB = "sentence-transformers__all-mpnet-base-v2"
LEVELS, YEARS, H = [32, 64, 128], range(2014, 2026), "2y"

l = pd.read_parquet(HERE.parent / "13-need-herding" / "launches.parquet", columns=["id", "date", "sender"] + [f"c{k}" for k in LEVELS])
l = l.merge(pd.read_parquet(HERE.parent / "14-product-novelty" / "launches.parquet", columns=["id", "what_it_is", "ai", "back", f"importance_{H}"]), on="id")
l = l.rename(columns={f"importance_{H}": "importance"}).reset_index(drop=True)
l["year"] = l.date.dt.year
e = pd.read_parquet(HERE.parent / "07-need-space" / "emb" / f"{EMB}.parquet")
X = np.stack(e.set_index("text").vec.loc[l.what_it_is]).astype(np.float64)
del e
s = l[l.importance.notna()]
ventile = s.groupby("year").back.transform(lambda b: pd.qcut(b.rank(method="first"), 20, labels=False))
l["scored"] = l.importance.notna()
l["top"] = (s.groupby([s.year, ventile]).importance.rank(pct=True) > 0.9).reindex(l.index, fill_value=False)
print(len(l), "launches,", l.sender.nunique(), "senders,", l.scored.sum(), "scored,", l.top.sum(), "top", flush=True)

out = []
for level in LEVELS:
	c = l[f"c{level}"].to_numpy()
	first = l.groupby([c, l.sender]).year.transform("min").to_numpy()
	for t in YEARS:
		w = np.flatnonzero(l.year.between(t - 3, t - 1))
		pair = pd.factorize(pd.MultiIndex.from_arrays([c[w], l.sender[w]]))[0]
		# Sum of similarities over all pairs is the squared norm of the summed vectors
		by_market, by_pair = np.zeros((level, X.shape[1])), np.zeros((pair.max() + 1, X.shape[1]))
		np.add.at(by_market, c[w], X[w])
		np.add.at(by_pair, pair, X[w])
		market_of_pair = np.zeros(pair.max() + 1, int)
		market_of_pair[pair] = c[w]
		n, n_pair = np.bincount(c[w], minlength=level), np.bincount(pair)
		same = np.bincount(market_of_pair, (by_pair ** 2).sum(1), level)
		same_n = np.bincount(market_of_pair, n_pair ** 2, level)
		m = pd.DataFrame({
			"level": level, "cluster": np.arange(level), "year": t, "window": n, "incumbents": np.bincount(market_of_pair, minlength=level),
			"subst": ((by_market ** 2).sum(1) - same) / (n ** 2 - same_n).clip(1),
			"entry": np.bincount(c[w], first[w] >= t - 3, level) / n.clip(1), "ai": np.bincount(c[w], l.ai[w], level) / n.clip(1),
		})
		y = l[l.year == t]
		inc = pd.MultiIndex.from_arrays([c[y.index], y.sender]).isin(pd.MultiIndex.from_arrays([c[w], l.sender[w]]))
		for name, k in (("inc", inc), ("ent", ~inc)):
			for v, weight in (("launches", k), ("scored", k & y.scored), ("top", k & y.top)):
				m[f"{v}_{name}"] = np.bincount(c[y.index], weight, level).astype(int)
		out.append(m[m.window > 0])
	print(level, flush=True)
out = pd.concat(out)
out[["level", "cluster", "year", "window", "incumbents", "subst", "entry", "ai"] + [f"{v}_{k}" for v in ("launches", "scored", "top") for k in ("inc", "ent")]].to_csv(HERE / "markets.csv", index=False)
