"""Reach and new-need share of each technology in need space -> reach.csv, novelty.csv.

A launch is a release of 08-need-map/releases.parquet with at least one need; its point is
the vector of its first need (07-need-space/emb/<EMB>.parquet). Two launches serve the
same need when their cosine distance is at most the radius. README.md explains both
measures in plain words.

Technologies are the narrow keyword series of 03-tech-waves (matched on header and lede)
and `ai_model`, the AI classifier's prediction. A technology's window runs from the first
to the last month in which its launch rate is at least half its peak (waves.txt, launch
group); a window still open in the last smoothed month runs to the end of the data.
`ai_model` takes the window of `ai`. The technology's launches are those in the window
that match it. The comparison launches are those in the window that match no series and
that the AI classifier does not flag. Rows with needs = unnamed leave out the technology's
launches whose first need names the technology (the broadest term list of its family).

Reach. DRAWS times, m of the technology's launches are drawn without replacement, and m
comparison launches with the same number per calendar year. `covered` is the share of
target launches within the radius of a drawn launch, averaged over draws, and `ratio` is
technology coverage over comparison coverage; lo and hi are the 2.5% and 97.5% quantiles
of the same ratio taken draw by draw. Target `stock` is every launch dated up to the end of
the window, target `before` every launch dated before the window.

New needs. A launch is `outside` if no launch dated before the window lies within the
radius. It is `new` if it is outside and, within one year after it, a launch from another
sender lies within the radius; only launches dated at least one year before the last
launch in the data are counted. `new_2y` is the same with two years (FOLLOW holds both
lengths in days). Comparison shares are weighted to the technology's distribution over
calendar years. Ratios are technology share over comparison share; intervals are 95% from
BOOT bootstrap resamples of senders. `followers_same` is the share of the followers of the
technology's new launches that match the technology, and `window_share` the technology's
share of all launches in the window.

reach.csv: technology, needs, target, radius, m, n_tech, n_comparison, n_target,
  covered_tech, covered_comparison, ratio, ratio_lo, ratio_hi
novelty.csv: technology, needs, radius, onset, end, n_before, window_share, then for
  measure in (outside, new, new_2y): <measure>_n_tech, <measure>_n_comparison,
  <measure>_tech, <measure>_comparison, <measure>_ratio, <measure>_lo, <measure>_hi; then
  followers_same, followers_same_2y

    python measures.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import sparse

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "03-tech-waves"))
from wave_terms import COMBINED, PARENT  # noqa: E402

EMB = "sentence-transformers__all-mpnet-base-v2"
RADII, SIZES, FOLLOW = [0.3, 0.4, 0.5], [25, 50, 100, 200, 400], {"new": 365, "new_2y": 730}
DRAWS, BOOT, CHUNK, MIN_LAUNCHES = 200, 500, 1024, 30

r = pd.read_parquet(HERE.parent / "08-need-map" / "releases.parquet", columns=["id", "date", "sender", "needs", "waves", "ai"])
r = r[r.needs.str.len() > 0].sort_values(["date", "id"]).reset_index(drop=True)
e = pd.read_parquet(HERE.parent / "07-need-space" / "emb" / f"{EMB}.parquet")
vec = dict(zip(e.text, e.vec))
X = np.stack([vec[n[0]] for n in r.needs])
N = len(X)
date, year = r.date.to_numpy(), r.date.dt.year.to_numpy()
sender = pd.factorize(r.sender.fillna(r.id))[0]
waves = [l.split() for l in open(HERE.parent / "03-tech-waves" / "waves.txt")]
waves = {w[0]: w for w in waves if len(w) == 8 and w[1] == "launch"}
last_month = max(w[5] for w in waves.values())
member = {s: r.waves.map(lambda h: s in h).to_numpy() for s in waves if not s.endswith("_broad")}
member["ai_model"] = r.ai.to_numpy()
untouched = (r.waves.str.len() == 0).to_numpy() & ~member["ai_model"]
print(N, "launches,", untouched.sum(), "match no technology", flush=True)

pairs = []
for c in range(0, N, CHUNK):
	S = X[c:c + CHUNK] @ X.T
	i, j = np.nonzero(S >= 1 - RADII[-1])
	pairs.append((i + c, j, 1 - S[i, j]))
pi, pj, pd_ = (np.concatenate(a) for a in zip(*pairs))
# Every launch is within the radius of itself
pd_[pi == pj] = 0
gap = (date[pj] - date[pi]) / np.timedelta64(1, "D")
follows = {f: (gap > 0) & (gap <= days) & (sender[pj] != sender[pi]) for f, days in FOLLOW.items()}
eligible = {f: date + np.timedelta64(days, "D") <= date[-1] for f, days in FOLLOW.items()}

rng = np.random.default_rng(0)
boot = np.vstack([np.ones(sender.max() + 1, int), rng.multinomial(sender.max() + 1, np.full(sender.max() + 1, 1 / (sender.max() + 1)), BOOT)])
reach, novelty = [], []
for tech, is_tech in member.items():
	w = waves["ai" if tech == "ai_model" else tech]
	onset = np.datetime64(w[4] + "-01")
	end = date[-1] if w[5] == last_month else np.datetime64(w[5]) + np.timedelta64(1, "M") + np.timedelta64(0, "D")
	window = (date >= onset) & (date < end) if w[5] != last_month else date >= onset
	family = "ai" if tech == "ai_model" else tech
	while family in PARENT:
		family = PARENT[family]
	named = r.needs.map(lambda n: bool(COMBINED[family].search(n[0]))).to_numpy()
	before, comparison = date < onset, window & untouched
	targets = {"stock": before | window, "before": before}
	for needs, T in (("all", window & is_tech), ("unnamed", window & is_tech & ~named)):
		if T.sum() < MIN_LAUNCHES:
			continue
		print(tech, needs, w[4], w[5], T.sum(), "launches,", comparison.sum(), "comparison,", before.sum(), "before", flush=True)
		a, b = np.flatnonzero(T), np.flatnonzero(comparison)
		by_year = {y: b[year[b] == y] for y in np.unique(year[b])}
		for radius in RADII:
			k = pd_ <= radius
			A = sparse.csr_matrix((np.ones(k.sum(), np.int32), (pi[k], pj[k])), shape=(N, N))
			for m in [m for m in SIZES if m <= len(a)]:
				cov = np.empty((DRAWS, 2, 2))
				for d in range(DRAWS):
					s = rng.choice(a, m, replace=False)
					ys, counts = np.unique(year[s], return_counts=True)
					c = np.concatenate([rng.choice(by_year[y], min(n, len(by_year[y])), replace=False) for y, n in zip(ys, counts)])
					for g, sample in enumerate((s, c)):
						hit = np.asarray(A[sample].sum(0)).ravel() > 0
						cov[d, g] = [hit[t].mean() for t in targets.values()]
				for q, (name, t) in enumerate(targets.items()):
					mean = cov[:, :, q].mean(0)
					reach.append([tech, needs, name, radius, m, len(a), len(b), t.sum(), *mean, mean[0] / mean[1], *np.quantile(cov[:, 0, q] / cov[:, 1, q], [0.025, 0.975])])

			outside = np.asarray(A[:, before].sum(1)).ravel() == 0
			followed = {f: np.bincount(pi[k & follows[f]], minlength=N) > 0 for f in FOLLOW}
			row = [tech, needs, radius, w[4], w[5], before.sum(), T.sum() / window.sum()]
			for v, keep in [(outside, window)] + [(outside & followed[f], window & eligible[f]) for f in FOLLOW]:
				ia, ib = np.flatnonzero(T & keep), np.flatnonzero(comparison & keep)
				wa, wb = boot[:, sender[ia]], boot[:, sender[ib]]
				with np.errstate(invalid="ignore", divide="ignore"):
					share_a = wa @ v[ia] / wa.sum(1)
					# Comparison share per year, weighted by the technology's launches in that year
					share_b = sum(wa[:, year[ia] == y].sum(1) / wa.sum(1) * (wb[:, year[ib] == y] @ v[ib][year[ib] == y]) / wb[:, year[ib] == y].sum(1) for y in np.unique(year[ia])) + np.zeros(len(boot))
					ratio = share_a / share_b
				share_b = share_b if len(ia) else share_b + np.nan
				row += [len(ia), len(ib), share_a[0], share_b[0], ratio[0], *np.nanquantile(ratio[1:], [0.025, 0.975])]
			for f in FOLLOW:
				p = k & follows[f] & (T & outside & eligible[f])[pi]
				row.append(is_tech[pj[p]].mean() if p.any() else np.nan)
			novelty.append(row)

pd.DataFrame(reach, columns=["technology", "needs", "target", "radius", "m", "n_tech", "n_comparison", "n_target", "covered_tech", "covered_comparison", "ratio", "ratio_lo", "ratio_hi"]).to_csv(HERE / "reach.csv", index=False)
cols = [f"{m}_{c}" for m in ("outside", *FOLLOW) for c in ("n_tech", "n_comparison", "tech", "comparison", "ratio", "lo", "hi")]
pd.DataFrame(novelty, columns=["technology", "needs", "radius", "onset", "end", "n_before", "window_share", *cols, "followers_same", "followers_same_2y"]).to_csv(HERE / "novelty.csv", index=False)
