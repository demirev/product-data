"""Organisations named on US published patent applications linked to press-release senders
by exact match of normalised names -> data/match.parquet.

Inputs: data/appblxml/parties and data/appblxml/applications (appblxml.py); the
`companies` and `sender_blacklist` collections of Mongo `prn`; the positives of the newest
`launch` model run. A patent organisation is an applicant or assignee row with an orgname.
Both sides are normalised with `norm_name` of py/company.py. A sender's keys are its
`name_norm` and the normalised form of each alias; blacklisted senders are left out.

match.parquet, one row per (uploader_link, orgname):
  uploader_link, orgname
  key                 the shared normalised name
  how                 name or alias (name when both give the key)
  n_links             senders sharing the key
  n_apps              publications naming the orgname
  first_pub, last_pub publication dates
  country, state      modal non-missing values over the orgname's rows

Prints companies matched (all senders, operating companies, launchers) and their split by
n_releases, country and is_public; the share of applications naming a US organisation in
which a US organisation matched an operating company; and two kinds of ambiguity: keys
shared by several senders, and senders whose orgnames sit in several countries.

    python match.py
"""
import sys
from pathlib import Path

import pandas as pd
from pymongo import MongoClient

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "py"))
from company import norm_name

pd.set_option("display.width", 200)
pd.set_option("display.max_colwidth", 60)

db = MongoClient("mongodb://localhost:27017")["prn"]
blacklist = set(db["sender_blacklist"].distinct("_id"))
co = pd.DataFrame(db["companies"].find({}, {"name": 1, "name_norm": 1, "aliases": 1, "org_type": 1, "n_releases": 1, "country": 1, "is_public": 1, "domain": 1}))
co = co[~co._id.isin(blacklist)].rename(columns={"_id": "uploader_link"})
version = db["model_runs"].find_one({"task": "launch"}, sort=[("trained_at", -1)])["_id"]
launch = [p["article_id"] for p in db["predictions"].find({"model_version": version, "predicted_class": 1}, {"article_id": 1})]
launchers = set()
for i in range(0, len(launch), 20000):
	launchers |= {d.get("uploader_link") for d in db["articles"].find({"_id": {"$in": launch[i:i + 20000]}}, {"uploader_link": 1})}
co["launcher"] = co.uploader_link.isin(launchers)
print(len(co), "senders,", (co.org_type == "operating_company").sum(), "operating,", (co.launcher & (co.org_type == "operating_company")).sum(), "operating launchers", flush=True)

keys = pd.concat([
	pd.DataFrame({"uploader_link": co.uploader_link, "key": co.name_norm.fillna(co.name.map(norm_name)), "how": "name"}),
	co[["uploader_link", "aliases"]].explode("aliases").dropna().assign(key=lambda d: d.aliases.map(norm_name), how="alias").drop(columns="aliases"),
])
keys = keys[keys.key != ""].drop_duplicates(["uploader_link", "key"])

orgs = pd.read_parquet(HERE / "data/appblxml/parties", columns=["pub_number", "orgname", "state", "country"], filters=[("role", "in", ["applicant", "assignee"])]).dropna(subset=["orgname"])
orgs = orgs.drop_duplicates(["pub_number", "orgname", "state", "country"])
names = pd.DataFrame({"orgname": orgs.orgname.unique()})
names["key"] = names.orgname.map(norm_name)
print(len(orgs), "organisation rows,", len(names), "orgnames", flush=True)

m = names.merge(keys, on="key")
m["n_links"] = m.groupby("key").uploader_link.transform("nunique")
o = orgs[orgs.orgname.isin(m.orgname)].merge(pd.read_parquet(HERE / "data/appblxml/applications", columns=["pub_number", "pub_date"]), on="pub_number", how="left")
g = o.groupby("orgname")
agg = pd.DataFrame({"n_apps": g.pub_number.nunique(), "first_pub": g.pub_date.min(), "last_pub": g.pub_date.max()})
for col in ("country", "state"):
	agg[col] = o.groupby(["orgname", col]).size().sort_values().groupby(level=0).tail(1).reset_index(level=1)[col]
m = m.merge(agg, left_on="orgname", right_index=True)[["uploader_link", "orgname", "key", "how", "n_links", "n_apps", "first_pub", "last_pub", "country", "state"]]
m.sort_values(["uploader_link", "n_apps"], ascending=[True, False]).to_parquet(HERE / "data/match.parquet", index=False)
print(len(m), "rows ->", HERE / "data/match.parquet")

print("\n== companies matched ==")
co["matched"] = co.uploader_link.isin(m.uploader_link)
co["apps"] = co.uploader_link.map(m.groupby("uploader_link").n_apps.sum()).fillna(0)
op = co[co.org_type == "operating_company"].copy()
for label, d in (("all senders", co), ("operating companies", op), ("operating launchers", op[op.launcher])):
	print(f"{label:22s} {d.matched.sum():7d} / {len(d):7d} = {d.matched.mean():.1%}")
print("matched by org_type:", co[co.matched].org_type.value_counts().to_dict())
print("matched by how (operating):", m[m.uploader_link.isin(op.uploader_link)].groupby("how").uploader_link.nunique().to_dict())

op["releases"] = pd.cut(op.n_releases, [0, 1, 4, 19, 99, 499, 1e9], labels=["1", "2-4", "5-19", "20-99", "100-499", "500+"])
op["where"] = op.country.map(lambda c: "missing" if pd.isna(c) else "US" if c == "US" else "non-US")
op["public"] = op.is_public.map({True: "true", False: "false"}).fillna("unknown")
for col in ("releases", "where", "public"):
	t = pd.concat({s: d.groupby(col, observed=True).matched.agg(["sum", "size", "mean"]) for s, d in (("operating", op), ("launchers", op[op.launcher]))}, axis=1)
	print(f"\n-- by {col} --\n{t.round(3).to_string()}")
print("\nmedian applications of matched operating companies:", op[op.matched].apps.median(), " launchers:", op[op.matched & op.launcher].apps.median())

print("\n== coverage of applications naming a US organisation ==")
us = orgs[orgs.country == "US"][["pub_number", "orgname"]]
us["hit"] = us.orgname.isin(m[m.uploader_link.isin(op.uploader_link)].orgname)
us = us.groupby("pub_number").hit.any().reset_index().merge(pd.read_parquet(HERE / "data/appblxml/applications", columns=["pub_number", "pub_date"]), on="pub_number")
for label, d in (("all years", us), ("2001-2012", us[us.pub_date.dt.year <= 2012]), ("2013-", us[us.pub_date.dt.year >= 2013])):
	print(f"{label:10s} {d.hit.sum():8d} / {len(d):8d} = {d.hit.mean():.1%}")

print("\n== ambiguity ==")
shared = m[m.n_links > 1]
print("keys shared by several senders:", shared.key.nunique(), "of", m.key.nunique(), "matched keys;", shared.uploader_link.nunique(), "senders;", f"{shared.drop_duplicates('orgname').n_apps.sum() / m.drop_duplicates('orgname').n_apps.sum():.1%} of matched applications")
print("shared keys whose senders all have one domain (duplicate slugs of one firm):", (shared.drop_duplicates(["key", "uploader_link"]).merge(co[["uploader_link", "domain"]]).groupby("key").domain.agg(lambda d: d.notna().all() and d.nunique() == 1)).sum())
print(shared.groupby("key").agg(links=("uploader_link", "nunique"), apps=("n_apps", "sum")).sort_values("apps", ascending=False).head(15).to_string())
c = m.dropna(subset=["country"]).groupby("uploader_link").agg(countries=("country", "nunique"), orgnames=("orgname", "nunique"), apps=("n_apps", "sum"))
print(f"\nsenders whose orgnames sit in several countries: {(c.countries > 1).sum()} of {len(c)}")
print(c[c.countries > 1].sort_values("orgnames", ascending=False).head(10).join(co.set_index("uploader_link").name).to_string())
print("\nsenders by number of distinct orgnames:", m.groupby("uploader_link").orgname.nunique().value_counts().sort_index().head(8).to_dict())
