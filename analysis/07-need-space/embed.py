"""Embed every need statement and `what_it_is` sentence in the run files -> emb/<model>.parquet (columns: text, vec).

Each text is embedded on its own and bare, with no instruction or prefix. A
Qwen3-Embedding MODEL is last-token pooled; any other MODEL (a sentence-transformers
checkpoint such as all-mpnet-base-v2, the main model) is mean pooled. Vectors are
L2-normalised and stored as float32, so cosine similarity is a dot product. Texts already
in the output file are skipped. The output is rewritten through a temporary file, copying the
old rows and appending new vectors chunk by chunk, so memory does not grow with the file. A
run file's last line is ignored if it is incomplete, as when the daily extraction is writing.

Runs on CUDA in fp16 when a GPU is visible, otherwise on CPU. MODEL is a checkpoint on the
Hugging Face hub; its revision is printed.

    python embed.py MODEL [RUN ...]    # default: the runs of the current codebook version
    python embed.py MODEL ../../data/needs/8a7e67b1/*_r*.jsonl
"""
import hashlib
import json
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import torch
import torch.nn.functional as F
from transformers import AutoModel, AutoTokenizer

HERE = Path(__file__).parent
BATCH, CHUNK = 64, 4096
SCHEMA = pa.schema([("text", pa.string()), ("vec", pa.list_(pa.float32()))])

model_id = sys.argv[1]
version = hashlib.sha256(open(HERE / "codebook.md").read().split("\n---\n", 1)[1].strip().encode()).hexdigest()[:8]
runs = [Path(p) for p in sys.argv[2:]] or sorted((HERE / "runs").glob(f"*_{version}*.jsonl"))
out = HERE / "emb" / (model_id.replace("/", "__") + ".parquet")
out.parent.mkdir(exist_ok=True)
old = set(pq.read_table(out, columns=["text"]).column("text").to_pylist()) if out.exists() else set()

outputs = [json.loads(l)["output"] for p in runs for l in open(p) if l.endswith("\n")]
texts = sorted({t for o in outputs for t in o["needs"] + [o["what_it_is"]]} - old)
print(len(texts), "new texts from", len(runs), "run files", flush=True)
if not texts:
	sys.exit()

device = "cuda" if torch.cuda.is_available() else "cpu"
qwen = "Qwen3-Embedding" in model_id
tokenizer = AutoTokenizer.from_pretrained(model_id, padding_side="left" if qwen else "right")
model = AutoModel.from_pretrained(model_id, dtype=torch.float16 if device == "cuda" else torch.float32).to(device).eval()
print(model_id, "revision", model.config._commit_hash, "on", device, flush=True)

tmp = out.with_suffix(".tmp")
with pq.ParquetWriter(tmp, SCHEMA) as w, torch.no_grad():
	if out.exists():
		for b in pq.ParquetFile(out).iter_batches(columns=["text", "vec"]):
			w.write_table(pa.Table.from_batches([b]).cast(SCHEMA))
	for c in range(0, len(texts), CHUNK):
		vecs = []
		for k in range(c, min(c + CHUNK, len(texts)), BATCH):
			batch = tokenizer(texts[k:min(k + BATCH, c + CHUNK)], padding=True, truncation=True, return_tensors="pt").to(device)
			h = model(**batch).last_hidden_state.float()
			m = batch["attention_mask"].unsqueeze(-1).float()
			# Left padding puts every text's last token in the final position.
			pooled = h[:, -1] if qwen else (h * m).sum(1) / m.sum(1)
			vecs += list(F.normalize(pooled, dim=1).cpu().numpy())
		w.write_table(pa.table({"text": texts[c:c + CHUNK], "vec": pa.array(vecs, type=SCHEMA.field("vec").type)}))
		print(c + len(vecs), "of", len(texts), flush=True)
tmp.replace(out)
print(len(old) + len(texts), "texts in", out)
