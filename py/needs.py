"""LLM extraction of each product release's product, users, description and needs -> `release_needs`.

A product release is a positive of the newest `launch` run that is scraped, dated and from a
sender not blacklisted. It is due when `release_needs` has no document for it. A document,
keyed by article id:

  prompt, model   prompt version (first 8 hex digits of the instructions' SHA-256) and model
  at, usage       when the response was made, and its token counts
  batch           the Batch API batch, for a release extracted through one
  lang            ISO 639-1 code: "en" under the English prompt, otherwise the model's answer
  output          {product, users, what_it_is, needs}, plus language and headline_en under
                  the multilingual prompt
  error           in place of output, for a request that failed for good (400, incomplete
                  response, output that is not JSON); delete the document to retry it

A release is English by the rule of analysis/03-tech-waves/wave_terms.py, which also sets
the explorer's `english` flag. English releases are sent the codebook of
analysis/07-need-space (prompt 8a7e67b1) with their text prepared as in its extract.py.
Other releases are sent the codebook plus ADDENDUM, and their text is also cut at the
localized SOURCE and About lines.

Each output is appended to data/needs/<prompt>/<MODEL>_r1.jsonl, in the row format of the
07-need-space run files, before it is inserted into `release_needs`. An interrupted run can
leave a release in that file twice; readers take the first line per id.

Batch mode collects every finished batch, cancels any batch whose count of finished
requests has not moved for STALL, and with --submit sends every due release not in a
running batch, CHUNK requests per batch. The requests of a cancelled, expired or failed
batch that got no response are due again. State is data/needs/batch/state.json, with each
batch's request and output files beside it; a batch whose id did not reach the state is
found again on OpenAI by its metadata. Every mode can be interrupted and rerun.

    python py/needs.py --import FILE ...                 # load run files, first line per id
    python py/needs.py [ID ...]                          # extract now, one call each (default: all due)
    python py/needs.py --batch [--submit] [--chunk N]    # Batch API
"""
import fcntl
import hashlib
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import openai
from openai import OpenAI
from pymongo import ASCENDING, DESCENDING, UpdateOne

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from db import get_db

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analysis" / "03-tech-waves"))
from wave_terms import match  # noqa: E402

MODEL, EN, MAX_WORDS, WORKERS = "gpt-6-luna", "8a7e67b1", 1200, 8
CHUNK = int(sys.argv[sys.argv.index("--chunk") + 1]) if "--chunk" in sys.argv else 5000
STALL = timedelta(hours=2)
FINISHED = {"completed", "expired", "cancelled", "failed"}
DATA = ROOT / "data" / "needs"
B = DATA / "batch"
JOB = "release-needs"

ADDENDUM = """The release may be written in a language other than English. Read it in that language
and write every field in English as described above, with one exception: give `product` as
the name the release prints, or, if the product has no name, as a short description in
English. Two more fields:

- `language`: the ISO 639-1 code, in lower case, of the language the release is written in.
- `headline_en`: the release's headline, translated faithfully into English."""

FIELDS = {
	"product": {"type": "string"},
	"users": {"type": "string"},
	"what_it_is": {"type": "string"},
	"needs": {"type": "array", "items": {"type": "string"}},
}
codebook = (ROOT / "analysis" / "07-need-space" / "codebook.md").read_text().split("\n---\n", 1)[1].strip()
# Keyed by the English flag.
PROMPTS = {}
for english, instructions, fields in (
		(True, codebook, FIELDS),
		(False, codebook + "\n\n" + ADDENDUM, {"language": {"type": "string"}, "headline_en": {"type": "string"}, **FIELDS})):
	PROMPTS[english] = {
		"version": hashlib.sha256(instructions.encode()).hexdigest()[:8],
		"instructions": instructions,
		"format": {"type": "json_schema", "name": "needs", "strict": True, "schema": {
			"type": "object", "additionalProperties": False, "required": list(fields), "properties": fields}},
	}
if PROMPTS[True]["version"] != EN:
	sys.exit(f"codebook.md is no longer prompt version {EN}")


def release_text(d, english):
	"""Header and body, the body cut at the SOURCE line and at an About paragraph in its
	last two thirds, capped at MAX_WORDS words."""
	source, about = (r"\n\s*SOURCE ", r"\n\s*About [A-Z0-9]") if english else (
		r"\n\s*(?:SOURCE|FUENTE|FONTE) ",
		r"\n\s*(?:About |Acerca de |À propos d(?:e |')|Sobre (?:[ao] )?|Über |Informazioni su "
		r"|O (?:firmie|společnosti|spoločnosti) )[A-Z0-9À-Ý]")
	body = re.split(source, d.get("body") or "")[0]
	cut = [m.start() for m in re.finditer(about, body) if m.start() > len(body) / 3]
	body = body[:cut[0]] if cut else body
	return (d.get("header") or "").strip() + "\n\n" + " ".join(body.split()[:MAX_WORDS])


def due(ids=None, skip=()):
	"""Due releases, restricted to `ids` when given and leaving out `skip`, as (id, english, text)."""
	db = get_db()
	version = db["model_runs"].find_one({"task": "launch"}, sort=[("trained_at", DESCENDING)])["_id"]
	query = {"model_version": version, "predicted_class": 1}
	if ids:
		query["article_id"] = {"$in": ids}
	todo = {p["article_id"] for p in db["predictions"].find(query, {"article_id": 1, "_id": 0})}
	todo -= {d["_id"] for d in db["release_needs"].find({}, {"_id": 1})}
	todo = sorted(todo - set(skip))
	blocked = db["sender_blacklist"].distinct("_id")
	out = []
	for k in range(0, len(todo), 5000):
		for d in db["articles"].find(
				{"_id": {"$in": todo[k:k + 5000]}, "status": "scraped", "published_at": {"$type": "date"},
					"uploader_link": {"$nin": blocked}},
				{"header": 1, "body": 1}):
			english = match({"header": d.get("header"), "lede": (d.get("body") or "")[:1001]})[1]
			out.append((d["_id"], english, release_text(d, english)))
	return out


def save(rows, archive=True):
	"""Append the rows with an output to their prompt's run file, unless not `archive`, then
	insert every row into `release_needs` that has no document for its release yet."""
	if archive:
		for prompt in {r["prompt"] for r in rows if "output" in r}:
			(DATA / prompt).mkdir(parents=True, exist_ok=True)
			with open(DATA / prompt / f"{MODEL}_r1.jsonl", "a") as f:
				f.writelines(json.dumps(r) + "\n" for r in rows if r["prompt"] == prompt and "output" in r)
	ops = [UpdateOne({"_id": r["id"]}, {"$setOnInsert": {
		**{k: r[k] for k in ("prompt", "model", "usage", "batch", "output", "error") if k in r},
		"at": datetime.fromisoformat(r["at"]) if r.get("at") else None,
		"lang": "en" if r["prompt"] == EN else (r.get("output") or {}).get("language", "").strip().lower().split("-")[0] or None,
	}}, upsert=True) for r in rows]
	if ops:
		get_db()["release_needs"].bulk_write(ops, ordered=False)


DATA.mkdir(parents=True, exist_ok=True)
lock = open(DATA / "lock", "w")
try:
	fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
	sys.exit("another needs.py run is going")
db = get_db()
db["release_needs"].create_index([("at", ASCENDING)])

if "--import" in sys.argv:
	for path in sys.argv[sys.argv.index("--import") + 1:]:
		rows, n = [], 0
		for line in open(path):
			# The last line of a file still being written can be incomplete.
			if line.endswith("\n"):
				rows.append(json.loads(line))
			if len(rows) == 2000:
				save(rows, archive=False)
				n, rows = n + len(rows), []
		save(rows, archive=False)
		print(path, n + len(rows), "rows read", flush=True)
	print(db["release_needs"].count_documents({}), "documents in release_needs")
	sys.exit()

key = os.environ.get("OPENAI_API_KEY") or next(
	line.split("=", 1)[1].strip().strip("'\"") for line in open(ROOT / ".env") if line.startswith("OPENAI_API_KEY="))
client = OpenAI(api_key=key, max_retries=8, timeout=600)
now = datetime.now(timezone.utc)

if "--batch" not in sys.argv:
	todo = due(sys.argv[1:] or None)
	print(len(todo), "due", flush=True)

	def call(t):
		i, english, text = t
		p = PROMPTS[english]
		row = {"id": i, "model": MODEL, "prompt": p["version"]}
		try:
			resp = client.responses.create(model=MODEL, instructions=p["instructions"], input=text, text={"format": p["format"]})
			return {**row, "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "usage": resp.usage.model_dump(),
				"text": text, "output": json.loads(resp.output_text)}
		except (openai.BadRequestError, json.JSONDecodeError) as e:
			return {**row, "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "error": repr(e)}
		except openai.APIError as e:
			print(i, "skipped:", repr(e), flush=True)

	with ThreadPoolExecutor(WORKERS) as pool:
		for c in range(0, len(todo), 64):
			rows = [r for r in pool.map(call, todo[c:c + 64]) if r]
			save(rows)
			print(f"{c + len(rows)} of {len(todo)}, {sum('error' in r for r in rows)} errors in this chunk", flush=True)
			if not rows:
				sys.exit("no responses in a whole chunk; stopping")
	sys.exit()

B.mkdir(parents=True, exist_ok=True)
state = json.loads((B / "state.json").read_text()) if (B / "state.json").exists() else {}


def dump():
	(B / "state.tmp").write_text(json.dumps(state, indent=1))
	(B / "state.tmp").replace(B / "state.json")


# Batches created before their id reached state.json. The list runs newest first.
for b in client.batches.list(limit=100):
	if datetime.fromtimestamp(b.created_at, timezone.utc) < now - timedelta(days=3):
		break
	m = b.metadata or {}
	if m.get("job") == JOB and m.get("chunk") in state and "batch" not in state[m["chunk"]] and b.status not in ("failed", "cancelled", "expired"):
		state[m["chunk"]].update(batch=b.id, progress=None, moved=now.isoformat())
		print("recovered", m["chunk"], b.id, flush=True)
dump()

have = {d["_id"] for d in db["release_needs"].find({}, {"_id": 1})}
for name, s in sorted(state.items()):
	if s["collected"] or "batch" not in s:
		continue
	b = client.batches.retrieve(s["batch"])
	rc = b.request_counts
	print(name, b.id, b.status, f"{rc.completed} done, {rc.failed} failed of {rc.total}" if rc else "", flush=True)
	if b.status not in FINISHED:
		if rc and rc.completed + rc.failed != s.get("progress"):
			s.update(progress=rc.completed + rc.failed, moved=now.isoformat())
			dump()
		elif b.status != "cancelling" and now - datetime.fromisoformat(s["moved"]) > STALL:
			client.batches.cancel(b.id)
			print("  cancelling: no progress since", s["moved"], flush=True)
		continue
	for kind, fid in (("out", b.output_file_id), ("err", b.error_file_id)):
		if fid:
			client.files.content(fid).write_to_file(B / f"{name}_{kind}.jsonl")
	if b.errors:
		print(" ", [f"{e.code}: {e.message}" for e in b.errors.data], flush=True)
	text = {r["custom_id"]: r["body"]["input"] for r in map(json.loads, open(B / f"{name}.jsonl"))}
	rows = []
	for kind in ("out", "err"):
		for r in map(json.loads, open(B / f"{name}_{kind}.jsonl")) if (B / f"{name}_{kind}.jsonl").exists() else []:
			i, resp = r["custom_id"], r.get("response") or {}
			if i in have:
				continue
			body = resp.get("body") or {}
			row = {"id": i, "model": MODEL, "prompt": s["prompt"], "batch": b.id}
			error = None
			try:
				if resp.get("status_code") != 200:
					raise LookupError(f"status {resp.get('status_code')}: {r.get('error') or body.get('error')}")
				if body.get("status") != "completed":
					raise ValueError(f"response {body.get('status')}: {body.get('incomplete_details')}")
				output = json.loads("".join(c["text"] for o in body["output"] if o["type"] == "message"
					for c in o["content"] if c["type"] == "output_text"))
			except LookupError as e:
				# Anything but a 400 is the service's failure, so the release stays due.
				if resp.get("status_code") != 400:
					continue
				error = e
			except (ValueError, KeyError) as e:
				error = e
			if error is None:
				rows.append({**row, "at": datetime.fromtimestamp(body["created_at"], timezone.utc).isoformat(timespec="seconds"),
					"usage": body["usage"], "text": text[i], "output": output})
			else:
				rows.append({**row, "at": now.isoformat(timespec="seconds"), "error": repr(error)})
			have.add(i)
	save(rows)
	s["collected"] = True
	dump()
	print(f"  collected: {sum('output' in r for r in rows)} rows, {sum('error' in r for r in rows)} errors, "
		f"{len(set(text) - have)} due again", flush=True)

running = {r["custom_id"] for name, s in state.items() if not s["collected"] for r in map(json.loads, open(B / f"{name}.jsonl"))}
todo = due(skip=running)
print(f"{len(running)} in running batches; {len(todo)} due ({sum(not t[1] for t in todo)} non-English)", flush=True)
if "--submit" not in sys.argv:
	sys.exit()

for english in (True, False):
	part, p = [t for t in todo if t[1] == english], PROMPTS[english]
	for c in range(0, len(part), CHUNK):
		name = f"{p['version']}_{len(state):03d}"
		with open(B / f"{name}.jsonl", "w") as f:
			for i, _, text in part[c:c + CHUNK]:
				f.write(json.dumps({"custom_id": i, "method": "POST", "url": "/v1/responses", "body": {
					"model": MODEL, "instructions": p["instructions"], "input": text, "text": {"format": p["format"]}}}) + "\n")
		state[name] = {"collected": False, "prompt": p["version"]}
		dump()

for name, s in sorted(state.items()):
	if s["collected"] or "batch" in s:
		continue
	if "file" not in s:
		s["file"] = client.files.create(file=open(B / f"{name}.jsonl", "rb"), purpose="batch").id
		dump()
	s.update(batch=client.batches.create(input_file_id=s["file"], endpoint="/v1/responses", completion_window="24h",
		metadata={"job": JOB, "chunk": name}).id, progress=None, moved=now.isoformat())
	dump()
	print("submitted", name, s["batch"], flush=True)
