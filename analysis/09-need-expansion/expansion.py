"""Two yearly measures of whether launches move into needs that earlier launches did not serve,
and one per launch of how its product differs from earlier products serving nearby needs
-> territory.csv, isolation.csv, curves.csv, launches.parquet.

A launch is a release of 08-need-map/releases.parquet with at least one need; its point is
the vector of its first need (07-need-space/emb/<EMB>.parquet). Distances are cosine
distances. Launches are ordered by date, and a launch's year is its calendar year.

New territory. A launch is on new territory at radius r if no earlier launch lies within r
of it. The benchmark reassigns the launches to the dates at random, SHUFFLES times, and
counts new territory the same way: it is the rate a year would show if the mix of needs
were the same in every year, given the number of launches before it. Over all years the
dated and shuffled counts are close to equal, so expansion shows as a dated rate below the
shuffled one in early years and above it in late years.

Isolation. For year t the stock is every launch dated before t. A stock member's
isolation is the mean distance to its K nearest stock launches from other calendar years
than its own. A launch of year t is compared with the members of each stock year s in
turn, its isolation measured the same way they are measured, against the stock without
year s, and its percentile is the share of all stock members that are less isolated.
`area` is the mean percentile minus one half: the area between the diagonal and the CDF of
the percentiles, and the probability that a new launch is more isolated than a stock
member, minus one half. `tail` is the share of new launches above the stock's TAIL
quantile, minus 1 - TAIL. Both are zero when new launches are spaced like the stock.
Intervals are 95% from DRAWS bootstrap resamples of the year's senders, the stock held
fixed. The first year measured is the third in the data, when the stock spans two years.
`isolation_other` is a launch's isolation against the stock without its own sender's
launches.

Differentiation. A launch's need peers at radius r are the launches of other senders dated
before its day whose need lies within r of its need. `differentiation_<r>` is the mean
cosine distance between its product vector, that of its `what_it_is` sentence, and theirs;
it is missing for a launch without peers, and `peers_<r>` counts them.
`differentiation_net_<r>` is the mean over the same peers of the product distance minus
the mean product distance of all peer pairs at the same need distance (bins of BIN), so it
is zero for a launch whose products differ from its peers' as much as their need distances
predict. A sender is its
name with any "Related Links" tail removed, lower-cased and stripped to letters and digits.

territory.csv: year, radius, n, new, shuffled, shuffled_lo, shuffled_hi (shares of the
  year's n launches; lo and hi are the 2.5% and 97.5% quantiles over shuffles)
isolation.csv: year, stock, n, area, area_lo, area_hi, tail, tail_lo, tail_hi
curves.csv: year, percentile, cdf (share of the year's launches at or below the percentile)
launches.parquet: id, date, sender, new_<radius>, isolation (mean distance to the K nearest
  launches of the whole stock of the launch's year), isolation_other, percentile,
  peers_<radius>, differentiation_<radius>, differentiation_net_<radius>

    python expansion.py
"""
from pathlib import Path
from urllib.parse import unquote

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
EMB = "sentence-transformers__all-mpnet-base-v2"
RADII, K, TAIL, BIN = [0.3, 0.4, 0.5], 5, 0.9, 0.01
SHUFFLES, DRAWS, CHUNK = 200, 1000, 1024

r = pd.read_parquet(HERE.parent / "08-need-map" / "releases.parquet", columns=["id", "date", "sender", "needs", "what_it_is"])
r = r[r.needs.str.len() > 0].sort_values(["date", "id"]).reset_index(drop=True)
e = pd.read_parquet(HERE.parent / "07-need-space" / "emb" / f"{EMB}.parquet")
vec = dict(zip(e.text, e.vec))
X = np.stack([vec[n[0]] for n in r.needs])
P = np.stack([vec[t] for t in r.what_it_is])
N = len(X)
years, yi = np.unique(r.date.dt.year, return_inverse=True)
Y = len(years)
start = np.searchsorted(yi, np.arange(Y + 1))
n_year = np.diff(start)
snd = pd.factorize(r.sender.fillna(r.id).map(unquote).str.replace(r"\s*Related Links.*", "", regex=True)
	.str.replace(r"^/news/|/$", "", regex=True).str.lower().str.replace(r"[^a-z0-9]", "", regex=True))[0]
print(N, "launches,", years[0], "to", years[-1], flush=True)

# One pass over the similarity matrix: each launch's K highest similarities to the launches
# of every year, with and without the launch's own sender, and all pairs within the
# largest radius with their product similarity
top = np.full((N, Y, K), -np.inf, np.float32)
top_other = np.full((N, Y, K), -np.inf, np.float32)
pairs = []
for c in range(0, N, CHUNK):
	S = X[c:c + CHUNK] @ X.T
	Q = P[c:c + CHUNK] @ P.T
	S[np.arange(len(S)), np.arange(c, c + len(S))] = -np.inf
	for j in range(Y):
		k = min(K, n_year[j])
		top[c:c + CHUNK, j, :k] = np.partition(S[:, start[j]:start[j + 1]], -k, axis=1)[:, -k:]
	i, j = np.nonzero(S >= 1 - RADII[-1])
	pairs.append((i + c, j, 1 - S[i, j], Q[i, j]))
	S[snd[c:c + CHUNK, None] == snd] = -np.inf
	for j in range(Y):
		k = min(K, n_year[j])
		top_other[c:c + CHUNK, j, :k] = np.partition(S[:, start[j]:start[j + 1]], -k, axis=1)[:, -k:]
pi, pj, pd_, ps = (np.concatenate(a) for a in zip(*pairs))
del S, Q
print(len(pi), "pairs within", RADII[-1], flush=True)

rng = np.random.default_rng(0)
orders = [np.arange(N)] + [rng.permutation(N) for _ in range(SHUFFLES)]
rows = []
for radius in RADII:
	a, b = pi[pd_ <= radius], pj[pd_ <= radius]
	rate = np.empty((len(orders), Y))
	for s, pos in enumerate(orders):
		new = np.ones(N, bool)
		new[a[pos[b] < pos[a]]] = False
		if s == 0:
			r[f"new_{radius}"] = new
		# A launch at position p takes the year of the p-th date
		rate[s] = np.bincount(yi[pos[new]], minlength=Y) / n_year
	lo, hi = np.quantile(rate[1:], [0.025, 0.975], axis=0)
	rows += zip(years, [radius] * Y, n_year, rate[0], rate[1:].mean(0), lo, hi)
pd.DataFrame(rows, columns=["year", "radius", "n", "new", "shuffled", "shuffled_lo", "shuffled_hi"]).to_csv(HERE / "territory.csv", index=False)

grid = np.linspace(0, 1, 101)
r["isolation"] = r["percentile"] = np.nan
rows, curves = [], []
for t in range(2, Y):
	cand = top[:start[t + 1], :t].copy()
	full = 1 - np.partition(cand[start[t]:].reshape(n_year[t], -1), -K, axis=1)[:, -K:].mean(1)
	below = np.zeros(n_year[t])
	for s in range(t):
		# Members of year s and the new launches, both against the stock without year s
		c = cand[np.r_[start[s]:start[s + 1], start[t]:start[t + 1]]]
		c[:, s] = -np.inf
		iso = 1 - np.partition(c.reshape(len(c), -1), -K, axis=1)[:, -K:].mean(1)
		below += np.searchsorted(np.sort(iso[:n_year[s]]), iso[n_year[s]:])
	u = below / start[t]
	r.loc[start[t]:start[t + 1] - 1, "isolation"], r.loc[start[t]:start[t + 1] - 1, "percentile"] = full, u
	sender = r.sender[start[t]:start[t + 1]]
	g = pd.factorize(sender.fillna(r.id[sender.index]))[0]
	w = rng.multinomial(g.max() + 1, np.full(g.max() + 1, 1 / (g.max() + 1)), DRAWS)[:, g]
	stats = []
	for v, null in ((u, 0.5), (u > TAIL, 1 - TAIL)):
		stats += [v.mean() - null, *np.quantile(w @ v / w.sum(1) - null, [0.025, 0.975])]
	rows.append([years[t], start[t], n_year[t], *stats])
	curves += zip([years[t]] * len(grid), grid, np.searchsorted(np.sort(u), grid, side="right") / len(u))
pd.DataFrame(rows, columns=["year", "stock", "n", "area", "area_lo", "area_hi", "tail", "tail_lo", "tail_hi"]).to_csv(HERE / "isolation.csv", index=False)
r["isolation_other"] = np.nan
for t in range(2, Y):
	c = top_other[start[t]:start[t + 1], :t].reshape(n_year[t], -1)
	r.loc[start[t]:start[t + 1] - 1, "isolation_other"] = 1 - np.partition(c, -K, axis=1)[:, -K:].mean(1)
pd.DataFrame(curves, columns=["year", "percentile", "cdf"]).to_csv(HERE / "curves.csv", index=False)
day = r.date.dt.normalize().to_numpy()
peer = (day[pj] < day[pi]) & (snd[pj] != snd[pi])
nb = np.clip(pd_ / BIN, 0, None).astype(np.int32)
fit = np.bincount(nb[peer], weights=ps[peer]) / np.bincount(nb[peer])
print("product distance of peer pairs by need distance:", dict(zip(np.round(np.arange(len(fit)) * BIN, 2)[::5].tolist(), np.round(1 - fit[::5], 3).tolist())))
excess = fit[np.minimum(nb, len(fit) - 1)] - ps
for radius in RADII:
	m = peer & (pd_ <= radius)
	n = np.bincount(pi[m], minlength=N)
	r[f"peers_{radius}"] = n
	r[f"differentiation_{radius}"] = 1 - np.bincount(pi[m], weights=ps[m], minlength=N) / np.where(n > 0, n, np.nan)
	r[f"differentiation_net_{radius}"] = np.bincount(pi[m], weights=excess[m], minlength=N) / np.where(n > 0, n, np.nan)
r.drop(columns=["needs", "what_it_is"]).to_parquet(HERE / "launches.parquet")
print(pd.read_csv(HERE / "territory.csv").pivot(index="year", columns="radius", values=["new", "shuffled"]).round(3).to_string())
print(pd.read_csv(HERE / "isolation.csv").round(3).to_string(index=False))
d = [f"differentiation{s}_{x}" for s in ("", "_net") for x in RADII]
print(r.groupby(r.date.dt.year).agg(**{f"with_peers_{x}": (f"peers_{x}", lambda v: (v > 0).mean()) for x in RADII},
	**{c: (c, "mean") for c in d}).round(3).to_string())
print("correlation with isolation:", r[["isolation", "isolation_other"] + d].corr(method="spearman").isolation.round(2).to_dict())
