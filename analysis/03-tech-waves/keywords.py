"""Monthly keyword shares for technology waves (mobile apps, cloud, SaaS, big data, IoT, 3D printing,
wearables, VR/AR, metaverse, crypto, AI) -> CSVs, and for the extra series of wave_terms.py
(EXTRA_SERIES) -> extra/.

Text matched is the header plus the lede (first 1,000 characters of the body,
trailing partial word dropped), whitespace-collapsed. All terms are case-insensitive
except those wrapped in `(?-i:...)`.

Releases kept, in both numerator and denominator: scraped, dated, sender not
blacklisted, English (at least four of " the/and/of/to " in the text), and sender
not a market-research firm. A sender is market research if it has at least 20
releases and at least 25% of its headers read like a market-size report, or if its
slug is in ANALYST_FIRMS. Launch flags come from the latest `launch` run, as in
01-release-counts.

Outputs:
  monthly.csv   month, group (all|launch), series, n, senders, total, total_senders (months with n = 0 omitted)
  terms.csv     month, group, series, term, n
  coverage.csv  month, scraped, market_research, non_english, kept
  senders.csv   senders with n >= 20 and report-header share >= 10%, and whether dropped
  samples.csv   up to 10 random matched headers per series and year
  companies_<launch version>.csv
                series, uploader_link, first_month, last_month, n, first_launch_month, n_launch
  releases_<launch version>.csv
                uploader_link, year, family, n: launch releases per sender and calendar year, in all
                (family _total) and matching each technology family (a series with its broad parent
                and narrower children, named by its broadest series)

The extra series go to OUT_DIR/extra/ in files of the same names and columns: monthly.csv,
terms.csv, samples.csv, companies_<launch version>.csv and releases_<launch version>.csv
(with family _total repeated). extra/launches.csv lists every kept launch release: id
(article id, as `id` in 08-need-map/releases.parquet), month, uploader_link, series (the
matched extra series, ";"-separated, empty if none).

    python keywords.py [SAMPLE_SIZE OUT_DIR]

SAMPLE_SIZE 0 runs on all releases.
"""
import csv
import multiprocessing
import random
import re
import sys
from collections import Counter, defaultdict
from functools import partial
from pathlib import Path

from pymongo import MongoClient

from wave_terms import ANALYST_FIRMS, EXTRA_PARENT, EXTRA_SERIES, MARKET_REPORT_HEADER, PARENT, SERIES, match

# Fork before the Mongo client exists
pool = multiprocessing.get_context("fork").Pool(12)
db = MongoClient("mongodb://localhost:27017")["prn"]
sample = int(sys.argv[1]) if len(sys.argv) > 1 else None
out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).parent
blocked = db["sender_blacklist"].distinct("_id")
version = db["model_runs"].find_one({"task": "launch"}, sort=[("trained_at", -1)])["_id"]
launch = {p["article_id"] for p in db["predictions"].find({"model_version": version, "predicted_class": 1}, {"article_id": 1})}
eligible = {"status": "scraped", "published_at": {"$type": "date"}, "uploader_link": {"$nin": blocked}}

senders = list(db["articles"].aggregate([
	{"$match": eligible},
	{"$group": {
		"_id": "$uploader_link", "n": {"$sum": 1},
		"report": {"$sum": {"$cond": [{"$regexMatch": {"input": {"$ifNull": ["$header", ""]}, "regex": MARKET_REPORT_HEADER, "options": "i"}}, 1, 0]}},
	}},
	{"$match": {"n": {"$gte": 20}}},
], allowDiskUse=True))
for s in senders:
	s["share"] = s["report"] / s["n"]
	s["dropped"] = s["share"] >= 0.25 or bool(ANALYST_FIRMS.match(s["_id"] or ""))
market_research = {s["_id"] for s in senders if s["dropped"]}

pipeline = [{"$match": eligible}] + ([{"$sample": {"size": sample}}] if sample else []) + [
	{"$project": {"header": 1, "published_at": 1, "uploader_link": 1, "lede": {"$substrCP": [{"$ifNull": ["$body", ""]}, 0, 1001]}}},
]

n, terms, coverage = Counter(), Counter(), Counter()
who = defaultdict(set)
firms = {}
releases = Counter()
seen, samples = Counter(), defaultdict(list)
rng, rng_extra = random.Random(0), random.Random(0)
launches = []
for i, (d, english, hits) in enumerate(pool.imap(partial(match, extra=True), db["articles"].aggregate(pipeline, allowDiskUse=True), chunksize=200)):
	month = d["published_at"].strftime("%Y-%m")
	coverage[month, "scraped"] += 1
	if d.get("uploader_link") in market_research:
		coverage[month, "market_research"] += 1
		continue
	if not english:
		coverage[month, "non_english"] += 1
		continue
	coverage[month, "kept"] += 1
	groups = ("all", "launch") if d["_id"] in launch else ("all",)
	if "launch" in groups:
		launches.append([d["_id"], month, d.get("uploader_link"), ";".join(s for s in hits if s in EXTRA_SERIES)])
		# A family's broadest series is the one hit without a parent
		for fam in ["_total", *(s for s in hits if s not in PARENT and s not in EXTRA_PARENT)]:
			releases[d.get("uploader_link"), month[:4], fam] += 1
	for g in groups:
		n[month, g, "_total"] += 1
		who[month, g, "_total"].add(d.get("uploader_link"))
	for s, hit in hits.items():
		for g in groups:
			n[month, g, s] += 1
			who[month, g, s].add(d.get("uploader_link"))
			for t in hit:
				terms[month, g, s, t] += 1
		f = firms.setdefault((s, d.get("uploader_link")), [month, month, 0, None, 0])
		f[0], f[1], f[2] = min(f[0], month), max(f[1], month), f[2] + 1
		if "launch" in groups:
			f[3], f[4] = min(f[3] or month, month), f[4] + 1
		key = (s, month[:4])
		seen[key] += 1
		row = [s, month, d["_id"] in launch, re.sub(r"\s+", " ", d.get("header") or "").strip(), "; ".join(hit), d["_id"]]
		if len(samples[key]) < 10:
			samples[key].append(row)
		elif (j := (rng_extra if s in EXTRA_SERIES else rng).randrange(seen[key])) < 10:
			samples[key][j] = row
	if i % 100000 == 0:
		print(i, month, flush=True)
pool.close()

for folder, names in ((out, SERIES), (out / "extra", EXTRA_SERIES)):
	folder.mkdir(parents=True, exist_ok=True)
	with open(folder / "monthly.csv", "w", newline="") as f:
		w = csv.writer(f)
		w.writerow(["month", "group", "series", "n", "senders", "total", "total_senders"])
		for (m, g, s), k in sorted(n.items()):
			if s in names:
				w.writerow([m, g, s, k, len(who[m, g, s]), n[m, g, "_total"], len(who[m, g, "_total"])])
	with open(folder / "terms.csv", "w", newline="") as f:
		w = csv.writer(f)
		w.writerow(["month", "group", "series", "term", "n"])
		w.writerows([*k, v] for k, v in sorted(terms.items()) if k[2] in names)
	with open(folder / "samples.csv", "w", newline="") as f:
		w = csv.writer(f)
		w.writerow(["series", "month", "launch", "header", "terms", "id"])
		for k in sorted(k for k in samples if k[0] in names):
			w.writerows(sorted(samples[k], key=lambda r: r[1]))
	with open(folder / f"companies_{version}.csv", "w", newline="") as f:
		w = csv.writer(f)
		w.writerow(["series", "uploader_link", "first_month", "last_month", "n", "first_launch_month", "n_launch"])
		w.writerows([*k, *v] for k, v in sorted((kv for kv in firms.items() if kv[0][0] in names), key=lambda kv: (kv[0][0], kv[1][0], kv[0][1] or "")))
	with open(folder / f"releases_{version}.csv", "w", newline="") as f:
		w = csv.writer(f)
		w.writerow(["uploader_link", "year", "family", "n"])
		w.writerows([*k, v] for k, v in sorted((kv for kv in releases.items() if kv[0][2] in names or kv[0][2] == "_total"), key=lambda kv: (kv[0][0] or "", kv[0][1], kv[0][2])))
with open(out / "coverage.csv", "w", newline="") as f:
	w = csv.writer(f)
	w.writerow(["month", "scraped", "market_research", "non_english", "kept", "launch_kept", "launch_version"])
	for m in sorted({m for m, _ in coverage}):
		w.writerow([m, *(coverage[m, c] for c in ("scraped", "market_research", "non_english", "kept")), n[m, "launch", "_total"], version])
with open(out / "senders.csv", "w", newline="") as f:
	w = csv.writer(f)
	w.writerow(["uploader_link", "n", "report_headers", "share", "dropped"])
	w.writerows([s["_id"], s["n"], s["report"], round(s["share"], 3), s["dropped"]] for s in sorted(senders, key=lambda s: -s["share"]) if s["share"] >= 0.1 or s["dropped"])
with open(out / "extra" / "launches.csv", "w", newline="") as f:
	w = csv.writer(f)
	w.writerow(["id", "month", "uploader_link", "series"])
	w.writerows(launches)
