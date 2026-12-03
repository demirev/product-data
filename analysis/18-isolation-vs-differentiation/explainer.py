"""Schematic slide figure explaining isolation and differentiation -> explainer.png.

The points are made up for illustration. Left: need space with earlier launches, and two
new launches joined to their five nearest earlier launches. Right: the need peers of a new
launch (earlier launches of other senders whose need lies within radius r), and the same
launches in product space, where differentiation is the distance to the peers' products.
Definitions as in 09-need-expansion (`isolation_other`, `differentiation_net_0.4`).

    python explainer.py
"""
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle, FancyArrowPatch  # noqa: E402

HERE = Path(__file__).resolve().parent
INK, MUTED, GREY, NEW, PEER = "#222222", "#666666", "#c9c9c9", "#eb6834", "#2a78d6"
plt.rcParams.update({"font.size": 13, "text.color": INK, "mathtext.fontset": "dejavusans"})
rng = np.random.default_rng(3)

fig = plt.figure(figsize=(13.333, 7.5))
fig.patch.set_facecolor("white")
fig.add_artist(plt.Line2D([0.5, 0.5], [0.06, 0.94], color="#dddddd", linewidth=1))

# Isolation: a crowded region and a sparse one
ax = fig.add_axes([0.03, 0.30, 0.44, 0.48])
stock = np.vstack([rng.normal(c, s, (m, 2)) for c, s, m in [((3.2, 5.6), 1.0, 60), ((6.6, 2.6), 0.8, 35), ((10.6, 6.6), 0.9, 30)]]
	+ [rng.uniform((0.5, 0.5), (12.5, 9.1), (25, 2))])
a, b = np.array([3.4, 5.3]), np.array([8.9, 4.6])
stock = stock[(np.linalg.norm(stock - b, axis=1) > 1.8) & (np.linalg.norm(stock - a, axis=1) > 0.45)]
ax.scatter(*stock.T, s=28, color=GREY, zorder=2)
for p, name, txt, dx in [(a, "A", "low isolation", -0.4), (b, "B", "high isolation", 1.6)]:
	for q in stock[np.argsort(np.linalg.norm(stock - p, axis=1))[:5]]:
		ax.plot(*np.c_[p, q], color=NEW, linewidth=1.4, zorder=3)
		ax.scatter(*q, s=40, color=MUTED, zorder=4)
	ax.scatter(*p, s=260, marker="*", color=NEW, edgecolor="white", linewidth=1, zorder=5)
	ax.annotate(f"{name}: {txt}", p, xytext=(p[0] + dx, p[1] - 1.5 if name == "A" else p[1] - 2.2), fontsize=12.5, weight="bold",
		ha="center", color=INK, bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="none", alpha=0.85), zorder=6)
ax.set(xlim=(0, 13), ylim=(0, 9.6), xticks=[], yticks=[], aspect="equal")
ax.set_xlabel("need space", color=MUTED)
for sp in ax.spines.values():
	sp.set_color("#bbbbbb")
fig.text(0.25, 0.93, "Isolation", fontsize=22, weight="bold", ha="center", va="top")
fig.text(0.25, 0.875, "Does the product address a need\nthat existing products don't?", fontsize=14, color=MUTED, ha="center", va="top", linespacing=1.4)
fig.text(0.25, 0.205, r"$\mathrm{isolation}_i \;=\; \frac{1}{5} \sum_{j \,\in\, N_5(i)} d\,(n_i,\, n_j)$", fontsize=20, ha="center", va="center")
fig.text(0.25, 0.085, "$n_i$: embedding of product $i$'s need statement      $d$: cosine distance\n"
	"$N_5(i)$: the 5 nearest products launched in earlier years by other firms", fontsize=12, color=MUTED, ha="center", va="center", linespacing=1.6)

# Differentiation: need peers within r, then the same launches in product space
r = 1.6
c = np.array([4.0, 4.0])
ang, rad = rng.uniform(0, 2 * np.pi, 7), r * np.sqrt(rng.uniform(0.15, 0.9, 7))
peers = c + np.c_[rad * np.cos(ang), rad * np.sin(ang)]
far = rng.uniform((0.3, 0.3), (7.7, 7.7), (60, 2))
far = far[np.linalg.norm(far - c, axis=1) > r + 0.3]
ax1 = fig.add_axes([0.525, 0.31, 0.2, 0.52])
ax1.add_patch(Circle(c, r, facecolor="#2a78d61a", edgecolor=PEER, linestyle="--", linewidth=1.2))
ax1.annotate("", c + (r, 0), c, arrowprops=dict(arrowstyle="<->", color=PEER, linewidth=1))
ax1.text(c[0] + r / 2, c[1] + 0.15, "r", color=PEER, fontsize=14, style="italic", ha="center", va="bottom")
ax1.scatter(*far.T, s=22, color=GREY)
ax1.scatter(*peers.T, s=55, color=PEER, edgecolor="white", zorder=3)
ax1.scatter(*c, s=280, marker="*", color=NEW, edgecolor="white", zorder=4)
ax1.set_xlabel("need space", color=MUTED)

ax2 = fig.add_axes([0.775, 0.31, 0.2, 0.52])
pp = rng.normal((5.2, 5.0), 0.75, (7, 2))
cp = np.array([2.0, 2.2])
for q in pp:
	ax2.plot(*np.c_[cp, q], color=NEW, linewidth=1.4, zorder=2)
ax2.scatter(*pp.T, s=55, color=PEER, edgecolor="white", zorder=3)
ax2.scatter(*cp, s=280, marker="*", color=NEW, edgecolor="white", zorder=4)
ax2.text(5.2, 7.0, "peers' products", color=PEER, fontsize=12, ha="center")
ax2.text(cp[0], cp[1] - 0.9, "a different product", color=INK, fontsize=12, ha="center", weight="bold")
ax2.set_xlabel("product space", color=MUTED)
for x in (ax1, ax2):
	x.set(xlim=(0, 8), ylim=(0, 8), xticks=[], yticks=[], aspect="equal")
	for sp in x.spines.values():
		sp.set_color("#bbbbbb")
fig.add_artist(FancyArrowPatch((0.729, 0.57), (0.771, 0.57), transform=fig.transFigure, arrowstyle="-|>", color=MUTED, linewidth=1.5, mutation_scale=18))
fig.text(0.75, 0.59, "same\nproducts", fontsize=10.5, color=MUTED, ha="center", va="bottom")

fig.text(0.75, 0.93, "Differentiation", fontsize=22, weight="bold", ha="center", va="top")
fig.text(0.75, 0.875, "Does it solve the need in a different way\nfrom products addressing the same need?", fontsize=14, color=MUTED, ha="center", va="top", linespacing=1.4)
fig.text(0.75, 0.205, r"$\mathrm{differentiation}_i \;=\; \frac{1}{|P_i|} \sum_{j \,\in\, P_i} \left[\, d\,(p_i,\, p_j) \;-\; \bar{d}\,\left(d\,(n_i,\, n_j)\right) \right]$",
	fontsize=17, ha="center", va="center")
fig.text(0.75, 0.075, "$p_i$: embedding of product $i$'s description\n"
	"$P_i$: existing products by other firms with $d\\,(n_i, n_j) \\leq r = 0.4$\n"
	"$\\bar{d}\\,(x)$: average description distance of products whose needs are $x$ apart",
	fontsize=12, color=MUTED, ha="center", va="center", linespacing=1.6)
fig.savefig(HERE / "explainer.png", dpi=200)
