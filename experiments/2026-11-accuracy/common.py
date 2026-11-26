"""Shared helpers for retrieval-accuracy experiments. Not product code.

Stages run in separate processes (tree-sitter and torch in one process have segfaulted before):
  chunk.py  -> CACHE/<repo>.chunks.json
  embed.py  -> CACHE/<repo>.<model>.<template>.npy  and CACHE/<suite>.<model>.q.npy
  rerank.py -> CACHE/<suite>.<reranker>.rr.json
  evaluate.py combines them.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "evals"))
import run_eval  # noqa: E402

CACHE = Path(__file__).resolve().parent / ".work/cache"  # gitignored; shared by every agent session
CACHE.mkdir(parents=True, exist_ok=True)
SUITE_DIRS = {
    "dev": ROOT / "evals/labeled_queries",
    "heldout": CACHE.parent / "suites/heldout",
    "semble": CACHE.parent / "suites/semble",
}


def suites(*names: str):
    out = []
    for name in names or ("dev",):
        out.extend(run_eval.load_suites(SUITE_DIRS[name]))
    return out


def chunks(repo: Path) -> list[dict]:
    return json.loads((CACHE / f"{repo.name}.chunks.json").read_text())


TEMPLATES = {
    "raw": lambda c: c["text"],
    "path": lambda c: f"{c['file']} :: {c['name']}\n{c['text']}",
    "doc": lambda c: f"{c['file']} :: {c['name']}\n{_doc(c)}{c['text']}",
}


def _doc(c: dict) -> str:
    """Leading comment (JS/TS) when it isn't already inside the chunk text (Python docstrings are)."""
    return f"{c['doc']}\n" if c.get("doc") and c["doc"] not in c["text"] else ""


def first_hit(ranked: list[dict], expected) -> int | None:
    for rank, c in enumerate(ranked, start=1):
        if any(c["file"] == e.file and c["start"] <= e.end_line and c["end"] >= e.start_line for e in expected):
            return rank
    return None


def file_hit(ranked: list[dict], expected) -> int | None:
    files = []
    for c in ranked:
        if c["file"] not in files:
            files.append(c["file"])
    for rank, f in enumerate(files, start=1):
        if any(f == e.file for e in expected):
            return rank
    return None


WORD = re.compile(r"[A-Za-z_$][A-Za-z0-9_$]*")
