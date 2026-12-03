"""Novelty, impact and importance of each launch, from the similarity of its description to
earlier and later launches, after Kelly, Papanikolaou, Seru and Taddy (2021)
-> launches.parquet, technologies.csv, yearly.csv, overall.csv, top.csv.

A launch is a release of 08-need-map/releases.parquet with at least one need, dated START
or later; its point is the vector of its `what_it_is` sentence
(07-need-space/emb/<EMB>.parquet). Two launches are similar if their cosine similarity is
at least CUT and they come from different senders. A sender is its name with any "Related
Links" tail removed, lower-cased and stripped to letters and digits.

`back` is the sum of a launch's similarities to the similar launches dated in the BACK days
before its own day, and `fwd_<h>` the same sum over the FWD[h] days after it. Launches of
its own day are in neither window.

    novelty        = -log(back + CUT)
    impact_<h>     = log(fwd_<h> + CUT)
    importance_<h> = impact_<h> + novelty, the log of forward over backward similarity

each minus its mean over the launches of the same calendar year. Adding CUT counts one
similar launch at the cut-off on each side, which gives a score to launches with no similar
launch. A score is missing when its window reaches outside the data: novelty in the first
BACK days, impact in the last FWD[h] days, importance in both.

overall.csv holds, by year, the mean importance before centring, with each sum taken per
launch in its window: log((fwd_<h> + CUT) / launches in the forward window) minus
log((back + CUT) / launches in the backward window). The windows differ in length and CUT
weighs more in a short one, so the level of the mean depends on h.

Technologies are the narrow keyword series of 03-tech-waves (the `waves` column) and
`ai_model`, the AI classifier's flag. A technology's mean score is taken over its launches,
so it is the difference from all launches of the same years. technologies.csv takes, for
each horizon h, the launches that have importance_<h>, so its three scores describe the
same launches. Intervals are 95% from BOOT bootstrap resamples of senders.

launches.parquet: id, date, sender (normalised), product, what_it_is, ai, waves, back,
  fwd_<h>, novelty, impact_<h>, importance_<h>
technologies.csv: technology, horizon, score (novelty, impact, importance), n, mean, lo, hi
yearly.csv: technology (`all` for every launch), year, score, n, mean
overall.csv: year, horizon, n, mean, lo, hi
top.csv: the TOP launches of each year by importance_<MAIN>: year, date, sender, product,
  what_it_is, back, fwd_<MAIN>, importance_<MAIN>

    python novelty.py
"""
from pathlib import Path
from urllib.parse import unquote

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
EMB = "sentence-transformers__all-mpnet-base-v2"
START, CUT, BACK, FWD, MAIN = "2011-01-01", 0.5, 1826, {"1y": 365, "2y": 730, "5y": 1826}, "2y"
BOOT, TOP, CHUNK = 500, 20, 512

r = pd.read_parquet(HERE.parent / "08-need-map" / "releases.parquet", columns=["id", "date", "sender", "product", "what_it_is", "needs", "ai", "waves"])
r = r[(r.needs.str.len() > 0) & (r.date >= START)].sort_values(["date", "id"]).reset_index(drop=True).drop(columns="needs")
r["sender"] = (r.sender.fillna(r.id).map(unquote).str.replace(r"\s*Related Links.*", "", regex=True)
	.str.replace(r"^/news/|/$", "", regex=True).str.lower().str.replace(r"[^a-z0-9]", "", regex=True))
e = pd.read_parquet(HERE.parent / "07-need-space" / "emb" / f"{EMB}.parquet")
vec = dict(zip(e.text, e.vec))
X = np.stack([vec[t] for t in r.what_it_is])
N = len(X)
g = pd.factorize(r.sender)[0]
day = (r.date.dt.normalize() - pd.Timestamp(START)).dt.days.to_numpy()
year = r.date.dt.year
print(N, "launches,", g.max() + 1, "senders,", r.date.min().date(), "to", r.date.max().date(), flush=True)

# Launches are in date order, so each window is a range of columns
edge = {"back": (np.searchsorted(day, day - BACK), np.searchsorted(day, day))}
for h, f in FWD.items():
	edge[f"fwd_{h}"] = (np.searchsorted(day, day, "right"), np.searchsorted(day, day + f, "right"))
sums = {k: np.zeros(N) for k in edge}
for c in range(0, N, CHUNK):
	S = X[c:c + CHUNK] @ X.T
	S[(S < CUT) | (g[c:c + CHUNK, None] == g)] = 0
	C = np.pad(np.cumsum(S, axis=1, dtype=np.float64), ((0, 0), (1, 0)))
	rows = np.arange(len(S))
	for k, (a, b) in edge.items():
		sums[k][c:c + CHUNK] = C[rows, b[c:c + CHUNK]] - C[rows, a[c:c + CHUNK]]
r = r.assign(**sums)

r["novelty"] = -np.log(r.back + CUT).where(day >= BACK)
for h, f in FWD.items():
	r[f"impact_{h}"] = np.log(r[f"fwd_{h}"] + CUT).where(day + f <= day.max())
	r[f"importance_{h}"] = r[f"impact_{h}"] + r.novelty
rng = np.random.default_rng(0)
overall = []
for h in FWD:
	ok = r[f"importance_{h}"].notna().to_numpy()
	a, b = edge[f"fwd_{h}"]
	v = r[f"importance_{h}"][ok] + np.log((edge["back"][1] - edge["back"][0])[ok] / (b - a)[ok])
	for y, d in v.groupby(year[ok]):
		gs = pd.factorize(r.sender[d.index])[0]
		w = rng.multinomial(gs.max() + 1, np.full(gs.max() + 1, 1 / (gs.max() + 1)), BOOT)[:, gs]
		overall.append([y, h, len(d), d.mean(), *np.quantile(w @ d.to_numpy() / w.sum(1), [0.025, 0.975])])
overall = pd.DataFrame(overall, columns=["year", "horizon", "n", "mean", "lo", "hi"])
overall.to_csv(HERE / "overall.csv", index=False)
scores = [c for c in r.columns if c.split("_")[0] in ("novelty", "impact", "importance")]
r[scores] -= r.groupby(year)[scores].transform("mean")
r.to_parquet(HERE / "launches.parquet")

tech = {s: r.waves.map(lambda w: s in w).to_numpy() for s in sorted({s for w in r.waves for s in w if not s.endswith("_broad")})}
tech["ai_model"] = r.ai.to_numpy()
long = r.assign(year=year).melt("year", scores, "score", ignore_index=False).dropna()
yearly = [long[is_t[long.index]].groupby(["year", "score"]).value.agg(n="size", mean="mean").reset_index().assign(technology=t)
	for t, is_t in {"all": np.ones(N, bool), **tech}.items()]
pd.concat(yearly)[["technology", "year", "score", "n", "mean"]].to_csv(HERE / "yearly.csv", index=False)
pooled = []
for t, is_t in tech.items():
	for h in FWD:
		d = r[is_t & r[f"importance_{h}"].notna()]
		if d.empty:
			continue
		gs = pd.factorize(d.sender)[0]
		w = rng.multinomial(gs.max() + 1, np.full(gs.max() + 1, 1 / (gs.max() + 1)), BOOT)[:, gs]
		for s in ("novelty", "impact", "importance"):
			v = d[s if s == "novelty" else f"{s}_{h}"].to_numpy()
			pooled.append([t, h, s, len(d), v.mean(), *np.quantile(w @ v / w.sum(1), [0.025, 0.975])])
pooled = pd.DataFrame(pooled, columns=["technology", "horizon", "score", "n", "mean", "lo", "hi"])
pooled.to_csv(HERE / "technologies.csv", index=False)

m = f"importance_{MAIN}"
top = r.assign(year=year).dropna(subset=m).sort_values(["year", m], ascending=[True, False]).groupby("year").head(TOP)
top[["year", "date", "sender", "product", "what_it_is", "back", f"fwd_{MAIN}", m]].to_csv(HERE / "top.csv", index=False)

scored = r[r[m].notna()]
print(len(scored), "launches with", m, "| no similar launch before:", round((scored.back == 0).mean(), 3),
	"| none after:", round((scored[f"fwd_{MAIN}"] == 0).mean(), 3),
	"| correlation of novelty and impact:", round(scored.novelty.corr(scored[f"impact_{MAIN}"]), 2))
print(pooled[pooled.horizon == MAIN].pivot(index=["technology", "n"], columns="score", values="mean").round(2).to_string())
print(overall.pivot(index="year", columns="horizon", values="mean").round(3).to_string())
