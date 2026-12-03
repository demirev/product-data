"""Need clusters behind the shift in each measure after each shock -> clusters.csv.

Launches and their detrended, standardised measures come from detrended.parquet (event.R,
all launches, log-stock trend). For each shock, measure and post window, the change in the
mean from the pre window (k = -12 to -1) is split over the 64 need clusters of
13-need-herding (names from 11-ai-needs/ai_needs.xlsx). With s a cluster's share of the
window's launches and m its mean, `within` = mean share times the change in m, and `mix` =
the change in share times the cluster's mean over the two windows less the overall mean
over the two windows. They sum over clusters to the change in the overall mean. A cluster
absent from one window takes its other window's mean there.

clusters.csv: shock, measure, window, c64, name, n_pre, n_post, share_pre, share_post,
  mean_pre, mean_post, within, mix, total, examples (the first needs of the cluster's EXAMPLES
  launches with the highest value in the post window), products (their `what_it_is`)

    python clusters.py
"""
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
EXAMPLES = 4
WINDOWS = {"0 to 6": (0, 6), "7 to 18": (7, 18), "19 to 36": (19, 36)}

d = pd.read_parquet(HERE / "detrended.parquet")
d = d[d.measure.isin(["isolation_day", "isolation_lag365", "differentiation"])]
p = pd.read_parquet(HERE / "panel.parquet", columns=["id", "c64", "need", "what_it_is"])
names = pd.read_excel(HERE.parent / "11-ai-needs" / "ai_needs.xlsx", sheet_name="64").set_index("c64").name
d = d.merge(p, on="id")
rows = []
for (shock, measure), g in d.groupby(["shock", "measure"]):
	pre = g[g.k.between(-12, -1)]
	for w, (a, b) in WINDOWS.items():
		post = g[g.k.between(a, b)]
		if post.empty:
			continue
		t = pd.DataFrame({"n_pre": pre.groupby("c64").size(), "n_post": post.groupby("c64").size(),
			"mean_pre": pre.groupby("c64").y.mean(), "mean_post": post.groupby("c64").y.mean()}).fillna({"n_pre": 0, "n_post": 0})
		t["mean_pre"] = t.mean_pre.fillna(t.mean_post)
		t["mean_post"] = t.mean_post.fillna(t.mean_pre)
		t["share_pre"], t["share_post"] = t.n_pre / len(pre), t.n_post / len(post)
		t["within"] = (t.share_pre + t.share_post) / 2 * (t.mean_post - t.mean_pre)
		t["mix"] = (t.share_post - t.share_pre) * ((t.mean_pre + t.mean_post) / 2 - (pre.y.mean() + post.y.mean()) / 2)
		t["total"] = t.within + t.mix
		top = post.sort_values("y", ascending=False).groupby("c64").head(EXAMPLES)
		t["examples"] = top.groupby("c64").need.agg(" | ".join)
		t["products"] = top.groupby("c64").what_it_is.agg(" | ".join)
		t = t.reset_index().assign(shock=shock, measure=measure, window=w, name=lambda x: x.c64.map(names))
		rows.append(t)
		print(f"\n{shock}, {measure}, {w}: change {post.y.mean() - pre.y.mean():+.3f} sd = within {t.within.sum():+.3f} + mix {t.mix.sum():+.3f}")
		print(t.reindex(t.total.abs().sort_values(ascending=False).index).head(8)[
			["c64", "name", "share_pre", "share_post", "mean_pre", "mean_post", "within", "mix", "total", "examples"]]
			.round(3).to_string(index=False, max_colwidth=90))
out = pd.concat(rows)[["shock", "measure", "window", "c64", "name", "n_pre", "n_post", "share_pre", "share_post", "mean_pre",
	"mean_post", "within", "mix", "total", "examples", "products"]]
out.to_csv(HERE / "clusters.csv", index=False)
