"""Published US patent applications, front page only (USPTO product APPBLXML, March 2001 to
date) -> data/appblxml/.

Lists the product's weekly files through the USPTO Open Data Portal API, downloads each week
not yet parsed into zip/, parses it into one parquet file per table and deletes the zip. A
week reissued as <name>_r<N>.zip replaces the earlier issue, whose parquet files are
removed. Reruns download and parse only what is new. USPTO_API_KEY is read from the project's .env.

Three formats are parsed: pap v1.5/v1.6 (2001 to 2004, inventors and assignees only), and
the ICE v4.x formats with `parties` (2005 to about 2014) and `us-parties` (later).

applications/<file>.parquet, one row per publication:
  pub_number, kind, pub_date, app_number, filing_date
  appl_type      utility, plant; missing before 2005
  priority_date  earliest foreign priority or US provisional date claimed
  title, abstract
  ipc, cpc       lists of symbols such as "A01B 39/08", the main one first; CPC is empty in
                 older weeks, whose format has none
  source         the zip parsed

parties/<file>.parquet, one row per applicant, inventor or assignee:
  pub_number, role (applicant, inventor, assignee), sequence (order within the role)
  orgname, last_name, first_name, city, state, country
  app_type   applicants: applicant, applicant-inventor
  category   applicants: applicant-authority-category (assignee, obligated-assignee,
             inventor, ...); assignees: role or assignee-type code; 2001 to 2004 inventors: INV

    python appblxml.py
"""
import html.entities
import re
import time
import xml.etree.ElementTree as ET
import zipfile
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import requests

HERE = Path(__file__).resolve().parent
OUT = HERE / "data" / "appblxml"
KEY = re.search(r"^USPTO_API_KEY=(.*)$", (HERE.parent / ".env").read_text(), re.M).group(1).strip().strip("'\"")
XML_ENTITIES = {"amp", "lt", "gt", "quot", "apos"}


def parse(zip_path):
	with zipfile.ZipFile(zip_path) as z:
		txt = z.read(next(n for n in z.namelist() if n.endswith(".xml"))).decode("utf-8", errors="replace")
	apps, parties = [], []
	for doc in re.split(r"<\?xml[^>]*\?>", txt):
		if not doc.strip():
			continue
		doc = re.sub(r"<!DOCTYPE[^\[>]*(\[.*?\]\s*)?>", "", doc, count=1, flags=re.S)
		# HTML named entities to characters; unknown ones (ISO Greek &mgr;) kept as literal text
		doc = re.sub(r"&([A-Za-z][\w.-]*);", lambda m: m[0] if m[1] in XML_ENTITIES else escape(html.entities.html5.get(m[1] + ";", "&" + m[1] + ";")), doc)
		r = ET.fromstring(doc)
		if r.tag == "us-patent-application":
			b = r.find("us-bibliographic-data-application")
			pub, app = b.find("publication-reference/document-id"), b.find("application-reference")
			number = pub.findtext("doc-number")
			apps.append(dict(
				pub_number=number, kind=pub.findtext("kind"), pub_date=pub.findtext("date"),
				app_number=app.findtext("document-id/doc-number"), filing_date=app.findtext("document-id/date"), appl_type=app.get("appl-type"),
				priority_date=min(filter(None, [e.text for e in b.iterfind("priority-claims/priority-claim/date")] + [e.text for e in b.iterfind("us-related-documents/us-provisional-application/document-id/date")]), default=None),
				title=" ".join("".join(b.find("invention-title").itertext()).split()),
				abstract=" ".join("".join(r.find("abstract").itertext()).split()) if r.find("abstract") is not None else None,
				ipc=[f"{c.findtext('section')}{c.findtext('class')}{c.findtext('subclass')} {c.findtext('main-group')}/{c.findtext('subgroup')}" for c in b.iterfind("classifications-ipcr/classification-ipcr")]
					or [re.sub(r"^([A-H]\d\d[A-Z])\s*0*(\d+)", r"\1 \2", e.text.strip()) for e in b.iterfind("classification-ipc/*") if e.tag != "edition"],
				cpc=[f"{c.findtext('section')}{c.findtext('class')}{c.findtext('subclass')} {c.findtext('main-group')}/{c.findtext('subgroup')}" for c in b.iterfind("classifications-cpc//classification-cpc")]))
			# `*` is parties (v4.0 to v4.2) or us-parties (v4.3 on); assignees may lack an addressbook
			for role, path in (("applicant", "*/applicants/applicant"), ("applicant", "*/us-applicants/us-applicant"), ("inventor", "*/inventors/inventor"), ("assignee", "assignees/assignee")):
				for i, e in enumerate(b.iterfind(path)):
					a = e.find("addressbook")
					a = e if a is None else a
					parties.append(dict(
						pub_number=number, role=role, sequence=i, orgname=a.findtext("orgname"), last_name=a.findtext("last-name"), first_name=a.findtext("first-name"),
						city=a.findtext("address/city"), state=a.findtext("address/state"), country=a.findtext("address/country"),
						app_type=e.get("app-type"), category=e.get("applicant-authority-category") or a.findtext("role")))
		elif r.tag == "patent-application-publication":
			b = r.find("subdoc-bibliographic-information")
			number = b.findtext("document-id/doc-number")
			apps.append(dict(
				pub_number=number, kind=b.findtext("document-id/kind-code"), pub_date=b.findtext("document-id/document-date"),
				app_number=b.findtext("domestic-filing-data/application-number/doc-number"), filing_date=b.findtext("domestic-filing-data/filing-date"), appl_type=None,
				priority_date=min(filter(None, [e.text for e in b.iterfind("foreign-priority-data/filing-date")] + [e.text for e in b.iterfind("continuity-data/non-provisional-of-provisional/document-id/document-date")]), default=None),
				title=" ".join("".join(b.find("technical-information/title-of-invention").itertext()).split()),
				abstract=" ".join("".join(r.find("subdoc-abstract").itertext()).split()) if r.find("subdoc-abstract") is not None else None,
				ipc=[re.sub(r"^([A-H]\d\d[A-Z])\s*0*(\d+)", r"\1 \2", e.text.strip()) for e in b.iterfind("technical-information/classification-ipc/*/ipc")],
				cpc=[]))
			for role, path in (("inventor", "inventors/*"), ("assignee", "assignee")):
				for i, e in enumerate(b.iterfind(path)):
					parties.append(dict(
						pub_number=number, role=role, sequence=i, orgname=e.findtext("organization-name"), last_name=e.findtext("name/family-name"),
						first_name=" ".join(filter(None, [e.findtext("name/given-name"), e.findtext("name/middle-name")])) or None,
						city=e.findtext("residence/*/city") or e.findtext("address/city"), state=e.findtext("residence/*/state") or e.findtext("address/state"),
						country=e.findtext("residence/*/country-code") or e.findtext("address/country/country-code"),
						app_type=None, category=e.findtext("authority-applicant") or e.findtext("assignee-type")))
		else:
			raise ValueError(f"unknown root element {r.tag}")
	apps, parties = pd.DataFrame(apps).assign(source=zip_path.name), pd.DataFrame(parties)
	for c in ["pub_date", "filing_date", "priority_date"]:
		apps[c] = pd.to_datetime(apps[c], format="%Y%m%d", errors="coerce")
	for df in (apps, parties):
		for c in df.columns.difference(["sequence", "pub_date", "filing_date", "priority_date", "ipc", "cpc"]):
			df[c] = df[c].str.strip().replace("", None)
	# parties first: applications/<file>.parquet marks the week as parsed
	for name, df in (("parties", parties), ("applications", apps)):
		tmp = OUT / name / (zip_path.stem + ".tmp")
		# all-empty columns would be typed null, which breaks reading the weeks as one dataset
		t = pa.Table.from_pandas(df, preserve_index=False)
		pq.write_table(t.cast(pa.schema([pa.field(f.name, pa.list_(pa.string()) if f.name in ("ipc", "cpc") else pa.string() if pa.types.is_null(f.type) else f.type) for f in t.schema])), tmp)
		tmp.rename(OUT / name / (zip_path.stem + ".parquet"))
	zip_path.unlink()
	return zip_path.name, len(apps), len(parties)


if __name__ == "__main__":
	for d in ["zip", "applications", "parties"]:
		(OUT / d).mkdir(parents=True, exist_ok=True)
	session = requests.Session()
	session.headers["x-api-key"] = KEY
	r = session.get("https://api.uspto.gov/api/v1/datasets/products/APPBLXML", timeout=120,
		params={"fileDataFromDate": "2001-03-15", "fileDataToDate": date.today().isoformat(), "includeFiles": "true"})
	r.raise_for_status()
	files = [f for f in r.json()["bulkDataProductBag"][0]["productFileBag"]["fileDataBag"] if f["fileTypeText"] == "Data"]
	# newest issue of each week: ipab20240104_wk01_r1.zip replaces ipab20240104_wk01.zip
	latest = {}
	for f in sorted(files, key=lambda f: int(re.search(r"(?:_r(\d+))?\.zip$", f["fileName"])[1] or 0)):
		latest[re.sub(r"_r\d+\.zip$", ".zip", f["fileName"])] = f
	files = sorted(latest.values(), key=lambda f: f["fileName"])
	keep = {Path(f["fileName"]).stem for f in files}
	for p in [*(OUT / "zip").glob("*.zip"), *(OUT / "applications").glob("*.parquet"), *(OUT / "parties").glob("*.parquet")]:
		if p.stem not in keep:
			print("superseded", p.relative_to(OUT), flush=True)
			p.unlink()
	print(len(files), "weekly files", flush=True)

	with ProcessPoolExecutor(6) as pool:
		jobs = {}
		for f in files:
			zip_path = OUT / "zip" / f["fileName"]
			if (OUT / "applications" / (zip_path.stem + ".parquet")).exists():
				continue
			if not zip_path.exists() or zip_path.stat().st_size != f["fileSize"]:
				for attempt in range(5):
					try:
						r = session.get(f["fileDownloadURI"], timeout=600)
						r.raise_for_status()
						if len(r.content) != f["fileSize"]:
							raise IOError(f"got {len(r.content)} bytes, expected {f['fileSize']}")
						break
					except (requests.RequestException, IOError) as e:
						print("retry", f["fileName"], e, flush=True)
						time.sleep(30 * (attempt + 1))
				else:
					print("FAILED download", f["fileName"], flush=True)
					continue
				zip_path.with_suffix(".tmp").write_bytes(r.content)
				zip_path.with_suffix(".tmp").rename(zip_path)
			jobs[pool.submit(parse, zip_path)] = zip_path.name
		for job in as_completed(jobs):
			try:
				print("parsed %s: %d applications, %d parties" % job.result(), flush=True)
			except Exception as e:
				print("FAILED parse", jobs[job], repr(e), flush=True)
