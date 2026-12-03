"""Idiosyncratic stock volatility by SIC industry and year -> volatility.csv.

Stocks are the SEC registrants listed on an exchange of EXCHANGES in SEC's ticker list
(`sec_tickers`, loaded by the enrich service), one symbol per filer: the one of
16-launch-value/stocks.csv where the filer is there, else the shortest, then the first in
alphabetical order. The list holds current listings, so these are stocks that still trade.
The SIC code is the filer's current one from data/sec/sic.csv; codes missing there are
fetched from SEC's submissions records and appended.

Prices are Yahoo's daily chart series from START on, as in 16-launch-value/prices.py. The
return is the change in the close adjusted for splits and dividends, the market return the
same for SPY, and the price the close with the later splits undone. A stock-day enters when
the previous row is the previous trading day of SPY with a price of at least PRICE_MIN. A
stock-year's idiosyncratic volatility is the standard deviation of the residuals of its
daily return on the market return, with its own intercept and slope, in percent;
stock-years with fewer than DAYS days are left out.

Per industry (two- and three-digit SIC) and year:
  stocks      stock-years
  vol         mean idiosyncratic volatility over the stocks
  vol_median  median over the stocks
  vol_fixed   mean over the stocks with a volatility in every year of FIXED;
              `fixed_stocks` counts them

Downloads are kept in data/prices/yahoo/ and data/sec/sic.csv and not repeated; a symbol
Yahoo does not serve is asked again on the next run. SEC requests carry ENRICH_CONTACT
(environment or .env) in the User-Agent.

volatility.csv: digits, sic, year, stocks, vol, vol_median, vol_fixed, fixed_stocks

    python volatility.py
"""
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import requests
from pymongo import MongoClient

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CACHE = ROOT / "data" / "prices" / "yahoo"
START, EXCHANGES = "2009-01-01", ["NYSE", "Nasdaq"]
PRICE_MIN, DAYS, FIXED = 1.0, 120, range(2011, 2026)

t = pd.DataFrame(list(MongoClient("mongodb://localhost:27017")["prn"]["sec_tickers"].find({"exchange": {"$in": EXCHANGES}, "ticker": {"$ne": None}}, {"_id": 0, "cik": 1, "ticker": 1})))
t = t.assign(n=t.ticker.str.len()).sort_values(["cik", "n", "ticker"]).drop_duplicates("cik").set_index("cik").ticker
s16 = pd.read_csv(HERE.parent / "16-launch-value" / "stocks.csv", dtype={"stock": str}).drop_duplicates("stock").set_index("stock").ticker
ticker = s16.reindex(t.index).fillna(t)
print(len(ticker), "listed filers", flush=True)

contact = os.environ.get("ENRICH_CONTACT") or next(l.split("=", 1)[1].strip() for l in open(ROOT / ".env") if l.startswith("ENRICH_CONTACT="))
sic_file = ROOT / "data" / "sec" / "sic.csv"
todo = sorted(set(ticker.index.astype(int)) - set(pd.read_csv(sic_file).cik))
print(len(todo), "SIC codes to fetch", flush=True)
with open(sic_file, "a") as out:
	for i, cik in enumerate(todo):
		# SEC blocks an address for ten minutes above 10 requests a second, counted over every client on it
		time.sleep(0.25)
		r = requests.get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", headers={"User-Agent": f"research-script {contact}", "Accept-Encoding": "gzip, deflate"}, timeout=60)
		while r.status_code == 429:
			print("SEC 429, waiting 11 minutes", flush=True)
			time.sleep(660)
			r = requests.get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", headers={"User-Agent": f"research-script {contact}", "Accept-Encoding": "gzip, deflate"}, timeout=60)
		if r.status_code != 404:
			r.raise_for_status()
		out.write(f"{cik},{r.json().get('sic') or '' if r.status_code == 200 else ''}\n")
		if i % 500 == 0:
			out.flush()
			print("SIC", i, flush=True)
sic = pd.read_csv(sic_file).dropna().drop_duplicates("cik")
sic = pd.Series(sic.sic.astype(int).astype(str).str.zfill(4).values, index=sic.cik.astype(int).map("{:010d}".format))


def yahoo(symbol):
	out = CACHE / f"{symbol}.parquet"
	if out.exists():
		return
	for attempt in range(3):
		try:
			resp = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol.replace('.', '-')}",
				params={"period1": int(pd.Timestamp(START).timestamp()), "period2": int(time.time()), "interval": "1d", "events": "split"},
				headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
			if resp.status_code != 429:
				break
		except requests.RequestException:
			pass
		time.sleep(20)
	else:
		return
	try:
		j = resp.json()["chart"]["result"][0]
		q = j["indicators"]["quote"][0]
		d = pd.DataFrame({"date": pd.to_datetime(j["timestamp"], unit="s", utc=True).tz_convert("America/New_York").tz_localize(None).normalize(),
			"close": q["close"], "adj": j["indicators"]["adjclose"][0]["adjclose"], "volume": q["volume"]}).astype({"close": float, "adj": float, "volume": float})
	except (KeyError, TypeError, IndexError, ValueError):
		return
	splits = {pd.Timestamp(s["date"], unit="s", tz="UTC").tz_convert("America/New_York").tz_localize(None).normalize(): s["numerator"] / s["denominator"]
		for s in j.get("events", {}).get("splits", {}).values()}
	d["split"] = d.date.map(splits).fillna(1.0)
	d.to_parquet(out, index=False)


CACHE.mkdir(parents=True, exist_ok=True)
missing = [x for x in ticker if not (CACHE / f"{x}.parquet").exists()]
print(len(missing), "Yahoo series to fetch", flush=True)
with ThreadPoolExecutor(4) as pool:
	for i, _ in enumerate(pool.map(yahoo, missing)):
		if i % 500 == 0:
			print("Yahoo", i, flush=True)

spy = pd.read_parquet(CACHE / "SPY.parquet").dropna(subset=["adj"]).drop_duplicates("date").astype({"date": "datetime64[ns]"}).set_index("date").adj
cal = spy.index
mkt = spy.pct_change()
rows = []
for cik, symbol in ticker.items():
	if not (CACHE / f"{symbol}.parquet").exists():
		continue
	p = pd.read_parquet(CACHE / f"{symbol}.parquet").dropna(subset=["close", "adj"]).drop_duplicates("date").sort_values("date").reset_index(drop=True).astype({"date": "datetime64[ns]"})
	factor = np.concatenate([[1.0], p.split.cumprod()])
	p["price"] = p.close * factor[-1] / factor[1:]
	p["ret"] = p.adj.pct_change()
	p["t"] = cal.get_indexer(p.date)
	p = p[(p.price.shift() >= PRICE_MIN) & (p.t - p.t.shift() == 1) & (p.t > 0)]
	p = p.assign(mkt=p.date.map(mkt), year=p.date.dt.year).dropna(subset=["ret", "mkt"])
	if p.empty:
		continue
	p["rm"] = p.ret * p.mkt
	g = p.groupby("year")
	n = g.size()
	cov = (g.rm.mean() - g.ret.mean() * g.mkt.mean()) * n / (n - 1)
	ss = ((g.ret.var() - cov ** 2 / g.mkt.var()) * (n - 1))[n >= DAYS]
	n = n[n >= DAYS]
	rows.append(pd.DataFrame({"stock": cik, "year": n.index, "vol": 100 * np.sqrt(ss / (n - 2)).values}))
sy = pd.concat(rows)
print(sy.stock.nunique(), "stocks with a stock-year", flush=True)

sy = sy.assign(sic=sy.stock.map(sic))
sy = sy[sy.sic.notna() & (sy.sic != "0000")]
n = sy[sy.year.isin(FIXED)].stock.value_counts()
sy["vol_fixed"] = sy.vol.where(sy.stock.isin(n.index[n == len(FIXED)]))
print(len(sy), "stock-years of", sy.stock.nunique(), "stocks;", sy.vol_fixed.notna().sum(), "in the fixed set", flush=True)

out = []
for digits in (2, 3):
	g = sy.groupby([sy.sic.str[:digits].rename("sic"), "year"])
	out.append(pd.DataFrame({"digits": digits, "stocks": g.size(), "vol": g.vol.mean(), "vol_median": g.vol.median(),
		"vol_fixed": g.vol_fixed.mean(), "fixed_stocks": g.vol_fixed.count()}).reset_index())
out = pd.concat(out)[["digits", "sic", "year", "stocks", "vol", "vol_median", "vol_fixed", "fixed_stocks"]]
out.to_csv(HERE / "volatility.csv", index=False)
print(out[out.stocks >= 5].groupby("digits").agg(industry_years=("sic", "size"), industries=("sic", "nunique"), median_stocks=("stocks", "median"), median_vol=("vol", "median")))
