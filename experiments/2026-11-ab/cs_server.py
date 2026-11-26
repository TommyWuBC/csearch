"""Warm csearch for the A/B test: keeps Qwen3-Embedding-0.6B (fp16) loaded and serves `cs` queries on localhost.
Indexes a directory on first use (chunking in a subprocess), embedding implementation code only, with vectors cached
by text hash so another copy of the same repo re-embeds only what changed. Ranking = best measured local config.

  uv run python experiments/2026-11-ab/cs_server.py      (127.0.0.1:8765; POST {"root", "q", "k"} or {"root", "index": 1})
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np
import torch
from sentence_transformers import SentenceTransformer

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
VEC_DIR = HERE / ".work/vectors"
QUERY_PREFIX = "Instruct: Given a question about a codebase, retrieve the code that implements it\nQuery: "
# Same path rules as experiments/2026-11-accuracy/first_stage.py (copied: importing it pulls in tree-sitter).
LOW = re.compile(r"(?:^|/)(?:tests?|__tests__|spec|testing|e2e|cypress|playwright|_?examples?|docs?|docs?_src|compat|"
                 r"_compat|legacy|benchmarks?|scripts|generated|__generated__)(?:/|$)|(?:^|/)test_[^/]*\.py$|"
                 r"[^/]*_test\.py$|\.(?:test|spec)\.[jt]sx?$|(?:^|/)conftest\.py$|\.generated\.[jt]sx?$|\.d\.ts$")

model = SentenceTransformer("Qwen/Qwen3-Embedding-0.6B", device="mps", model_kwargs={"torch_dtype": torch.float16})
model.max_seq_length = 1024
lock = threading.Lock()
VEC_DIR.mkdir(parents=True, exist_ok=True)
vectors: dict[str, np.ndarray] = {}
for f in VEC_DIR.glob("*.npy"):
    vectors[f.stem] = np.load(f)
indexes: dict[str, tuple[list[dict], np.ndarray, dict]] = {}


def doc_text(c: dict) -> str:
    doc = f"{c['doc']}\n" if c.get("doc") and c["doc"] not in c["text"] else ""
    return f"{c['file']} :: {c['name']}\n{doc}{c['text']}"


def build(root: str) -> tuple[list[dict], np.ndarray, dict]:
    t0 = time.time()
    # The venv's python directly: concurrent `uv run` calls can trip over each other's environment sync.
    out = subprocess.run([str(REPO / ".venv/bin/python"), str(HERE / "chunk_dir.py"), root], cwd=REPO,
                         capture_output=True, text=True)
    if out.returncode:
        print(f"chunking failed for {root}: {out.stderr[-1500:]}", flush=True)
        out.check_returncode()
    chunks = [c for c in json.loads(out.stdout) if c["kind"] != "module" and not LOW.search(c["file"])]
    t_chunk = time.time() - t0
    texts = [doc_text(c) for c in chunks]
    keys = [hashlib.sha256(t.encode()).hexdigest()[:32] for t in texts]
    todo = sorted({k: t for k, t in zip(keys, texts) if k not in vectors}.items(), key=lambda kv: len(kv[1]))
    if todo:
        vecs = model.encode([t for _, t in todo], batch_size=8, normalize_embeddings=True)
        for (k, _), v in zip(todo, vecs):
            vectors[k] = v.astype(np.float32)
            np.save(VEC_DIR / f"{k}.npy", vectors[k])
    matrix = np.stack([vectors[k] for k in keys]) if keys else np.zeros((0, 1024), np.float32)
    stats = {"chunks": len(chunks), "embedded_now": len(todo), "chunk_s": round(t_chunk, 1),
             "total_s": round(time.time() - t0, 1)}
    return chunks, matrix, stats


def search(root: str, q: str, k: int) -> str:
    chunks, matrix, _ = indexes[root]
    qv = model.encode([QUERY_PREFIX + q], normalize_embeddings=True)[0]
    order = np.argsort(-(matrix @ qv))[:k]
    lines = []
    for n, i in enumerate(order, 1):
        c = chunks[i]
        first = c["text"].strip().splitlines()[0][:110] if c["text"].strip() else ""
        lines.append(f"{n}. {c['file']}:{c['start']}-{c['end']}  {c['kind']} {c['name']}\n     {first}")
    return "\n".join(lines) + "\n(Read just these line ranges with offset/limit; fall back to Grep if none fit.)"


class Handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:  # noqa: N802 - http.server API
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        root = str(Path(req["root"]).resolve())
        with lock:
            if root not in indexes:
                indexes[root] = build(root)
            body = json.dumps(indexes[root][2]) if req.get("index") else search(root, req["q"], int(req.get("k", 8)))
        data = body.encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args) -> None:
        pass


if __name__ == "__main__":
    print("cs server ready on 127.0.0.1:8765", flush=True)
    ThreadingHTTPServer(("127.0.0.1", 8765), Handler).serve_forever()
