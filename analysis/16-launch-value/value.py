"""Stock-market value of each product launch, after Kogan, Papanikolaou, Seru and Stoffman
(2017) -> gamma.csv, car.csv, profile.csv, launches.parquet, firm_years.csv, yearly.csv,
summary.csv, top.csv, days.parquet.

A stock-day is a row of panel.parquet whose previous row is the previous trading day with
a price of at least PRICE_MIN. R is the stock's return minus the market's. A release
belongs to the first trading day on or after its date in New York, and to the next one
when it is stamped 16:00 or later in a month with a 24-hour clock. A month has a 24-hour
clock when at least CLOCK_MIN of its releases are stamped 13:00 or later; in the other
months the stamps carry no AM/PM and every release stays on its own date. A launch day is
a stock-day with at least one launch. An earnings day has a release that is not a launch
and whose headline matches EARNINGS; stock-days within EARN_WINDOW trading days of one are
"near earnings". Size is the tercile, within the year, of the stock's median market
capitalisation of the year.

gamma.csv. The return on a launch day is R = v + e, with v the value of the launch as a
share of market capitalisation, drawn from a normal with variance s_v^2 truncated at zero,
and e normal noise with variance s_e^2. gamma is the coefficient of log(R^2) on the
launch-day dummy, with stock-year and weekday effects, on the stock-days not near
earnings; standard errors are clustered by stock. It estimates log(1 + s_v^2 / s_e^2), so
the share of launch-day variance due to the launch is delta = 1 - exp(-gamma). Rows:
windows of 1, 2 and 3 days starting on the launch day; the 1-day window by size, by clock,
for launch days whose only release is the launch, with the dummy moved PLACEBO trading
days earlier, and on all stock-days with an earnings-day dummy beside it.

launches.parquet. With s^2 the mean of R^2 over the stock-year's days not near earnings
and d the share of them that are launch days, s_e^2 = s^2 / (1 + d delta / (1 - delta)).
The expected value of the launches of a day is

    E[v | R] = delta R + sqrt(delta) s_e pdf(x) / cdf(x),   x = sqrt(delta) R / s_e

times the market capitalisation of the previous day, split equally among the day's
launches and stated in millions of dollars of BASE (CPIAUCSL from 02-macro-correlates).
`value` uses the delta of the 1-day window and `value_size` the delta of the stock's size
tercile, with a negative delta set to zero. Launches near earnings, or without a stock-day or market capitalisation, have no
value.

launches.parquet: id, uploader_link, stock, published_at, date (the launch day),
  clock24, n_launch (launches of the stock that day), near_earnings, R, s_e, mktcap
  (previous day, $m of BASE), size, value, value_size, header
gamma.csv: spec, term, gamma, se, delta, events, days
car.csv: mean R in basis points over windows around launch days not near earnings, with
  standard errors clustered by date: sample, window, n, mean, se
profile.csv: by day relative to launch days not near earnings and to earnings days:
  event, lag, n, variance and volume (ratios to the stock-year mean), mean R (bp)
firm_years.csv: stock, ticker, year, size, launches, valued, value, value_size, mktcap
yearly.csv: year, stocks, launches, valued, value, value_size (sums), median
summary.csv: distribution over valued launches of R and E[v | R] (percent) and of the
  two values: measure, n, mean, sd, percentiles
top.csv: six lists of TOP valued launches, at most PER_STOCK per stock, a release issued
  twice on a day counted once. `value_high` and `value_low` order by `value`. The
  `reaction` lists order by z = R / s_e, the launch-day return in units of the stock's
  usual daily move, of which E[v | R] / s_e is an increasing function; the `_large` pair
  is restricted to the large tercile. Columns: list, rank, date, ticker, sender, header,
  R (percent), z, mktcap, value
days.parquet: stock, date, t (trading day number), R, launch, near_earnings, one row per
  stock-day

    python value.py
"""
from pathlib import Path
from urllib.parse import unquote

import numpy as np
import pandas as pd
from scipy.stats import norm

HERE = Path(__file__).resolve().parent
EARNINGS = r"quarter|fiscal|results|earnings|guidance"
EARN_WINDOW, PRICE_MIN, CLOCK_MIN, PLACEBO, LAGS, BASE = 3, 1.0, 0.1, 10, 5, 2025
SIZES = ["small", "mid", "large"]
TOP, PER_STOCK = 25, 3

px = pd.read_parquet(HERE / "panel.parquet").sort_values(["stock", "date"])
cal = pd.DatetimeIndex(np.sort(px.date.unique()))
px["t"] = cal.searchsorted(px.date)
px["R"] = px.ret - px.mkt
g = px.groupby("stock")
px["mktcap"] = g.mktcap.shift()
px = px[(g.price.shift() >= PRICE_MIN) & (px.t - g.t.shift() == 1)].copy()
g = px.groupby("stock")
px["R2"] = (px.R + g.R.shift(-1)).where(g.t.shift(-1) - px.t == 1)
px["R3"] = (px.R2 + g.R.shift(-2)).where(g.t.shift(-2) - px.t == 2)
px["year"] = px.date.dt.year
cpi = pd.read_csv(HERE.parent / "02-macro-correlates" / "fred.csv").query("id == 'CPIAUCSL'")
cpi = cpi.groupby(cpi.date.str[:4].astype(int)).value.mean()
px["mktcap"] *= px.year.map(cpi[BASE] / cpi.reindex(range(px.year.min(), px.year.max() + 1)).ffill()) / 1e6
size = px.groupby(["stock", "year"]).mktcap.median().dropna().reset_index(name="median")
size["size"] = size.groupby("year")["median"].transform(lambda m: pd.qcut(m, 3, labels=SIZES).astype(str))
px = px.merge(size[["stock", "year", "size"]], on=["stock", "year"], how="left")

rel = pd.read_parquet(HERE / "releases.parquet")
et = rel.published_at.dt.tz_localize("UTC").dt.tz_convert("America/New_York")
month = et.dt.strftime("%Y-%m")
clock24 = (et.dt.hour >= 13).groupby(month).mean() >= CLOCK_MIN
rel["clock24"] = month.map(clock24)
day = et.dt.tz_localize(None).dt.normalize()
rel["t"] = cal.searchsorted(day) + (rel.clock24 & (et.dt.hour >= 16) & day.isin(cal))
rel["earnings"] = rel.header.str.contains(EARNINGS, case=False) & ~rel.launch
stocks = pd.read_csv(HERE / "stocks.csv", dtype=str, keep_default_na=False)
rel = rel.merge(stocks[stocks.status.eq("ok")][["uploader_link", "stock"]], on="uploader_link")
ev = rel.groupby(["stock", "t"]).agg(n_launch=("launch", "sum"), earnings=("earnings", "max"), releases=("id", "size")).reset_index()
px = px.merge(ev, on=["stock", "t"], how="left").fillna({"n_launch": 0, "earnings": False, "releases": 0})
px["launch"] = px.n_launch > 0
px["earnings"] = px.earnings.astype(bool)
px["clock24"] = px.date.dt.strftime("%Y-%m").map(clock24).eq(True)
at = pd.MultiIndex.from_frame(px[["stock", "t"]])
launch_days = pd.MultiIndex.from_frame(ev[ev.n_launch > 0][["stock", "t"]])
earnings_days = pd.MultiIndex.from_frame(ev[ev.earnings][["stock", "t"]])
px["near_earnings"] = False
for lag in range(-EARN_WINDOW, EARN_WINDOW + 1):
	px["near_earnings"] |= pd.MultiIndex.from_arrays([px.stock, px.t + lag]).isin(earnings_days)
px["placebo"] = pd.MultiIndex.from_arrays([px.stock, px.t + PLACEBO]).isin(launch_days)
px[["stock", "date", "t", "R", "launch", "near_earnings"]].to_parquet(HERE / "days.parquet", index=False)
D = px[~px.near_earnings]
print(len(px), "stock-days of", px.stock.nunique(), "stocks;", int(px.launch.sum()), "launch days,", int(D.launch.sum()), "not near earnings;", int(px.earnings.sum()), "earnings days", flush=True)


def gamma(spec, d, y, terms):
	d = d[d[y].notna() & (d[y] != 0)]
	M = d[terms].astype(float).assign(y=np.log(d[y] ** 2))
	for _ in range(6):
		M -= M.groupby([d.stock, d.year]).transform("mean")
		M -= M.groupby(d.date.dt.dayofweek).transform("mean")
	X, y = M[terms].to_numpy(), M.y.to_numpy()
	inv = np.linalg.inv(X.T @ X)
	b = inv @ X.T @ y
	scores = pd.DataFrame(X * (y - X @ b)[:, None]).groupby(d.stock.to_numpy()).sum().to_numpy()
	se = np.sqrt(np.diag(inv @ scores.T @ scores @ inv))
	return [{"spec": spec, "term": t, "gamma": b[i], "se": se[i], "delta": 1 - np.exp(-b[i]), "events": int(d[t].sum()), "days": len(d)} for i, t in enumerate(terms)]


G = pd.DataFrame(
	gamma("1 day", D, "R", ["launch"]) + gamma("2 days", D, "R2", ["launch"]) + gamma("3 days", D, "R3", ["launch"])
	+ [row for s in SIZES for row in gamma(f"1 day, {s}", D[D["size"].eq(s)], "R", ["launch"])]
	+ gamma("1 day, 24-hour clock", D[D.clock24], "R", ["launch"]) + gamma("1 day, 12-hour clock", D[~D.clock24], "R", ["launch"])
	+ gamma("1 day, only release", D[~D.launch | D.releases.eq(1)], "R", ["launch"])
	+ gamma("1 day, placebo", D, "R", ["placebo"])
	+ gamma("1 day, earnings days kept", px, "R", ["launch", "earnings"]))
G.round(5).to_csv(HERE / "gamma.csv", index=False)
print(G.round(4).to_string(index=False), flush=True)

cars = []
for sample, d in [("all", D[D.launch]), *((s, D[D.launch & D["size"].eq(s)]) for s in SIZES), ("24-hour clock", D[D.launch & D.clock24]), ("12-hour clock", D[D.launch & ~D.clock24]), ("placebo", D[D.placebo])]:
	i = at.get_indexer(pd.MultiIndex.from_arrays([d.stock, d.t - 1]))
	before = np.where(i >= 0, px.R.to_numpy()[i], np.nan)
	for window, x in [("0", d.R), ("0 to 1", d.R2), ("-1 to 1", d.R2 + before)]:
		x = x.dropna()
		by_date = (x - x.mean()).groupby(d.date[x.index]).sum()
		cars.append({"sample": sample, "window": window, "n": len(x), "mean": x.mean() * 1e4, "se": np.sqrt((by_date ** 2).sum()) / len(x) * 1e4})
pd.DataFrame(cars).round(2).to_csv(HERE / "car.csv", index=False)

year_mean = px.groupby(["stock", "year"])
rel_var = (px.R ** 2 / year_mean.R.transform(lambda r: (r ** 2).mean())).to_numpy()
rel_vol = (px.volume / year_mean.volume.transform("mean")).to_numpy()
profile = []
for event, d in [("launch", D[D.launch]), ("earnings", px[px.earnings])]:
	for lag in range(-LAGS, LAGS + 1):
		i = at.get_indexer(pd.MultiIndex.from_arrays([d.stock, d.t + lag]))
		i = i[i >= 0]
		profile.append({"event": event, "lag": lag, "n": len(i), "variance": rel_var[i].mean(), "volume": np.nanmean(rel_vol[i]), "mean": px.R.to_numpy()[i].mean() * 1e4})
pd.DataFrame(profile).round(4).to_csv(HERE / "profile.csv", index=False)

delta = G.set_index("spec").delta
noise = D.groupby(["stock", "year"]).agg(s2=("R", lambda r: (r ** 2).mean()), d=("launch", "mean")).reset_index()
L = D[D.launch & D.mktcap.notna()].merge(noise, on=["stock", "year"])
for column, dl in [("value", delta["1 day"]), ("value_size", L["size"].map(lambda s: delta[f"1 day, {s}"]).clip(lower=0))]:
	s_e = np.sqrt(L.s2 / (1 + L.d * dl / (1 - dl)))
	x = np.sqrt(dl) * L.R / s_e
	L[column] = (dl * L.R + np.sqrt(dl) * s_e * np.exp(norm.logpdf(x) - norm.logcdf(x))) * L.mktcap / L.n_launch
	if column == "value":
		L["s_e"] = s_e

launches = rel[rel.launch].merge(ev[["stock", "t", "n_launch"]], on=["stock", "t"]).merge(px[["stock", "t", "date", "near_earnings", "R", "mktcap", "size"]], on=["stock", "t"], how="left")
launches = launches.merge(L[["stock", "t", "s_e", "value", "value_size"]], on=["stock", "t"], how="left").sort_values(["published_at", "id"])
launches[["id", "uploader_link", "stock", "published_at", "date", "clock24", "n_launch", "near_earnings", "R", "s_e", "mktcap", "size", "value", "value_size", "header"]].to_parquet(HERE / "launches.parquet", index=False)

V = launches[launches.value.notna()].assign(year=lambda v: v.date.dt.year, R_pct=lambda v: v.R * 100, Ev_pct=lambda v: v.value * v.n_launch / v.mktcap * 100)
summary = V[["R_pct", "Ev_pct", "value", "value_size"]].describe(percentiles=[.01, .05, .1, .25, .5, .75, .9, .95, .99]).T.rename(columns={"count": "n", "std": "sd"})
summary.rename_axis("measure").round(4).to_csv(HERE / "summary.csv")

launches["year"] = launches.date.dt.year.fillna(launches.published_at.dt.year).astype(int)
ticker = stocks.drop_duplicates("stock").set_index("stock").ticker
fy = launches.groupby(["stock", "year"]).agg(launches=("id", "size"), valued=("value", "count"), value=("value", "sum"), value_size=("value_size", "sum")).reset_index()
fy = fy.merge(size.rename(columns={"median": "mktcap"}), on=["stock", "year"], how="left").assign(ticker=lambda f: f.stock.map(ticker))
fy[["stock", "ticker", "year", "size", "launches", "valued", "value", "value_size", "mktcap"]].round(3).to_csv(HERE / "firm_years.csv", index=False)
yearly = launches.groupby("year").agg(stocks=("stock", "nunique"), launches=("id", "size"), valued=("value", "count"), value=("value", "sum"), value_size=("value_size", "sum"), median=("value", "median"))
yearly.round(3).to_csv(HERE / "yearly.csv")

print(pd.DataFrame(cars).round(1).to_string(index=False))
print(summary.round(3).to_string())
print(yearly.round(1).to_string())
print("valued:", len(V), "of", len(launches), "launches;", V.stock.nunique(), "stocks")

T = V.drop_duplicates(["stock", "date", "header"]).assign(z=lambda v: v.R / v.s_e, R=lambda v: v.R_pct, ticker=lambda v: v.stock.map(ticker),
	sender=lambda v: v.uploader_link.map(unquote).str.replace(r"^/news/|/$", "", regex=True))
top = []
for name, d, by, ascending in [("value_high", T, "value", False), ("value_low", T, "value", True), ("reaction_high", T, "z", False), ("reaction_low", T, "z", True),
		("reaction_high_large", T[T["size"].eq("large")], "z", False), ("reaction_low_large", T[T["size"].eq("large")], "z", True)]:
	d = d.sort_values(by, ascending=ascending).groupby("stock", sort=False).head(PER_STOCK).head(TOP)
	top.append(d.assign(list=name, rank=range(1, len(d) + 1)))
top = pd.concat(top)[["list", "rank", "date", "ticker", "sender", "header", "R", "z", "mktcap", "value"]]
top.round({"R": 2, "z": 2, "mktcap": 1, "value": 3}).to_csv(HERE / "top.csv", index=False)
