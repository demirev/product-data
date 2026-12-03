"""Launch-day reaction and estimated value of launches by technology wave and by need
cluster -> by_wave.csv, by_need.csv.

Launches are those of launches.parquet with a value, a release issued twice on a day
counted once.

Waves are the narrow keyword series of 03-tech-waves (wave_terms.py), matched on the
headline and the first 1,000 characters of the body, and `ai_model`, a positive of the
newest `ai` run. A launch counts in every wave it matches; `none` holds the launches that
match no wave and `all` every launch.

Need clusters are those of 11-ai-needs/clusters.parquet at each number of clusters in
LEVELS, named in ai_needs.xlsx. They cover the launches that have need statements in
08-need-map/releases.parquet; a launch counts in every cluster one of its needs falls in,
and `all` holds every launch with a need statement.

Columns, one row per group:
  launches, stocks          valued launches in the group and the stocks behind them
  mktcap                    median market capitalisation of the stock, $ billion of 2025
  value_mean, value_median  `value`, $ million of 2025
  share                     mean E[v | R] in percent of market capitalisation
  R                         mean launch-day return over the market, basis points
  z, z_lo, z_hi             mean of R / s_e, the return in units of the stock's usual daily
                            move, with a 95% interval from BOOT resamples of stocks
by_wave.csv starts with `wave`; by_need.csv with `level`, `cluster`, `name`.

    python breakdown.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from pymongo import MongoClient

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "03-tech-waves"))
from wave_terms import SERIES, match  # noqa: E402

LEVELS, BOOT = [8, 16, 32], 1000

L = pd.read_parquet(HERE / "launches.parquet")
L = L[L.value.notna()].drop_duplicates(["stock", "date", "header"]).reset_index(drop=True)
L["share"] = L.value * L.n_launch / L.mktcap * 100
L["z"] = L.R / L.s_e
stock = pd.factorize(L.stock)[0]
draws = np.random.default_rng(0).multinomial(stock.max() + 1, np.full(stock.max() + 1, 1 / (stock.max() + 1)), BOOT)


def measures(rows):
	d = L.loc[rows]
	z = np.bincount(stock[rows], d.z, stock.max() + 1), np.bincount(stock[rows], minlength=stock.max() + 1)
	with np.errstate(invalid="ignore"):
		lo, hi = np.nanquantile((draws @ z[0]) / (draws @ z[1]), [0.025, 0.975])
	return {"launches": len(d), "stocks": d.stock.nunique(), "mktcap": d.mktcap.median() / 1e3, "value_mean": d.value.mean(), "value_median": d.value.median(),
		"share": d.share.mean(), "R": d.R.mean() * 1e4, "z": d.z.mean(), "z_lo": lo, "z_hi": hi}


db = MongoClient("mongodb://localhost:27017")["prn"]
ai_version = db["model_runs"].find_one({"task": "ai"}, sort=[("trained_at", -1)])["_id"]
waves = {d["_id"]: set(hits) for d, english, hits in map(match, db["articles"].aggregate([
	{"$match": {"_id": {"$in": L.id.tolist()}}},
	{"$project": {"header": 1, "lede": {"$substrCP": [{"$ifNull": ["$body", ""]}, 0, 1001]}}}]))}
for q in db["predictions"].find({"model_version": ai_version, "predicted_class": 1, "article_id": {"$in": L.id.tolist()}}, {"article_id": 1}):
	waves[q["article_id"]].add("ai_model")
narrow = [s for s in SERIES if not s.endswith("_broad")] + ["ai_model"]
hit = pd.DataFrame({s: L.id.map(lambda i: s in waves[i]) for s in narrow})
groups = {"all": np.ones(len(L), bool), "none": ~hit.any(axis=1).to_numpy(), **{s: hit[s].to_numpy() for s in narrow}}
by_wave = pd.DataFrame([{"wave": w, **measures(np.flatnonzero(m))} for w, m in groups.items() if m.any()])
by_wave.round(3).to_csv(HERE / "by_wave.csv", index=False)
print(by_wave.round(2).to_string(index=False))

needs = pd.read_parquet(HERE.parent / "08-need-map" / "releases.parquet", columns=["id", "needs"]).explode("needs").dropna()
needs = needs.merge(pd.read_parquet(HERE.parent / "11-ai-needs" / "clusters.parquet"), left_on="needs", right_on="text")
needs["row"] = needs.id.map(pd.Series(L.index, index=L.id))
needs = needs.dropna(subset="row").astype({"row": int})
by_need = [{"level": 0, "cluster": -1, "name": "all", **measures(needs.row.unique())}]
for K in LEVELS:
	names = pd.read_excel(HERE.parent / "11-ai-needs" / "ai_needs.xlsx", sheet_name=str(K)).set_index(f"c{K}").name
	for c, rows in needs.groupby(f"c{K}").row.unique().items():
		by_need.append({"level": K, "cluster": c, "name": names[c], **measures(rows)})
by_need = pd.DataFrame(by_need)
by_need.round(3).to_csv(HERE / "by_need.csv", index=False)
print(by_need[by_need.level.isin([0, 16])].round(2).to_string(index=False))
