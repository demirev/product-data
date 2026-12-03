"""Animated map of launches in need space -> flare.html.

Each launch of launches.parquet (herding.py) sits at the t-SNE position of its first need
(08-need-map/needs.parquet). As the date advances a launch appears on its day and fades,
coloured and sized by its local excess: the close launches within the window around its
date, minus the number expected (`near` - `expected`). All launches stay in the background
in grey.

Labels name the need clusters (LEVEL clusters) that are overrepresented in the current
quarter: at least MIN launches and a share of the quarter's launches at least RATIO times
the cluster's baseline share (clusters.csv), where that share is above zero, the TOP of
them by launches above the baseline. A label sits on the densest part of its cluster on
the map. The strip above the time slider is the herding index at radius LOCAL (index.csv).

The page is flare_template.html with positions, days, local excess and release rows
inlined as base64 typed arrays. Hover text comes from ../08-need-map/hover/, so flare.html
must stay in this folder. It opens from disk with no server; deck.gl loads from a public
CDN. Clicking a point opens the release, and flare.html#2020-04 opens at that month.

    python flare.py
"""
import base64
import json
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
LEVEL, MIN, RATIO, TOP = 64, 10, 1.5, 6
# Must match herding.py, and the shard size of 08-need-map/build.py
LOCAL, WINDOW, SHARD = 0.4, 45, 5000

l = pd.read_parquet(HERE / "launches.parquet")
n = pd.read_parquet(HERE.parent / "08-need-map" / "needs.parquet")
xy = n[n.k == 0].set_index("row").loc[l.row, ["tsne_x", "tsne_y"]].to_numpy(np.float32)
first = l.date.dt.normalize().min()
b64 = lambda a: base64.b64encode(np.ascontiguousarray(a).tobytes()).decode()

k = pd.read_csv(HERE / "clusters.csv", parse_dates=["quarter"])
k = k[k.level == LEVEL]
k["above"] = k.n - k.baseline * k.groupby("quarter").n.transform("sum")
hot = k[(k.n >= MIN) & (k.baseline > 0) & (k.share >= RATIO * k.baseline)].sort_values("above", ascending=False).groupby("quarter").head(TOP)
cell = np.clip(((xy - xy.min(0)) / np.ptp(xy, 0) * 40).astype(int), 0, 39)
clusters = []
for c, name in k.drop_duplicates("cluster").set_index("cluster").name.items():
	m = (l[f"c{LEVEL}"] == c).to_numpy()
	best = np.unravel_index(np.bincount(cell[m, 0] * 40 + cell[m, 1], minlength=1600).argmax(), (40, 40))
	x, y = np.median(xy[m][(np.abs(cell[m] - best) <= 1).all(1)], axis=0)
	clusters.append([name, round(float(x), 2), round(float(y), 2)])

i = pd.read_csv(HERE / "index.csv", parse_dates=["quarter"])
i = i[np.isclose(i.radius, LOCAL)]
data = {
	"n": len(l), "first": first.strftime("%Y-%m-%d"), "radius": LOCAL, "window": WINDOW, "level": LEVEL, "shard": SHARD,
	"xy": b64(xy), "day": b64((l.date.dt.normalize() - first).dt.days.to_numpy(np.uint16)),
	"excess": b64((l.near - l.expected).to_numpy(np.float32)), "near": b64(l.near.to_numpy(np.uint16)), "row": b64(l.row.to_numpy(np.uint32)),
	"clusters": clusters,
	# Per quarter: its first day, the index, and the labelled clusters with their share over baseline
	"quarters": [[(q - first).days, round(v, 3), [[int(c), round(x, 1)] for c, x in zip(hot.cluster[hot.quarter == q], (hot.share / hot.baseline)[hot.quarter == q])]] for q, v in zip(i.quarter, i["index"])],
}
html = (HERE / "flare_template.html").read_text().replace("/*__DATA__*/null", json.dumps(data, separators=(",", ":")))
(HERE / "flare.html").write_text(html)
print(len(l), "launches,", hot.quarter.nunique(), "quarters with a labelled cluster ->", HERE / "flare.html")
