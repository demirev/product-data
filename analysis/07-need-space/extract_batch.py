"""Pass 1 of the daily extraction through the OpenAI Batch API -> data/needs/<prompt version>/<model>_r1.jsonl.

Requests are those of `extract_daily.py` (model, prompt, schema, release text) and output
rows have its format, plus the batch id. The releases to do are those of queue.txt not yet
in the pass-1 file or errors.jsonl, split into chunks of CHUNK requests (10,000, or --chunk), one batch each.

State lives in data/needs/<prompt version>/batch/: per chunk the request file
(<chunk>.jsonl), the raw output and error files once downloaded (<chunk>_out.jsonl,
<chunk>_err.jsonl), and state.json with each chunk's uploaded file id, batch id and whether
its results are collected. Every batch carries its job and chunk name as metadata, so a
batch created just before a crash is found again on OpenAI and not submitted twice.

Each run collects every finished batch (completed, expired, cancelled or failed): it saves
the raw files, then appends one row per successful response to the pass-1 file, skipping
releases already there. A 400 response, an incomplete response or output that is not JSON
goes to errors.jsonl, as in the daily run; other failures leave the release to do. With
--submit, it then submits a batch for every release left to do that is not in a batch
still running.

    python extract_batch.py             # collect finished batches, print status
    python extract_batch.py --submit    # also submit what is left to do
    python extract_batch.py --submit --chunk 2000
"""
import fcntl
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from openai import OpenAI
from pymongo import MongoClient

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MODEL, PROMPT, MAX_WORDS = "gpt-6-luna", "8a7e67b1", 1200
CHUNK = int(sys.argv[sys.argv.index("--chunk") + 1]) if "--chunk" in sys.argv else 10000
JOB = f"needs-{PROMPT}-r1"
DONE = {"completed", "expired", "cancelled", "failed"}
SCHEMA = {
	"type": "object", "additionalProperties": False,
	"required": ["product", "users", "what_it_is", "needs"],
	"properties": {
		"product": {"type": "string"},
		"users": {"type": "string"},
		"what_it_is": {"type": "string"},
		"needs": {"type": "array", "items": {"type": "string"}},
	},
}

OUT = ROOT / "data" / "needs" / PROMPT
B = OUT / "batch"
B.mkdir(parents=True, exist_ok=True)
lock = open(OUT / "lock", "w")
try:
	fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
	sys.exit("another extraction run is going")
prompt = open(HERE / "codebook.md").read().split("\n---\n", 1)[1].strip()
if hashlib.sha256(prompt.encode()).hexdigest()[:8] != PROMPT:
	sys.exit(f"codebook.md is no longer prompt version {PROMPT}")

env = {k: v.strip().strip("'\"") for k, v in (l.strip().split("=", 1) for l in open(ROOT / ".env") if "=" in l and not l.startswith("#"))}
client = OpenAI(api_key=env["OPENAI_API_KEY"], max_retries=8, timeout=600)
state = json.loads((B / "state.json").read_text()) if (B / "state.json").exists() else {}


def save():
	(B / "state.tmp").write_text(json.dumps(state, indent=1))
	(B / "state.tmp").replace(B / "state.json")


# Batches created before their id reached state.json
for b in client.batches.list(limit=100):
	m = b.metadata or {}
	if m.get("job") == JOB and state.get(m["chunk"], {}).get("batch") != b.id and b.status not in ("failed", "cancelled"):
		state.setdefault(m["chunk"], {"collected": False})["batch"] = b.id
		print("recovered", m["chunk"], b.id, flush=True)
save()

done = {json.loads(l)["id"] for l in open(OUT / f"{MODEL}_r1.jsonl") if l.endswith("\n")}
done |= {json.loads(l)["id"] for l in open(OUT / "errors.jsonl") if json.loads(l)["pass"] == 1}
with open(OUT / f"{MODEL}_r1.jsonl", "a") as out, open(OUT / "errors.jsonl", "a") as err:
	for name, s in sorted(state.items()):
		if s["collected"] or "batch" not in s:
			continue
		b = client.batches.retrieve(s["batch"])
		rc = b.request_counts
		print(name, b.id, b.status, f"{rc.completed} done, {rc.failed} failed of {rc.total}" if rc else "", flush=True)
		if b.status not in DONE:
			continue
		for kind, fid in (("out", b.output_file_id), ("err", b.error_file_id)):
			if fid:
				client.files.content(fid).write_to_file(B / f"{name}_{kind}.jsonl")
		if b.errors:
			print(" ", [f"{e.code}: {e.message}" for e in b.errors.data], flush=True)
		text = {r["custom_id"]: r["body"]["input"] for r in map(json.loads, open(B / f"{name}.jsonl"))}
		n_ok = n_err = n_retry = 0
		for kind in ("out", "err"):
			for r in map(json.loads, open(B / f"{name}_{kind}.jsonl")) if (B / f"{name}_{kind}.jsonl").exists() else []:
				i, resp = r["custom_id"], r.get("response") or {}
				if i in done:
					continue
				body = resp.get("body") or {}
				try:
					if resp.get("status_code") != 200:
						raise LookupError(f"status {resp.get('status_code')}: {r.get('error') or body.get('error')}")
					if body.get("status") != "completed":
						raise ValueError(f"response {body.get('status')}: {body.get('incomplete_details')}")
					output = json.loads("".join(c["text"] for o in body["output"] if o["type"] == "message" for c in o["content"] if c["type"] == "output_text"))
				except LookupError as e:
					if resp.get("status_code") == 400:
						err.write(json.dumps({"id": i, "pass": 1, "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "error": repr(e)}) + "\n")
						done.add(i)
						n_err += 1
					else:
						n_retry += 1
				except (ValueError, KeyError) as e:
					err.write(json.dumps({"id": i, "pass": 1, "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "error": repr(e)}) + "\n")
					done.add(i)
					n_err += 1
				else:
					out.write(json.dumps({"id": i, "model": MODEL, "prompt": PROMPT,
						"at": datetime.fromtimestamp(body["created_at"], timezone.utc).isoformat(timespec="seconds"),
						"usage": body["usage"], "text": text[i], "output": output, "batch": b.id}) + "\n")
					done.add(i)
					n_ok += 1
		out.flush()
		err.flush()
		s["collected"] = True
		save()
		print(f"  collected: {n_ok} rows, {n_err} errors, {n_retry} left to do", flush=True)

queue = (OUT / "queue.txt").read_text().split()
running = {i for name, s in state.items() if not s["collected"] for i in (r["custom_id"] for r in map(json.loads, open(B / f"{name}.jsonl")))}
todo = [i for i in queue if i not in done and i not in running]
print(f"pass 1: {len(done & set(queue))} of {len(queue)} done, {len(running)} in running batches, {len(todo)} left to do", flush=True)
if "--submit" not in sys.argv:
	sys.exit()

db = MongoClient("mongodb://localhost:27017")["prn"]
for c in range(0, len(todo), CHUNK):
	name = f"c{len(state):03d}"
	chunk = todo[c:c + CHUNK]
	docs = {d["_id"]: d for k in range(0, len(chunk), 5000) for d in db["articles"].find({"_id": {"$in": chunk[k:k + 5000]}}, {"header": 1, "body": 1})}
	with open(B / f"{name}.jsonl", "w") as f, open(OUT / "errors.jsonl", "a") as err:
		for i in chunk:
			if i not in docs:
				err.write(json.dumps({"id": i, "pass": 1, "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "error": "LookupError('not in the database')"}) + "\n")
				continue
			d = docs[i]
			body = re.split(r"\n\s*SOURCE ", d.get("body") or "")[0]
			about = [m.start() for m in re.finditer(r"\n\s*About [A-Z0-9]", body) if m.start() > len(body) / 3]
			body = body[:about[0]] if about else body
			text = (d.get("header") or "").strip() + "\n\n" + " ".join(body.split()[:MAX_WORDS])
			f.write(json.dumps({"custom_id": i, "method": "POST", "url": "/v1/responses", "body": {
				"model": MODEL, "instructions": prompt, "input": text,
				"text": {"format": {"type": "json_schema", "name": "needs", "schema": SCHEMA, "strict": True}}}}) + "\n")
	state[name] = {"collected": False}
	save()

for name, s in sorted(state.items()):
	if s["collected"] or "batch" in s:
		continue
	if "file" not in s:
		s["file"] = client.files.create(file=open(B / f"{name}.jsonl", "rb"), purpose="batch").id
		save()
	s["batch"] = client.batches.create(input_file_id=s["file"], endpoint="/v1/responses", completion_window="24h", metadata={"job": JOB, "chunk": name}).id
	save()
	print("submitted", name, s["batch"], flush=True)
