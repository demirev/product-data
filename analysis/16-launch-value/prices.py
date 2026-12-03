"""Daily return, market return and market capitalisation of the launching senders' stocks
-> panel.parquet, stocks.csv.

Stocks: the SEC filers behind the `sec` and `parent` links of releases.parquet that have at
least one launch, one symbol per filer (the one on most releases). SEC's ticker list holds
current listings, so these are stocks that still trade.

Prices are Yahoo's daily chart series from START on: `close` is adjusted for splits,
`adjclose` for splits and dividends. `ret` is the change in `adjclose`, `mkt` the same for
SPY, and `price` the close with the later splits undone.

Shares outstanding come from the filer's XBRL facts at SEC, from one of three concepts:
the cover-page count (dei:EntityCommonStockSharesOutstanding), the balance-sheet count
(us-gaap:CommonStockSharesOutstanding) or the basic weighted average
(us-gaap:WeightedAverageNumberOfSharesOutstandingBasic). A filer uses the first of them
that covers at least COVER of the calendar years of the one with most. Each period takes
the value of the filing that reported it first, expressed in today's shares with the
splits dated after that filing. A period is dropped when its count is more than OUTLIER
times, or less than 1/OUTLIER of, the median of the five periods centred on it. A day's
count is the latest period ended on or before it, at most STALE days back, and `mktcap` is
that count times `close`.

A filer is kept when the median ratio of its reported public float
(dei:EntityPublicFloat, a dollar figure on the annual report's cover) to `mktcap` on the
float's date lies in FLOAT. Filers of 20-F and 40-F reports state no float and drop out,
as do filers whose count covers one share class of several.

Downloads are cached under data/prices/ and fetched once. SEC requests carry
ENRICH_CONTACT (environment or .env) in the User-Agent.

panel.parquet: stock (the filer's CIK), date, ret, mkt, mktcap, price, volume
stocks.csv: uploader_link, stock, ticker, status (ok, no_prices, no_shares, no_float,
  float_mismatch), concept, float_ratio

    python prices.py
"""
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import requests

HERE = Path(__file__).resolve().parent
CACHE = HERE.parents[1] / "data" / "prices"
START = "2009-01-01"
SHARES = ["dei/EntityCommonStockSharesOutstanding", "us-gaap/CommonStockSharesOutstanding", "us-gaap/WeightedAverageNumberOfSharesOutstandingBasic"]
FLOAT_CONCEPT = "dei/EntityPublicFloat"
COVER, STALE, OUTLIER, FLOAT = 0.8, 550, 3, (0.1, 1.2)

r = pd.read_parquet(HERE / "releases.parquet", columns=["uploader_link", "link", "cik", "ticker", "launch"])
r = r[r.link.isin(["sec", "parent"])]
r = r[r.cik.isin(r[r.launch].cik)]
senders = r.groupby(["uploader_link", "cik"]).size().reset_index(name="n")
ticker = r.groupby(["cik", "ticker"]).size().reset_index(name="n").sort_values("n").drop_duplicates("cik", keep="last").set_index("cik").ticker
print(len(ticker), "stocks of", len(senders), "senders", flush=True)

contact = os.environ.get("ENRICH_CONTACT") or next(l.split("=", 1)[1].strip() for l in open(HERE.parents[1] / ".env") if l.startswith("ENRICH_CONTACT="))
(CACHE / "yahoo").mkdir(parents=True, exist_ok=True)
(CACHE / "sec").mkdir(parents=True, exist_ok=True)


def yahoo(symbol):
	out = CACHE / "yahoo" / f"{symbol}.parquet"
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


def sec(cik):
	out = CACHE / "sec" / f"{cik}.json"
	if out.exists():
		return
	facts = {}
	for concept in SHARES + [FLOAT_CONCEPT]:
		resp = None
		for attempt in range(6):
			try:
				resp = requests.get(f"https://data.sec.gov/api/xbrl/companyconcept/CIK{cik}/{concept}.json",
					headers={"User-Agent": f"research-script {contact}", "Accept-Encoding": "gzip, deflate"}, timeout=30)
			except requests.RequestException:
				time.sleep(30)
				continue
			time.sleep(0.25)
			if resp.status_code != 429:
				break
			# SEC blocks an address for ten minutes once it passes ten requests a second
			print("SEC 429, waiting 11 minutes", flush=True)
			time.sleep(660)
		if resp is None:
			raise SystemExit(f"no connection to SEC for {cik} {concept}; run again later")
		if resp.status_code == 404:
			facts[concept] = []
		elif resp.status_code == 200:
			facts[concept] = [{k: f.get(k) for k in ("start", "end", "val", "filed", "form")} for u in resp.json()["units"].values() for f in u]
		else:
			raise SystemExit(f"SEC answered {resp.status_code} for {cik} {concept}; run again later")
	out.write_text(json.dumps(facts))


with ThreadPoolExecutor(4) as pool:
	list(pool.map(yahoo, ["SPY", *ticker]))
for cik in ticker.index:
	sec(cik)

spy = pd.read_parquet(CACHE / "yahoo" / "SPY.parquet").dropna().astype({"date": "datetime64[ns]"}).set_index("date")
mkt = spy.adj.pct_change()
panel, stocks = [], []
for cik, symbol in ticker.items():
	row = {"stock": cik, "ticker": symbol, "status": "ok", "concept": None, "float_ratio": None}
	stocks.append(row)
	if not (CACHE / "yahoo" / f"{symbol}.parquet").exists() or not (CACHE / "sec" / f"{cik}.json").exists():
		row["status"] = "no_prices" if (CACHE / "sec" / f"{cik}.json").exists() else "no_shares"
		continue
	p = pd.read_parquet(CACHE / "yahoo" / f"{symbol}.parquet").dropna(subset=["close", "adj"]).drop_duplicates("date").sort_values("date").reset_index(drop=True).astype({"date": "datetime64[ns]"})
	facts = json.loads((CACHE / "sec" / f"{cik}.json").read_text())
	# One row per period, from the filing that reported it first; the shortest duration for an average
	series = {}
	for concept in SHARES + [FLOAT_CONCEPT]:
		f = pd.DataFrame(facts[concept], columns=["start", "end", "val", "filed", "form"])
		f = f[(f.val > 0) & (f.end >= START)].sort_values(["end", "filed", "start"], ascending=[True, True, False]).drop_duplicates("end")
		series[concept] = f.assign(end=pd.to_datetime(f.end).astype("datetime64[ns]"), filed=pd.to_datetime(f.filed).astype("datetime64[ns]"))
	years = {c: series[c].end.dt.year.nunique() for c in SHARES}
	if len(p) < 2 or max(years.values()) == 0:
		row["status"] = "no_prices" if len(p) < 2 else "no_shares"
		continue
	row["concept"] = next(c for c in SHARES if years[c] >= COVER * max(years.values()))
	f = series[row["concept"]]
	factor = np.concatenate([[1.0], p.split.cumprod()])
	f = f.assign(shares=f.val * factor[-1] / factor[np.searchsorted(p.date, f.filed, "right")])
	f = f[(f.shares / f.shares.rolling(5, center=True, min_periods=1).median()).between(1 / OUTLIER, OUTLIER)]
	p = pd.merge_asof(p, f[["end", "shares"]], left_on="date", right_on="end", tolerance=pd.Timedelta(days=STALE))
	p["mktcap"] = p.close * p.shares
	p["price"] = p.close * factor[-1] / factor[1:]
	fl = pd.merge_asof(series[FLOAT_CONCEPT][["end", "val"]], p[["date", "mktcap"]], left_on="end", right_on="date", tolerance=pd.Timedelta(days=7)).dropna()
	if fl.empty:
		row["status"] = "no_float"
		continue
	row["float_ratio"] = round((fl.val / fl.mktcap).median(), 3)
	if not FLOAT[0] <= row["float_ratio"] <= FLOAT[1]:
		row["status"] = "float_mismatch"
		continue
	p["ret"] = p.adj.pct_change()
	p["mkt"] = p.date.map(mkt)
	panel.append(p.assign(stock=cik)[["stock", "date", "ret", "mkt", "mktcap", "price", "volume"]].dropna(subset=["ret", "mkt"]))

panel = pd.concat(panel)
panel.to_parquet(HERE / "panel.parquet", index=False)
stocks = senders[["uploader_link", "cik"]].rename(columns={"cik": "stock"}).merge(pd.DataFrame(stocks), on="stock")
stocks.to_csv(HERE / "stocks.csv", index=False)
s = stocks.drop_duplicates("stock")
print(s.status.value_counts().to_dict())
print(s[s.status.eq("ok")].concept.value_counts().to_dict())
print(len(panel), "stock-days,", panel.stock.nunique(), "stocks,", panel.date.min().date(), "to", panel.date.max().date(), "; with mktcap:", round(panel.mktcap.notna().mean(), 3))
