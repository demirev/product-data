"""Query parsing and the reads behind every endpoint.

The whole app reads three collections, all built by `readmodel.py` and all
denormalized enough that no request needs a join. What is left is turning query
strings into Mongo filters — and doing it strictly, because a researcher who
mistypes a filter should be told, not silently served the unfiltered set.
"""
import re
from datetime import datetime, timedelta, timezone

from pymongo import ASCENDING, DESCENDING

from .readmodel import WAVE_LABELS


PER_PAGE_DEFAULT = 24
PER_PAGE_MAX = 200
# CSV is streamed, so the cap is not about memory — it is about not handing
# somebody a 400 MB download because they forgot to filter.
CSV_MAX_ROWS = 50_000

RELEASE_SORTS = {
	"-published_at": [("published_at", DESCENDING), ("_id", ASCENDING)],
	"published_at": [("published_at", ASCENDING), ("_id", ASCENDING)],
	"-confidence": [("confidence", DESCENDING), ("_id", ASCENDING)],
}
COMPANY_SORTS = {
	"-n_product_releases": [("n_product_releases", DESCENDING), ("name_norm", ASCENDING)],
	"name": [("name_norm", ASCENDING)],
	"-last_product_release": [("last_product_release", DESCENDING), ("name_norm", ASCENDING)],
	"founded_year": [("founded_year", ASCENDING), ("name_norm", ASCENDING)],
}

KEYWORDS_MAX = 20
KEYWORD_CHARS = 80
# The map's per-city counts are a scan when keywords are set; past this the query is refused.
MAP_TIMEOUT_MS = 10_000
# Filters that keep the map's baseline the same set of releases: the share of a city's
# releases that match is taken among releases published in the same window, at the
# same launch confidence.
BASELINE_FILTERS = ("from", "to", "min_confidence")
# Filters that pick a subset of those releases, against which a share means something.
SUBSET_FILTERS = ("q", "kw", "wave", "category", "org_type", "company", "is_public", "ai", "place", "lang")

# `is_public` is three-valued and `unknown` is a real answer, so the three
# states have to partition the set exactly: null and missing both mean unknown.
PUBLIC_STATES = {"true": True, "false": False, "unknown": None}

# The language a release is written in, from its extraction.
LANGUAGES = {"en": "en", "other": {"$nin": ["en", None]}}


class BadQuery(ValueError):
	"""An invalid query parameter. The API turns these into 400s; anything else
	raised out of here is a bug and should surface as a 500."""


def _one(params, name, allowed):
	value = params.get(name)
	if value in (None, ""):
		return None
	if value not in allowed:
		raise BadQuery(f"{name} must be one of {', '.join(sorted(allowed))}")
	return value


def _number(params, name, cast, low=None, high=None):
	value = params.get(name)
	if value in (None, ""):
		return None
	try:
		value = cast(value)
	except ValueError:
		raise BadQuery(f"{name} must be a number")
	if low is not None and value < low:
		raise BadQuery(f"{name} must be at least {low}" + (f" and at most {high}" if high else ""))
	if high is not None and value > high:
		raise BadQuery(f"{name} must be at most {high}")
	return value


def _instant(params, name, end_of_day=False):
	"""Parse a date or datetime bound. A bare date as an upper bound means the
	whole of that day, which is what a date picker implies and not what a naive
	`<=` would give."""
	value = params.get(name)
	if value in (None, ""):
		return None
	try:
		parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
	except ValueError:
		raise BadQuery(f"{name} must be an ISO-8601 date or datetime")
	if parsed.tzinfo is not None:
		parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
	if end_of_day and len(value) == 10:
		parsed += timedelta(days=1) - timedelta(microseconds=1)
	return parsed


def page_of(params):
	page = _number(params, "page", int, low=1) or 1
	per_page = _number(params, "per_page", int, low=1, high=PER_PAGE_MAX) or PER_PAGE_DEFAULT
	return page, per_page


def release_filter(params):
	found = {}

	q = (params.get("q") or "").strip()
	if q:
		found["$text"] = {"$search": q}

	# Quotes around a phrase are how a reader marks one; a keyword is matched as a phrase anyway.
	keywords = [k.strip(" \t\"'“”") for k in (params.get("kw") or "").split(",")]
	keywords = [k for k in keywords if k]
	if len(keywords) > KEYWORDS_MAX or any(len(k) > KEYWORD_CHARS for k in keywords):
		raise BadQuery(f"kw takes at most {KEYWORDS_MAX} keywords of at most {KEYWORD_CHARS} characters")
	if keywords:
		# Whole words or phrases, any whitespace between words; (*UCP) makes \w cover
		# accented letters, so "dia" does not match inside "média".
		terms = "|".join(r"\s+".join(re.escape(w) for w in k.split()) for k in keywords)
		pattern = {"$regex": rf"(*UCP)(?<!\w)(?:{terms})(?!\w)", "$options": "i"}
		found["$or"] = [{"title": pattern}, {"summary": pattern}, {"need.headline_en": pattern}]

	waves = [w for w in params.getlist("wave") if w]
	if any(w not in WAVE_LABELS for w in waves):
		raise BadQuery(f"wave must be one of {', '.join(WAVE_LABELS)}")
	if waves:
		found["waves"] = {"$in": waves}

	place = _number(params, "place", int)
	if place is not None:
		found["place.id"] = place

	published = {}
	since, until = _instant(params, "from"), _instant(params, "to", end_of_day=True)
	if since:
		published["$gte"] = since
	if until:
		published["$lte"] = until
	if published:
		found["published_at"] = published

	categories = [c for c in params.getlist("category") if c]
	if categories:
		found["category"] = {"$in": categories}

	org_types = [o for o in params.getlist("org_type") if o]
	if org_types:
		found["company_org_type"] = {"$in": org_types}

	company = params.get("company")
	if company:
		found["company_id"] = company

	public = _one(params, "is_public", PUBLIC_STATES)
	if public:
		found["company_is_public"] = PUBLIC_STATES[public]

	ai = _one(params, "ai", ("true", "false"))
	if ai:
		found["is_ai"] = ai == "true"

	minimum = _number(params, "min_confidence", float, low=0, high=1)
	if minimum:
		found["confidence"] = {"$gte": minimum}

	lang = _one(params, "lang", LANGUAGES)
	if lang:
		found["lang"] = LANGUAGES[lang]

	return found


def places(collection, found):
	"""Releases per place under `found`: `{place id: [lon, lat, label, n]}`, and the
	number of matching releases whose sender has no place."""
	out, unplaced = {}, 0
	for row in collection.aggregate([
		{"$match": found},
		{"$group": {"_id": "$place.id", "place": {"$first": "$place"}, "n": {"$sum": 1}}},
	], maxTimeMS=MAP_TIMEOUT_MS):
		if row["_id"] is None:
			unplaced = row["n"]
		else:
			p = row["place"]
			out[row["_id"]] = [p["lon"], p["lat"], p["label"], row["n"]]
	return out, unplaced


def company_filter(params):
	found = {}

	# Not a filter so much as a permalink: one company's card at a stable URL,
	# which is what a release card and the overview tables link to.
	company = params.get("company")
	if company:
		found["_id"] = company

	q = (params.get("q") or "").strip()
	if q:
		# `fe_companies` holds one document per sender with a product release —
		# thousands, not the hundred thousand in `companies` — so an unanchored
		# scan for a substring beats making the researcher guess a prefix.
		found["name"] = {"$regex": re.escape(q), "$options": "i"}

	org_types = [o for o in params.getlist("org_type") if o]
	if org_types:
		found["org_type"] = {"$in": org_types}

	countries = [c for c in params.getlist("country") if c]
	if countries:
		found["country"] = {"$in": countries}

	public = _one(params, "is_public", PUBLIC_STATES)
	if public:
		found["is_public"] = PUBLIC_STATES[public]

	ticker = _one(params, "has_ticker", ("true", "false"))
	if ticker:
		found["ticker"] = {"$ne": None} if ticker == "true" else None

	releases = {}
	low = _number(params, "min_releases", int, low=0)
	high = _number(params, "max_releases", int, low=0)
	if low:
		releases["$gte"] = low
	if high:
		releases["$lte"] = high
	if releases:
		found["n_product_releases"] = releases

	founded = {}
	since = _number(params, "founded_from", int, low=0, high=2200)
	until = _number(params, "founded_to", int, low=0, high=2200)
	if since:
		founded["$gte"] = since
	if until:
		founded["$lte"] = until
	if founded:
		found["founded_year"] = founded

	return found


def sort_of(params, sorts):
	key = params.get("sort") or next(iter(sorts))
	if key not in sorts:
		raise BadQuery(f"sort must be one of {', '.join(sorts)}")
	return sorts[key]


def page_result(collection, found, sort, page, per_page, projection=None):
	cursor = collection.find(found, projection).sort(sort).skip((page - 1) * per_page).limit(per_page)
	return {
		"items": [serializable(doc) for doc in cursor],
		"total": collection.count_documents(found),
		"page": page,
		"per_page": per_page,
	}


def serializable(value):
	"""Mongo's datetimes are naive UTC; everything leaves here as ISO-8601 with
	an explicit Z, so the browser cannot read a timestamp as local time."""
	if isinstance(value, datetime):
		return value.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")
	if isinstance(value, dict):
		return {k: serializable(v) for k, v in value.items()}
	if isinstance(value, list):
		return [serializable(v) for v in value]
	return value


def meta(db):
	return db["fe_meta"].find_one({"_id": "meta"}) or {}


def overview(db, served):
	"""Everything the Overview tab renders, in one round of aggregations.

	The time series is returned by month whatever granularity is asked for: 12
	years of releases is ~150 rows, small enough that rolling months up into
	quarters or years belongs in the browser rather than in a second request.
	"""
	releases = db["fe_releases"]
	total = releases.count_documents({})

	def counts(field, limit=None):
		stages = [
			{"$group": {"_id": f"${field}", "n": {"$sum": 1}}},
			{"$sort": {"n": DESCENDING, "_id": ASCENDING}},
		]
		if limit:
			stages.append({"$limit": limit})
		return [{"key": g["_id"], "n": g["n"]} for g in releases.aggregate(stages)]

	by_category = counts("category", limit=10)
	series = [
		{"month": g["_id"], "n": g["n"], "n_ai": g["n_ai"]}
		for g in releases.aggregate([
			{"$group": {
				"_id": {"$dateToString": {"date": "$published_at", "format": "%Y-%m"}},
				"n": {"$sum": 1},
				"n_ai": {"$sum": {"$cond": [{"$eq": ["$is_ai", True]}, 1, 0]}},
			}},
			{"$sort": {"_id": ASCENDING}},
		])
	]

	return {
		"n_releases": total,
		"n_companies": db["fe_companies"].count_documents({}),
		"n_ai_releases": releases.count_documents({"is_ai": True}) if served.get("ai") else None,
		"published_from": serializable(served.get("facets", {}).get("published_from")),
		"published_to": serializable(served.get("facets", {}).get("published_to")),
		"series": series,
		"by_category": by_category,
		# The bar chart is "top 10 plus other", and the remainder is only
		# meaningful against the whole — including releases with no category.
		"other_categories": total - sum(c["n"] for c in by_category),
		"by_org_type": counts("company_org_type"),
		# Only releases the need extraction found needs in.
		"latest": [serializable(d) for d in releases.find(
			{"need.needs.0": {"$exists": True}}, {"dedupe_key": 0}).sort([("published_at", DESCENDING)]).limit(10)],
		"top_companies": [serializable(d) for d in db["fe_companies"].find(
			{},
			{"name": 1, "org_type": 1, "n_product_releases": 1, "n_ai_releases": 1,
			 "last_product_release": 1},
		).sort([("n_product_releases", DESCENDING), ("name_norm", ASCENDING)]).limit(10)],
	}


# --- CSV --------------------------------------------------------------------
# One row per release / per company, whatever the page size on screen. Both
# exports carry the served model versions so a downloaded slice can be cited
# and reproduced.

RELEASE_CSV_COLUMNS = [
	"release_id", "product", "what_it_is", "full_text_url", "published_at",
	"dateline_city", "dateline_region", "launch_confidence", "is_ai", "ai_confidence",
	"launch_model_version", "ai_model_version", "company_id", "users", "n_needs",
	"need_1", "need_1_cluster", "need_2", "need_2_cluster", "need_3", "need_3_cluster",
	"needs_version", "language", "headline_en", "also_in",
]

COMPANY_CSV_COLUMNS = [
	"company_id", "name", "prn_url", "domain", "org_type", "org_type_confidence",
	"is_public", "is_public_confidence", "is_public_method", "ticker_exchange",
	"ticker_symbol", "country", "region", "hq_city", "founded_year", "employees",
	"revenue", "revenue_unit", "revenue_year", "sic", "sic_desc", "legal_form",
	"wikidata_id", "cik", "lei", "ror_id", "ein", "parent_name", "n_press_releases",
	"n_product_releases", "n_ai_releases", "first_product_release",
	"last_product_release", "about",
]


def _cell(value):
	"""Empty is empty, not the string `None`. Booleans go out as true/false so a
	spreadsheet and a dataframe read them the same way."""
	if value is None:
		return ""
	if isinstance(value, bool):
		return "true" if value else "false"
	if isinstance(value, datetime):
		return serializable(value)
	return value


def release_csv_row(doc, versions, clusters):
	"""`clusters` maps (need-map row, need position) to the need's cluster name.
	`n_needs` is empty for a release with no extraction, 0 when the extraction
	found no launch; a cluster is empty for a release not on the need map. `also_in`
	lists the languages of the release's translations."""
	need = doc.get("need") or {}
	needs = need.get("needs") or []
	return [_cell(v) for v in (
		doc["_id"], need.get("product"), need.get("what_it_is"), doc.get("url"),
		doc.get("published_at"), (doc.get("dateline") or {}).get("city"),
		(doc.get("dateline") or {}).get("region"), doc.get("confidence"),
		doc.get("is_ai"), doc.get("ai_confidence"),
		versions.get("launch"), versions.get("ai"), doc.get("company_id"),
		need.get("users"), len(needs) if need else None,
		*(v for k in range(3) for v in (
			(needs[k], clusters.get((need["row"], k))) if k < len(needs) else (None, None))),
		need.get("version"), doc.get("lang"), need.get("headline_en"),
		";".join(t["lang"] or "" for t in doc.get("translations") or []),
	)]


def company_csv_row(doc, prn_base):
	ticker = doc.get("ticker") or {}
	return [_cell(v) for v in (
		doc["_id"], doc.get("name"), prn_base + doc["_id"], doc.get("domain"),
		doc.get("org_type"), doc.get("org_type_confidence"), doc.get("is_public"),
		doc.get("is_public_confidence"), doc.get("is_public_method"),
		ticker.get("exchange"), ticker.get("symbol"), doc.get("country"),
		doc.get("region"), doc.get("hq_city") or (doc.get("hq") or {}).get("city"),
		doc.get("founded_year"), doc.get("employees"), doc.get("revenue"),
		doc.get("revenue_unit"), doc.get("revenue_year"), doc.get("sic"),
		doc.get("sic_desc"), doc.get("legal_form"), doc.get("wikidata_id"),
		doc.get("cik"), doc.get("lei"), doc.get("ror_id"), doc.get("ein"),
		doc.get("parent_name"), doc.get("n_releases"), doc.get("n_product_releases"),
		doc.get("n_ai_releases"), doc.get("first_product_release"),
		doc.get("last_product_release"),
		(doc.get("about") or {}).get("text"),
	)]
