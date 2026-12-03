"""Releases of senders listed on a US exchange, with the launch flag and the identifiers
that link a sender to its stock -> releases.parquet.

A sender is kept when one of three links ties it to a stock on NYSE, Nasdaq or NYSE
American:

    sec      the SEC filer it was matched to has a symbol in SEC's ticker list
             (`is_public_method: sec_ticker_exchange`), and either the sender's name
             shares a word with one of the filer's current or former names or at least
             PRINT_MIN of its releases print that symbol
    parent   the symbol it prints, on one of the three exchanges, belongs to a
             differently named SEC filer (`ticker_filer`), and the sender's name or its
             Wikidata parent's name shares a word with the filer's name; `cik` and
             `ticker` are that filer's
    printed  `is_public` with a modal printed symbol on one of the three exchanges and no
             match in SEC's list, which holds current listings only

Words have three or more characters and are not in GENERIC; two names share a word when
a word of one equals a word of the other or begins it with five or more characters.
Blacklisted senders are left out, and so are law firms, research publishers and stock
commentators (`org_type`), except under the `sec` link. Releases counted: scraped,
dated, English (the rule in 03-tech-waves/keywords.py). A launch is a positive of the
newest `launch` run.

Columns: id, uploader_link, link, cik, ticker, exchange, published_at (UTC), header,
  launch, p_launch (the run's probability, for every release it scored)

    python events.py
"""
import re
from pathlib import Path

import pandas as pd
from pymongo import MongoClient

EXCHANGES = {"NYSE": "NYSE", "NASDAQ": "NASDAQ", "CBOE": "CBOE", "AMEX": "AMEX", "NYSEMKT": "AMEX", "NYSEAMERICAN": "AMEX", "NYSE AMERICAN": "AMEX"}
NO_PRODUCTS = ["law_firm", "research_publisher", "stock_commentary"]
PRINT_MIN = 0.3
GENERIC = set("""inc incorporated corp corporation company companies ltd limited llc plc group holdings holding the and
	international global technologies technology systems brands foods industries usa america north american services
	solutions financial bank health new first united national""".split())

db = MongoClient("mongodb://localhost:27017")["prn"]
version = db["model_runs"].find_one({"task": "launch"}, sort=[("trained_at", -1)])["_id"]
sec_tickers = list(db["sec_tickers"].find())
sec_exchange = {(t["cik"], t["ticker"]): t.get("exchange") for t in sec_tickers}
filer_names = {e["_id"]: " ".join([e["sec"]["submissions"].get("name") or "", *(n.get("name") or "" for n in e["sec"]["submissions"].get("formerNames") or [])])
	for e in db["company_enrichment"].find({"sec.submissions": {"$exists": True}}, {"sec.submissions.name": 1, "sec.submissions.formerNames.name": 1})}

senders = []
for c in db["companies"].find(
		{"_id": {"$nin": db["sender_blacklist"].distinct("_id")}, "$or": [{"is_public": True}, {"ticker_filer": {"$exists": True}}]},
		{"is_public_method": 1, "org_type": 1, "cik": 1, "ticker": 1, "ticker_filer": 1, "name": 1, "parent_name": 1}):
	t, f = c.get("ticker") or {}, c.get("ticker_filer")
	own, filer = (set(re.findall(r"[a-z0-9]{3,}", n.lower())) - GENERIC for n in (
		f"{c.get('name')} {c.get('parent_name') if f else ''}", f["filer_name"] if f else filer_names.get(c["_id"], "")))
	named = any(a == b or (min(len(a), len(b)) >= 5 and (a.startswith(b) or b.startswith(a))) for a in own for b in filer)
	if c.get("is_public_method") == "sec_ticker_exchange":
		link, cik, ticker, exchange = "sec", c["cik"], t["symbol"], t["exchange"]
	elif c.get("org_type") in NO_PRODUCTS or not t:
		continue
	elif f:
		if not named or str(t["exchange"]).upper() not in EXCHANGES:
			continue
		link, cik, ticker, exchange = "parent", f["cik"], f["ticker"], sec_exchange.get((f["cik"], f["ticker"]))
	else:
		link, cik, ticker, exchange = "printed", c.get("cik"), t["symbol"], t["exchange"]
	exchange = EXCHANGES.get(str(exchange).upper())
	if exchange:
		senders.append((c["_id"], link, cik, ticker, exchange, named))
senders = pd.DataFrame(senders, columns=["uploader_link", "link", "cik", "ticker", "exchange", "named"])
symbol = dict(zip(senders.uploader_link, senders.ticker))

rows = []
cursor = db["articles"].find(
	{"status": "scraped", "published_at": {"$type": "date"}, "uploader_link": {"$in": senders.uploader_link.tolist()}},
	{"header": 1, "published_at": 1, "uploader_link": 1, "tickers.symbol": 1, "lede": {"$substrCP": [{"$ifNull": ["$body", ""]}, 0, 1001]}},
	batch_size=5000)
for d in cursor:
	lede = d["lede"]
	lede = re.sub(r"\S*$", "", lede) if len(lede) > 1000 else lede
	header = re.sub(r"\s+", " ", d.get("header") or "").strip()
	if len(re.findall(r" (the|and|of|to) ", re.sub(r"\s+", " ", header + " " + lede).lower())) >= 4:
		rows.append((d["_id"], d["uploader_link"], d["published_at"], header[:300], any(k.get("symbol") == symbol[d["uploader_link"]] for k in d.get("tickers") or [])))
r = pd.DataFrame(rows, columns=["id", "uploader_link", "published_at", "header", "prints"]).merge(senders, on="uploader_link")
r = r[r.link.ne("sec") | r.named | (r.groupby("uploader_link").prints.transform("mean") >= PRINT_MIN)]

p = {}
for i in range(0, len(r), 50000):
	for q in db["predictions"].find({"model_version": version, "article_id": {"$in": r.id[i:i + 50000].tolist()}}, {"article_id": 1, "predicted_class": 1, "class_probabilities": 1}):
		p[q["article_id"]] = (q["predicted_class"] == 1, q["class_probabilities"][1])
r["launch"] = r.id.map(lambda i: p.get(i, (False, None))[0])
r["p_launch"] = r.id.map(lambda i: p.get(i, (False, None))[1])
r = r.sort_values(["published_at", "id"])[["id", "uploader_link", "link", "cik", "ticker", "exchange", "published_at", "header", "launch", "p_launch"]]
r.to_parquet(Path(__file__).parent / "releases.parquet", index=False)

print(version)
print(len(r), "releases,", int(r.launch.sum()), "launches")
print(r.groupby("link").agg(senders=("uploader_link", "nunique"), stocks=("ticker", "nunique"), releases=("id", "size"), launches=("launch", "sum")).to_string())
