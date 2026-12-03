"""Characteristics of the senders entering each technology wave early, at the peak and late -> xlsx.

A sender enters a wave in the month of its first matching release (`first_month` in the
03-tech-waves companies file). Waves are the headline series of 03-tech-waves, all
releases, measured by the centred 12-month rate per 1,000 releases. Two ways split a
wave into early / peak / late:

  level  peak: the contiguous run of months around the peak month whose rate is at least
         80% of the peak rate
  time   peak: the peak month +/- 6 months

Early is every month before the peak window, late every month after it. A level window
that runs into the first or last month with a centred rate is open on that side, and the
period beyond it is left empty. Entries in the current, partial month are dropped. Only
senders with `org_type` operating_company are kept.

Per sender, at its entry month:
  releases_prior, launches_prior  releases (launch-model positives) before the entry month
  releases_prior_rank             percentile of releases_prior among the operating companies
                                  with a release that month; `_returning` keeps senders whose
                                  entry month is after their first month in the corpus
  years_since_first_release       entry month minus the sender's first release in the corpus
  pct_first_month_in_corpus       entry month is the sender's first month in the corpus
  years_since_founding            entry year minus `founded_year`
  public, origin, revenue, assets, employees  from `companies`, as of now
Releases are counted as in 03-tech-waves: scraped, dated, English. Revenue and assets
are USD only, in millions. Origin is `country`, grouped. Shares and medians are over
senders with a known value; `known_*` columns give that coverage in %.

Rows "All (mean)" average the technologies' values with equal weight; "All (pooled)"
computes each metric over every sender-technology entry.

Every metric comes with a random-mention benchmark. Each operating company keeps its
observed number of releases in every month, and each release matches a technology with
probability equal to that month's share of matching releases among all kept releases
(03-tech-waves/monthly.csv), independently of the sender. A sender with n releases in a
month therefore matches with probability 1 - (1 - share)^n, and its simulated entry month
is the first month with a match. Simulated entrants are split into periods and summarised
like the observed ones, pooled over DRAWS draws (`senders` is the count per draw). The
benchmark carries the release volume of each sender, the changing mix of senders on the
wire and the shape of the wave, so `<metric>_excess` = observed - `<metric>_benchmark`
measures which senders select into a technology.

The launch variant restricts everything that defines a wave to product launches
(launch-model positives): entry is the first matching launch (`first_launch_month`), the
wave and its peak are the launch series per 1,000 launches, and the benchmark draws over
each sender's launches with the share of matching launches among all launches. The
per-sender metrics are the same in both variants.

Outputs:
  by_technology.xlsx  sheets level, time: technology, period, then per metric the observed
                      value, `_benchmark` and `_excess`; sheet peaks: peak month, rate and
                      window bounds per technology
  by_metric.xlsx      sheets level, time: metric, period, one column per technology
  by_technology_launch.xlsx, by_metric_launch.xlsx
                      the same for the launch variant

    python senders.py [COMPANIES_CSV]   (default: newest 03-tech-waves/companies_*.csv)
"""
import re
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
from pymongo import MongoClient

HERE = Path(__file__).parent
WAVES = HERE.parent / "03-tech-waves"
LABELS = {
	"mobile": "Mobile apps", "cloud": "Cloud", "saas": "SaaS", "big_data": "Big data", "iot": "Internet of things",
	"printing_3d": "3D printing", "wearables": "Wearables", "xr": "VR / AR", "metaverse": "Metaverse", "crypto": "Crypto",
	"genai": "Generative AI (excl. agents)", "agentic": "Agentic AI", "ai": "Any AI",
}
EUROPE = "AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE GB CH NO IS LI".split()
ORIGIN = {"US": "US", "CA": "Canada", "CN": "China", "HK": "China", "MO": "China", "JP": "Japan", "IN": "India", "IL": "Israel", **dict.fromkeys(EUROPE, "Europe")}
ORIGINS = ["US", "Canada", "Europe", "China", "Japan", "India", "Israel", "Other"]
PERIODS = ["early", "peak", "late"]
DRAWS = 5

path = Path(sys.argv[1]) if len(sys.argv) > 1 else max(WAVES.glob("companies_*.csv"))
version = path.stem.removeprefix("companies_")

# Pre-2011 coverage is thin; the last month is still being scraped
cv = pd.read_csv(WAVES / "coverage.csv")
cv = cv[(cv.month >= "2011-01") & (cv.month < cv.month.max())].set_index("month")
last_month = cv.index.max()
monthly = pd.read_csv(WAVES / "monthly.csv")
companies = pd.read_csv(path)
companies = companies[companies.series.isin(list(LABELS))]

db = MongoClient("mongodb://localhost:27017")["prn"]
launch = {p["article_id"] for p in db["predictions"].find({"model_version": version, "predicted_class": 1}, {"article_id": 1})}
co = pd.DataFrame(db["companies"].find({}, {
	"org_type": 1, "founded_year": 1, "is_public": 1, "country": 1,
	"revenue": 1, "revenue_unit": 1, "assets": 1, "assets_unit": 1, "employees": 1,
})).rename(columns={"_id": "uploader_link"})
# Benchmark population: operating companies kept by 03-tech-waves
market_research = pd.read_csv(WAVES / "senders.csv").query("dropped").uploader_link
operating = set(co.uploader_link[(co.org_type == "operating_company") & ~co.uploader_link.isin(market_research)])
releases, launches = Counter(), Counter()
cursor = db["articles"].find(
	{"status": "scraped", "published_at": {"$type": "date"}, "uploader_link": {"$nin": db["sender_blacklist"].distinct("_id")}},
	{"header": 1, "published_at": 1, "uploader_link": 1, "lede": {"$substrCP": [{"$ifNull": ["$body", ""]}, 0, 1001]}},
	batch_size=5000)
for i, d in enumerate(cursor):
	# English rule from 03-tech-waves/keywords.py
	lede = d["lede"]
	lede = re.sub(r"\S*$", "", lede) if len(lede) > 1000 else lede
	text = re.sub(r"\s+", " ", (d.get("header") or "") + " " + lede).strip()
	if d.get("uploader_link") in operating and len(re.findall(r" (the|and|of|to) ", text.lower())) >= 4:
		key = d["uploader_link"], d["published_at"].strftime("%Y-%m")
		releases[key] += 1
		launches[key] += d["_id"] in launch
	if i % 200000 == 0:
		print(i, flush=True)

# One row per sender and month with a release, carrying every metric as of that month
sm = pd.DataFrame([(*k, v, launches[k]) for k, v in releases.items()], columns=["uploader_link", "month", "n", "n_launch"])
sm = sm[sm.month <= last_month].sort_values(["uploader_link", "month"]).merge(co, on="uploader_link").reset_index(drop=True)
g = sm.groupby("uploader_link")
sm["releases_prior"] = g.n.cumsum() - sm.n
sm["launches_prior"] = g.n_launch.cumsum() - sm.n_launch
first = g.month.transform("min")
sm["years_since_first_release"] = (
	sm.month.str[:4].astype(float) * 12 + sm.month.str[5:].astype(float)
	- first.str[:4].astype(float) * 12 - first.str[5:].astype(float)) / 12
sm["releases_prior_rank"] = 100 * sm.groupby("month").releases_prior.rank(pct=True)
sm["years_since_founding"] = sm.month.str[:4].astype(float) - sm.founded_year
sm["public"] = sm.is_public.map({True: 100.0, False: 0.0})
sm["origin"] = sm.country.map(ORIGIN).fillna("Other").where(sm.country.notna())
sm["revenue_usd_m"] = sm.revenue.where(sm.revenue_unit == "USD") / 1e6
sm["assets_usd_m"] = sm.assets.where(sm.assets_unit == "USD") / 1e6


def summarise(g):
	"""Metrics for one technology-period cell of entering senders."""
	return pd.Series({
		"senders": len(g),
		"releases_prior_median": g.releases_prior.median(), "releases_prior_mean": g.releases_prior.mean(),
		"releases_prior_rank_mean": g.releases_prior_rank.mean(),
		"releases_prior_rank_mean_returning": g.releases_prior_rank[g.years_since_first_release > 0].mean(),
		"launches_prior_median": g.launches_prior.median(), "launches_prior_mean": g.launches_prior.mean(),
		"years_since_first_release_median": g.years_since_first_release.median(), "years_since_first_release_mean": g.years_since_first_release.mean(),
		"pct_first_month_in_corpus": 100 * (g.years_since_first_release == 0).mean(),
		"years_since_founding_median": g.years_since_founding.median(),
		"pct_public": g.public.mean(),
		**{f"pct_{o.lower()}": 100 * (g.origin.dropna() == o).mean() for o in ORIGINS},
		"revenue_usd_m_median": g.revenue_usd_m.median(), "assets_usd_m_median": g.assets_usd_m.median(),
		"employees_median": g.employees.median(),
		**{f"known_{c}": 100 * g[c].notna().mean() for c in ["founded_year", "public", "origin", "revenue_usd_m", "assets_usd_m", "employees"]},
	})


rng = np.random.default_rng(0)
sender = sm.uploader_link.factorize()[0]
grid = pd.MultiIndex.from_product([LABELS, PERIODS], names=["series", "period"])
for group, suffix in [("all", ""), ("launch", "_launch")]:
	# Peaks, smoothed as in 03-tech-waves/plot.R: data.table's centred window covers months i-5..i+6
	m = monthly[monthly.group == group]
	n = m.pivot(index="month", columns="series", values="n").reindex(cv.index).fillna(0)[list(LABELS)]
	total = cv.kept if group == "all" else cv.launch_kept
	smooth = 1000 * n.rolling(12).sum().shift(-6).div(total.rolling(12).sum().shift(-6), axis=0)

	peaks = []
	for s in LABELS:
		v = smooth[s].to_numpy()
		i = lo = hi = int(np.nanargmax(v))
		while lo > 0 and v[lo - 1] >= 0.8 * v[i]:
			lo -= 1
		while hi < len(v) - 1 and v[hi + 1] >= 0.8 * v[i]:
			hi += 1
		valid = np.flatnonzero(~np.isnan(v))
		peak = pd.Period(smooth.index[i], "M")
		peaks.append({
			"series": s, "technology": LABELS[s], "peak_month": str(peak), "peak_rate": round(v[i], 1),
			"level_from": smooth.index[lo], "level_to": smooth.index[hi],
			"level_open_start": lo == valid[0], "level_open_end": hi == valid[-1],
			"time_from": str(peak - 6), "time_to": str(peak + 6),
		})
	peaks = pd.DataFrame(peaks).set_index("series")

	first_month = companies.first_month if group == "all" else companies.first_launch_month
	entries = companies.assign(first_month=first_month)[first_month.fillna("9") <= last_month]
	n_dropped = (entries.uploader_link.map(co.set_index("uploader_link").org_type) != "operating_company").sum()
	e = entries[["series", "uploader_link", "first_month"]].merge(sm, left_on=["uploader_link", "first_month"], right_on=["uploader_link", "month"])
	print(group, "observed entries:", len(e), "of", len(entries), "before the operating-company filter")

	share = m.assign(share=m.n / m.total).pivot(index="month", columns="series", values="share")
	count = (sm.n if group == "all" else sm.n_launch).to_numpy()
	draws = []
	for s in LABELS:
		p = 1 - (1 - sm.month.map(share[s]).fillna(0).to_numpy()) ** count
		for _ in range(DRAWS):
			hit = np.flatnonzero(rng.random(len(sm)) < p)
			# sm is sorted by sender and month, so the first hit per sender is its entry month
			draws.append(sm.iloc[hit[np.unique(sender[hit], return_index=True)[1]]].assign(series=s))
	sim = pd.concat(draws, ignore_index=True)

	long, wide = {}, {}
	for definition in ["level", "time"]:
		tables = {}
		for source, x in [("observed", e), ("benchmark", sim)]:
			p = peaks.loc[x.series]
			period = pd.Series(np.select(
				[x.month.to_numpy() < p[f"{definition}_from"].to_numpy(), x.month.to_numpy() <= p[f"{definition}_to"].to_numpy()],
				["early", "peak"], "late"), index=x.index)
			if definition == "level":
				period[(period == "early") & p.level_open_start.to_numpy()] = None
				period[(period == "late") & p.level_open_end.to_numpy()] = None
			x["period"] = period
			t = x.groupby(["series", "period"]).apply(summarise, include_groups=False).reindex(grid)
			t["senders"] = t.senders.fillna(0)
			t = t.reset_index()
			t.insert(0, "technology", t.series.map(LABELS))
			mean = t.groupby("period", sort=False).mean(numeric_only=True).reset_index().assign(technology="All (mean)")
			pooled = x.groupby("period").apply(summarise, include_groups=False).reindex(PERIODS).reset_index().assign(technology="All (pooled)")
			tables[source] = pd.concat([t.drop(columns="series"), mean, pooled]).set_index(["technology", "period"])
		tables["benchmark"]["senders"] /= DRAWS
		peaks[[f"{definition}_{q}" for q in PERIODS]] = tables["observed"].senders.unstack().reindex(index=peaks.technology, columns=PERIODS).astype(int).to_numpy()
		long[definition] = pd.concat([
			pd.DataFrame({c: tables["observed"][c], f"{c}_benchmark": tables["benchmark"][c], f"{c}_excess": tables["observed"][c] - tables["benchmark"][c]})
			for c in tables["observed"].columns], axis=1).round(1).reset_index()
		wide[definition] = (long[definition].melt(id_vars=["technology", "period"], var_name="metric")
			.pivot(index=["metric", "period"], columns="technology", values="value")
			.reindex(index=pd.MultiIndex.from_product([long[definition].columns[2:], PERIODS]), columns=[*LABELS.values(), "All (mean)", "All (pooled)"])
			.rename_axis(["metric", "period"]).reset_index())

	peaks["entries_dropped_not_operating"] = n_dropped
	peaks["launch_version"] = version
	for name, sheets in [("by_technology", {**long, "peaks": peaks}), ("by_metric", wide)]:
		with pd.ExcelWriter(HERE / f"{name}{suffix}.xlsx") as xl:
			for sheet, df in sheets.items():
				df.to_excel(xl, sheet_name=sheet, index=False, freeze_panes=(1, 2))
				for col in xl.sheets[sheet].columns:
					xl.sheets[sheet].column_dimensions[col[0].column_letter].width = max(10, min(32, max(len(str(c.value or "")) for c in col) + 2))
	print(peaks.drop(columns=["launch_version"]).to_string())
