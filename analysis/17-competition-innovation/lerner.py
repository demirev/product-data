"""Lerner index of SEC filers by SIC industry and year -> firms.csv, lerner.csv.

Annual values come from SEC's XBRL frames, one file per concept and calendar year, covering
every filer that reports in USD. A frame for year y holds fiscal years of about twelve
months centred in y. A firm's revenue is the largest value among the concepts in REVENUE,
since a filer may tag a component next to the total. Its SIC code is the one on its SEC
submissions record: from `company_enrichment` where the enricher has fetched it, else
fetched here. Filers without one are left out.

A firm-year enters with revenue of at least FLOOR and a reported operating income. Its
Lerner index is operating income over revenue, limited to the range from -1 to 1.

Per industry (two-, three- and four-digit SIC) and year:
  firms          firm-years
  lerner         mean Lerner index over firms
  lerner_median  median over firms
  lerner_agg     total operating income over total revenue
  gross          mean of gross profit over revenue (same limits), over the firms
                 that report gross profit; `gross_firms` counts them
  lerner_fixed, gross_fixed
                 the two means over a fixed set of firms: those with the margin in every
                 year of FIXED; `fixed_firms` and `gross_fixed_firms` count the firms of
                 the set present in the year
  rd             total R&D expense over total revenue, a firm without R&D counted as
                 zero; a firm's R&D is the largest value among the concepts in RD, and
                 `rd_firms` counts the firms that report it

Downloads are kept in data/sec/ (frames/<concept>_<year>.json, sic.csv) and not repeated.
The User-Agent is ENRICH_CONTACT when set.

firms.csv: cik, year, sic, revenue, operating_income, gross_profit, rd
lerner.csv: digits, sic, year, firms, lerner, lerner_median, lerner_agg, gross, gross_firms,
  lerner_fixed, fixed_firms, gross_fixed, gross_fixed_firms, rd, rd_firms

    python lerner.py
"""
import json
import os
import time
from pathlib import Path

import pandas as pd
import requests
from pymongo import MongoClient

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[1] / "data" / "sec"
YEARS, FIXED, FLOOR = range(2009, 2026), range(2011, 2026), 1e6
REVENUE = ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "RevenueFromContractWithCustomerIncludingAssessedTax",
	"SalesRevenueNet", "SalesRevenueGoodsNet", "SalesRevenueServicesNet"]
RD = ["ResearchAndDevelopmentExpense", "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost"]
CONCEPTS = REVENUE + ["OperatingIncomeLoss", "GrossProfit"] + RD

(DATA / "frames").mkdir(parents=True, exist_ok=True)
session = requests.Session()
session.headers.update({"User-Agent": os.environ.get("ENRICH_CONTACT") or "research-script", "Accept-Encoding": "gzip, deflate"})

rows = []
for concept in CONCEPTS:
	for year in YEARS:
		f = DATA / "frames" / f"{concept}_{year}.json"
		if not f.exists():
			r = session.get(f"https://data.sec.gov/api/xbrl/frames/us-gaap/{concept}/USD/CY{year}.json", timeout=60)
			# A concept not used in a year has no frame
			f.write_text(r.text if r.status_code == 200 else '{"data": []}')
			if r.status_code not in (200, 404):
				f.unlink()
				r.raise_for_status()
			time.sleep(0.2)
		rows += [(d["cik"], year, concept, d["val"]) for d in json.loads(f.read_text())["data"]]
v = pd.DataFrame(rows, columns=["cik", "year", "concept", "val"]).pivot_table(index=["cik", "year"], columns="concept", values="val", aggfunc="max")
firms = pd.DataFrame({"revenue": v[REVENUE].max(axis=1), "operating_income": v.OperatingIncomeLoss, "gross_profit": v.GrossProfit, "rd": v[RD].max(axis=1)}).reset_index()
firms = firms[(firms.revenue >= FLOOR) & firms.operating_income.notna()]
print(len(firms), "firm-years,", firms.cik.nunique(), "firms", flush=True)

sic_file = DATA / "sic.csv"
if not sic_file.exists():
	db = MongoClient("mongodb://localhost:27017")["prn"]
	known = db["company_enrichment"].find({"sec.submissions.sic": {"$nin": [None, ""]}}, {"sec.cik": 1, "sec.submissions.sic": 1})
	pd.DataFrame([(int(d["sec"]["cik"]), d["sec"]["submissions"]["sic"]) for d in known], columns=["cik", "sic"]).drop_duplicates("cik").to_csv(sic_file, index=False)
todo = sorted(set(firms.cik) - set(pd.read_csv(sic_file).cik))
print(len(todo), "SIC codes to fetch", flush=True)

with open(sic_file, "a") as out:
	for i, cik in enumerate(todo):
		# SEC blocks an address for ten minutes above 10 requests a second, counted over every client on it
		time.sleep(0.25)
		r = session.get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", timeout=60)
		while r.status_code == 429:
			print("rate limited; waiting", flush=True)
			time.sleep(120)
			r = session.get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", timeout=60)
		if r.status_code != 404:
			r.raise_for_status()
		out.write(f"{cik},{r.json().get('sic') or '' if r.status_code == 200 else ''}\n")
		if i % 500 == 0:
			out.flush()
			print(i, flush=True)

sic = pd.read_csv(sic_file, dtype={"sic": str}).dropna().drop_duplicates("cik")
# 0000 is SEC's placeholder for no industry
firms = firms.merge(sic.assign(sic=sic.sic.str.zfill(4)).query("sic != '0000'"), on="cik")
firms[["cik", "year", "sic", "revenue", "operating_income", "gross_profit", "rd"]].to_csv(HERE / "firms.csv", index=False)

firms["l"] = (firms.operating_income / firms.revenue).clip(-1, 1)
firms["g"] = (firms.gross_profit / firms.revenue).clip(-1, 1)
for v in ("l", "g"):
	n = firms[firms.year.isin(FIXED) & firms[v].notna()].cik.value_counts()
	firms[v + "_fixed"] = firms[v].where(firms.cik.isin(n.index[n == len(FIXED)]))
out = []
for digits in (2, 3, 4):
	g = firms.groupby([firms.sic.str[:digits].rename("sic"), "year"])
	out.append(pd.DataFrame({
		"digits": digits, "firms": g.size(), "lerner": g.l.mean(), "lerner_median": g.l.median(),
		"lerner_agg": g.operating_income.sum() / g.revenue.sum(), "gross": g.g.mean(), "gross_firms": g.g.count(),
		"lerner_fixed": g.l_fixed.mean(), "fixed_firms": g.l_fixed.count(), "gross_fixed": g.g_fixed.mean(), "gross_fixed_firms": g.g_fixed.count(),
		"rd": g.rd.sum() / g.revenue.sum(), "rd_firms": g.rd.count(),
	}).reset_index())
pd.concat(out)[["digits", "sic", "year"] + list(out[0].columns[3:])].to_csv(HERE / "lerner.csv", index=False)
print(len(firms), "firm-years with SIC,", firms.cik.nunique(), "firms")
