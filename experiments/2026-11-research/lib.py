"""Shared paths and helpers for the research benchmark. Not product code; no torch or tree-sitter imports here."""

from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE / ".work"
REPOS = WORK / "repos"
BENCH = WORK / "bench/queries.jsonl"
TRAIN = WORK / "bench/train.jsonl"  # reranker training pairs from repos that are never in the benchmark
SNAP = WORK / "snap"
CHUNKS = WORK / "chunks"
VEC = WORK / "vec"
DESC = WORK / "desc"
CACHE = WORK / "cache"
for d in (SNAP, CHUNKS, VEC, DESC, CACHE, BENCH.parent):
    d.mkdir(parents=True, exist_ok=True)

# Same rules as experiments/2026-11-accuracy/first_stage.py.
TEST = re.compile(r"(?:^|/)(?:tests?|__tests__|spec|testing|e2e|cypress|playwright|test_utils|testutils)(?:/|$)|"
                  r"(?:^|/)test_[^/]*\.py$|[^/]*_tests?\.py$|\.(?:test|spec)\.[cm]?[jt]sx?$|(?:^|/)conftest\.py$")
OTHER = re.compile(r"(?:^|/)(?:_?examples?|docs?|docs?_src|compat|_compat|legacy|benchmarks?|asv_bench|scripts|"
                   r"fixtures?|__fixtures__|__mocks__|playground|sandbox)(?:/|$)")
GENERATED = re.compile(r"(?:^|/)(?:generated|__generated__)(?:/|$)|\.generated\.[jt]sx?$")


def path_prior(file: str) -> float:
    if TEST.search(file) or OTHER.search(file) or GENERATED.search(file):
        return 0.3
    if file.endswith(".d.ts") or Path(file).name in ("__init__.py", "index.ts", "index.js"):
        return 0.6
    return 1.0


def repo_dir(repo: str) -> Path:
    owner, name = repo.split("/")
    return REPOS / f"{owner}__{name}.git"


def slug(repo: str) -> str:
    return repo.replace("/", "__")


def git(repo: str, *args: str, data: bytes | None = None) -> bytes:
    env = {**os.environ, "GIT_NO_LAZY_FETCH": "1"}  # partial clones: never fetch skipped >1 MB blobs
    return subprocess.run(["git", "-C", str(repo_dir(repo)), *args], input=data, capture_output=True, check=True,
                          env=env).stdout


def queries(split: str | None = None, sets: tuple[str, ...] | None = None, file: Path = BENCH) -> list[dict]:
    rows = [json.loads(line) for line in file.read_text().splitlines()] if file.exists() else []
    return [r for r in rows if (split is None or r["split"] == split) and (sets is None or r["set"] in sets)]


def chunk_db(repo: str) -> sqlite3.Connection:
    db = sqlite3.connect(CHUNKS / f"{slug(repo)}.sqlite")
    db.execute("CREATE TABLE IF NOT EXISTS blobs (sha TEXT, lang TEXT, chunks TEXT, PRIMARY KEY (sha, lang))")
    return db


def snapshot(repo: str, commit: str) -> list[list[str]]:
    """[[path, blob sha, language], ...] of the indexable source files at a commit (written by build.py)."""
    return json.loads((SNAP / slug(repo) / f"{commit}.json").read_text())
