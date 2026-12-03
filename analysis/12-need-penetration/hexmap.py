"""Hexagonal maps of need space shaded by the share of launches naming AI, in three periods -> hexmap.png
(slide width, 13.33 x 6.2 inches, leaving room for a slide title).

A launch is placed at its first need statement in the t-SNE layout of 08-need-map
(needs.parquet, k = 0). AI launches match the `ai` keyword series of 03-tech-waves (the
`waves` column of releases.parquet). A hexagon is shaded once it holds at least MIN launches
in the period; others are grey. Region labels name need clusters of 11-ai-needs
(clusters.parquet), placed at the densest cell of the cluster on a 16 x 16 grid.

    python hexmap.py
"""
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.patheffects as pe  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import BoundaryNorm, ListedColormap  # noqa: E402

HERE = Path(__file__).resolve().parent
GRID, MIN, EXT = 42, 10, (-112, 112, -112, 112)
PERIODS = [(2017, 2019), (2021, 2022), (2025, 2026)]
BOUNDS = [0, .02, .05, .10, .20, .35, .50, .75, 1.0]
INK, MUTED, BLANK = "#222222", "#666666", "#e4e4e4"
# Short names for 11-ai-needs clusters: c32 ids, and c128 72 ("build, govern and secure AI systems")
LAB = {8: "enterprise IT", 3: "business finance\nand workforce", 7: "marketing and sales", 9: "healthcare",
	0: "food", 12: "electrical power", "ai": "AI systems"}

n = pd.read_parquet(HERE.parent / "08-need-map" / "needs.parquet", columns=["row", "k", "text", "tsne_x", "tsne_y"]).query("k == 0")
r = pd.read_parquet(HERE.parent / "08-need-map" / "releases.parquet", columns=["row", "date", "waves"])
c = pd.read_parquet(HERE.parent / "11-ai-needs" / "clusters.parquet", columns=["text", "c32", "c128"])
D = n.merge(r, on="row").merge(c, on="text", how="left")
D["year"] = D.date.dt.year
D["ai"] = D.waves.map(lambda w: "ai" in w).astype(float)

pos = {}
for k in LAB:
	s = D[D.c128 == 72] if k == "ai" else D[D.c32 == k]
	h, xe, ye = np.histogram2d(s.tsne_x, s.tsne_y, bins=16, range=[EXT[:2], EXT[2:]])
	i, j = np.unravel_index(h.argmax(), h.shape)
	pos[k] = ((xe[i] + xe[i + 1]) / 2, (ye[j] + ye[j + 1]) / 2)
print({LAB[k].replace("\n", " "): tuple(round(v) for v in pos[k]) for k in LAB})

plt.rcParams.update({"font.size": 13, "text.color": INK, "axes.labelcolor": INK, "xtick.color": MUTED})
cmap = ListedColormap(plt.get_cmap("Blues")(np.linspace(0.15, 1, len(BOUNDS) - 1)))
fig, axs = plt.subplots(1, 3, figsize=(13.333, 6.2), layout="constrained")
for ax, (y0, y1) in zip(axs, PERIODS):
	s = D[D.year.between(y0, y1)]
	ax.hexbin(D.tsne_x, D.tsne_y, gridsize=GRID, extent=EXT, mincnt=1, cmap=ListedColormap([BLANK]), linewidths=0.2, edgecolors="white")
	hb = ax.hexbin(s.tsne_x, s.tsne_y, C=s.ai, reduce_C_function=lambda v: np.mean(v) if len(v) >= MIN else np.nan,
		gridsize=GRID, extent=EXT, cmap=cmap, norm=BoundaryNorm(BOUNDS, cmap.N), linewidths=0.2, edgecolors="white")
	for k, (x, y) in pos.items():
		ax.text(x, y, LAB[k], fontsize=10.5, ha="center", va="center", color=INK, path_effects=[pe.withStroke(linewidth=3, foreground="white")])
	ax.set(xlim=EXT[:2], ylim=EXT[2:], xticks=[], yticks=[], aspect="equal")
	ax.axis("off")
	ax.set_title(f"{y0}–{y1}\n{len(s):,} launches, {s.ai.mean():.0%} naming AI", fontsize=15, color=INK)
cb = fig.colorbar(hb, ax=axs, orientation="horizontal", fraction=0.05, pad=0.02, aspect=45, shrink=0.7, ticks=BOUNDS)
cb.ax.set_xticklabels([f"{b:.0%}" for b in BOUNDS])
cb.set_label(f"Share of launches naming AI in the hexagon (grey: fewer than {MIN} launches in the period)", color=INK)
cb.outline.set_visible(False)
fig.savefig(HERE / "hexmap.png", dpi=200, facecolor="white")
