# Experiment: find near-duplicate functions (same job, maybe different names) in the user's repos. Read-only. Not product code.
# Two stages in separate processes (tree-sitter + torch-MPS in one process segfaults):
#   STAGE=chunk  -> dupes/<repo>.funcs.json      STAGE=embed -> dupes/<repo>.json + printed top pairs
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path("/Users/bwu/Repositories")
REPOS = sys.argv[1:] or ["apptrack", "cue", "BuzzBoard", "site"]
OUT = Path(__file__).parent / "dupes"
OUT.mkdir(exist_ok=True)
SKIP = re.compile(r"(^|/)(tests?|__tests__|migrations|fixtures|vendor)/|\.(test|spec)\.[jt]sx?$|(^|/)test_[^/]*\.py$")
STAGE = os.environ.get("STAGE", "chunk")


def chunk_stage():
    from csearch.core.chunker.base import chunk_file
    from csearch.core.walk import RepoWalker

    for repo in REPOS:
        root = ROOT / repo
        funcs = []
        for path in RepoWalker(root).iter_source_files():
            rel = path.relative_to(root).as_posix()
            if SKIP.search(rel):
                continue
            try:
                chunks = chunk_file(path)
            except Exception as exc:  # noqa: BLE001 - experiment: skip unparsable files
                print(f"skip {rel}: {exc}", file=sys.stderr)
                continue
            for c in chunks:
                short = c.name.rsplit(".", 1)[-1]
                if c.kind not in ("function", "method") or c.end_line - c.start_line + 1 < 5:
                    continue
                if short.startswith("__") or short.startswith("test"):
                    continue
                funcs.append({"file": rel, "start": c.start_line, "end": c.end_line, "name": c.name, "text": c.text})
        (OUT / f"{repo}.funcs.json").write_text(json.dumps(funcs))
        print(f"{repo}: {len(funcs)} functions", flush=True)


def embed_stage():
    import numpy as np
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer("Qwen/Qwen3-Embedding-0.6B", device="mps")
    model.max_seq_length = 1024  # shortcut: truncate very long functions
    for repo in REPOS:
        funcs = json.loads((OUT / f"{repo}.funcs.json").read_text())
        emb = model.encode([f["text"] for f in funcs], batch_size=8, normalize_embeddings=True)
        sim = emb @ emb.T
        pairs = []
        for i in range(len(funcs)):
            for j in range(i + 1, len(funcs)):
                a, b = funcs[i], funcs[j]
                if a["file"] == b["file"] and a["start"] <= b["end"] and b["start"] <= a["end"]:
                    continue  # nested / overlapping spans
                if a["file"] == b["file"] and a["name"] == b["name"]:
                    continue  # overloads
                pairs.append((float(sim[i, j]), i, j))
        pairs.sort(reverse=True)
        top = [{"sim": round(s, 3), "a": funcs[i], "b": funcs[j]} for s, i, j in pairs[:200]]
        (OUT / f"{repo}.json").write_text(json.dumps(top, indent=1))
        counts = {t: sum(s >= t for s, _, _ in pairs) for t in (0.95, 0.9, 0.85, 0.8)}
        print(f"{repo}: {len(funcs)} functions, pairs >= {counts}", flush=True)
        for p in top[:15]:
            a, b = p["a"], p["b"]
            print(f"  {p['sim']:.3f}  {a['file']}:{a['start']} {a['name']}  <->  {b['file']}:{b['start']} {b['name']}", flush=True)


chunk_stage() if STAGE == "chunk" else embed_stage()
