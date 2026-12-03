"""Launch-day returns of a launch's own stock and of its rivals' stocks, with the launch's
isolation and differentiation -> rivals.parquet.

Launches are those of launches.parquet with a launch-day return R, not near earnings, and
measured in 09-need-expansion. Isolation is `isolation_other`; differentiation is
`differentiation_net_<RADIUS>`. z is R over the root mean square of the stock's R on its
days of the year that are not near earnings (days.parquet).

A launch's rivals are the stocks, other than its own, behind the launches of
09-need-expansion dated in the YEARS years before its day whose need lies within RADIUS of
its need: the cosine distance between the vectors of the first needs, as in 09. A launch
belongs to a stock through releases.parquet and the accepted rows of stocks.csv. A rival
counts on the launch day when it has a stock-day then that is not near its own earnings
and not one of its own launch days. The placebo columns take the trading day PLACEBO days
before the launch day.

rivals.parquet: id, stock, date, size, R, z, isolation, differentiation, rivals (count),
  rival_R, rival_z (means over the rivals), placebo_rivals, placebo_R, placebo_z

    python rivals.py
"""
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
EMB = "sentence-transformers__all-mpnet-base-v2"
RADIUS, YEARS, PLACEBO, CHUNK = 0.4, 3, 10, 1024

n9 = pd.read_parquet(HERE.parent / "09-need-expansion" / "launches.parquet", columns=["id", "date", "isolation_other", f"differentiation_net_{RADIUS}"])
n9 = n9.merge(pd.read_parquet(HERE.parent / "08-need-map" / "releases.parquet", columns=["id", "needs"]), on="id")
e = pd.read_parquet(HERE.parent / "07-need-space" / "emb" / f"{EMB}.parquet")
vec = dict(zip(e.text, e.vec))
X = np.stack([vec[n[0]] for n in n9.needs])
del e, vec
stocks = pd.read_csv(HERE / "stocks.csv", dtype=str, keep_default_na=False).query("status == 'ok'")
link = pd.read_parquet(HERE / "releases.parquet", columns=["id", "uploader_link"]).merge(stocks[["uploader_link", "stock"]], on="uploader_link")
n9["stock"] = n9.id.map(dict(zip(link.id, link.stock)))
n9["day"] = n9.date.dt.normalize()

days = pd.read_parquet(HERE / "days.parquet")
year = days.date.dt.year
days["z"] = days.R / np.sqrt((days.R ** 2).where(~days.near_earnings).groupby([days.stock, year]).transform("mean"))

L = pd.read_parquet(HERE / "launches.parquet", columns=["id", "stock", "date", "size", "R", "near_earnings"])
L = L[L.R.notna() & L.near_earnings.eq(False)].drop(columns="near_earnings").merge(days[["stock", "date", "t", "z"]], on=["stock", "date"])
L = L.merge(n9.reset_index()[["index", "id", "day", "isolation_other", f"differentiation_net_{RADIUS}"]], on="id")
L = L.rename(columns={"index": "row", "isolation_other": "isolation", f"differentiation_net_{RADIUS}": "differentiation"}).reset_index(drop=True)
print(len(L), "launches of", L.stock.nunique(), "stocks", flush=True)

listed = n9[n9.stock.notna()]
Xl, day_l, stock_l = X[listed.index], listed.day.to_numpy(), listed.stock.to_numpy()
since = (L.day - pd.DateOffset(years=YEARS)).to_numpy()
pairs = []
for c in range(0, len(L), CHUNK):
	k, j = np.nonzero(X[L.row[c:c + CHUNK]] @ Xl.T >= 1 - RADIUS)
	k += c
	d = L.day.to_numpy()[k]
	ok = (day_l[j] < d) & (day_l[j] >= since[k]) & (stock_l[j] != L.stock.to_numpy()[k])
	pairs.append(pd.DataFrame({"k": k[ok], "rival": stock_l[j[ok]]}))
P = pd.concat(pairs).drop_duplicates()
P["t"] = L.t.to_numpy()[P.k]
print(len(P), "launch-rival pairs;", P.k.nunique(), "launches with a rival", flush=True)

for name, lag in (("rival", 0), ("placebo", PLACEBO)):
	q = P.assign(t=P.t - lag).merge(days.rename(columns={"stock": "rival"}), on=["rival", "t"])
	q = q[~q.launch & ~q.near_earnings & np.isfinite(q.z)]
	L = L.join(q.groupby("k").agg(**{f"{name}_rivals": ("R", "size"), f"{name}_R": ("R", "mean"), f"{name}_z": ("z", "mean")}))
L = L.rename(columns={"rival_rivals": "rivals"}).fillna({"rivals": 0, "placebo_rivals": 0})
L[["id", "stock", "date", "size", "R", "z", "isolation", "differentiation", "rivals", "rival_R", "rival_z", "placebo_rivals", "placebo_R", "placebo_z"]].to_parquet(HERE / "rivals.parquet", index=False)

print(L[["R", "z", "isolation", "differentiation", "rivals", "rival_R", "rival_z", "placebo_R", "placebo_z"]].describe().round(4).to_string())
print("share with a rival:", round((L.rivals > 0).mean(), 3), "| rank correlation of rivals and isolation:", round(L.rivals.corr(L.isolation, method="spearman"), 3))
print("correlation of own z with rival z:", round(L.z.corr(L.rival_z), 3), "| with placebo z:", round(L.z.corr(L.placebo_z), 3))
