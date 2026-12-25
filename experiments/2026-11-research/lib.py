"""Shared paths and helpers for the research benchmark. Not product code; no torch or tree-sitter imports here."""

from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE / ".work"
REPOS = WORK / "repos"
BENCH = WORK / "bench/queries.jsonl"
TRAIN = WORK / "bench/train.jsonl"  # reranker training pairs from repos that are never in the benchmark
HOLD = WORK / "bench/holdout.jsonl"  # split "hold": new repos, built after the configs were frozen (2026-11-27)
HOLD2 = WORK / "bench/holdout2.jsonl"  # split "hold2": 8 more new repos, built 2026-11-29 to confirm focus excerpts
HOLD3 = WORK / "bench/holdout3.jsonl"  # split "hold3": 8 more new repos (2026-11-29, day), confirms the next round
LOOKUP = WORK / "bench/lookup.jsonl"  # splits "ldev"/"ltest": real "where is X" questions (2026-12-lookup)
LOOKUP_FRESH = WORK / "bench/lookup_fresh.jsonl"  # split "lfresh": new repos, one-shot lookup confirmation (12-06)
LOOKUP_CTX = WORK / "bench/lookup_ctx.jsonl"  # splits "ldevc"/"lfreshc": same questions, title + question body
LOOKUP_HELD = WORK / "bench/lookup_held.jsonl"  # split "lheld": R90 held-out set 3 (2026-12-21)
LOOKUP_HELD_CTX = WORK / "bench/lookup_held_ctx.jsonl"  # split "lheldc": lheld with the question body
LOOKUP_SET4 = WORK / "bench/lookup_set4.jsonl"  # split "lset4": R90b held-out set 4 (2026-12-24)
LOOKUP_SET4_CTX = WORK / "bench/lookup_set4_ctx.jsonl"  # split "lset4c": lset4 with the question body
LOOKUP_SET5 = WORK / "bench/lookup_set5.jsonl"  # split "lset5": held-out set 5 (LOG 2026-12-25)
LOOKUP_SET5_CTX = WORK / "bench/lookup_set5_ctx.jsonl"  # split "lset5c": lset5 with the question body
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


LEAN_SYSTEM = "You are a precise assistant for code search. Follow the requested output format exactly."


LOCAL_URL = os.environ.get("LOCAL_LLM_URL", "http://127.0.0.1:8089/v1/chat/completions")


def local_llm(prompt: str, model: str) -> tuple[dict, float]:
    """model "local:<served id>": an OpenAI-compatible server on this machine (e.g. `mlx_lm.server`), offline and free.
    Greedy decoding; thinking disabled where the chat template supports it, and any <think> block stripped."""
    # Small local models can ignore length instructions and run to the cap; 512 tokens bounds latency per call.
    body = {"model": model.split(":", 1)[1], "messages": [{"role": "user", "content": prompt}], "temperature": 0,
            "max_tokens": int(os.environ.get("LOCAL_MAX_TOKENS", 512)), "chat_template_kwargs": {"enable_thinking": False}}
    req = urllib.request.Request(LOCAL_URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
    t0 = time.monotonic()
    with urllib.request.urlopen(req, timeout=900) as r:  # localhost only (LOCAL_URL)
        out = json.load(r)
    text = re.sub(r"<think>.*?</think>", "", out["choices"][0]["message"]["content"] or "", flags=re.S).strip()
    return {"result": text, "total_cost_usd": 0.0, "usage": out.get("usage")}, time.monotonic() - t0


def claude(prompt: str, model: str, lean: bool = False) -> tuple[dict, float]:
    """One tool-free `claude -p` call -> (CLI JSON envelope, wall seconds). CLI and quota errors raise RuntimeError.
    lean: a short system prompt and no user settings, plugins, hooks, MCP servers or skills (~1k instead of ~21k
    fixed input tokens per call; same subscription login). model "local:..." goes to `local_llm` instead.
    model "haiku@low": the CLI's --effort level after the @ (2026-12-19)."""
    if model.startswith("local:"):
        return local_llm(prompt, model)
    model, _, effort = model.partition("@")
    flags = (["--system-prompt", LEAN_SYSTEM, "--setting-sources", "", "--strict-mcp-config",
              "--disable-slash-commands"] if lean else ["--setting-sources", "user"])
    t0 = time.monotonic()
    out = subprocess.run(["claude", "-p", "--model", model, *(["--effort", effort] if effort else []), "--tools", "",
                          "--no-session-persistence",
                          "--output-format", "json", *flags], input=prompt, capture_output=True, text=True,
                         timeout=600)
    wall = time.monotonic() - t0
    try:
        env = json.loads(out.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Claude returned no JSON (exit {out.returncode}): {(out.stderr or out.stdout)[-200:]}") from exc
    if out.returncode or env.get("is_error"):  # e.g. a usage limit: must never be cached as an answer
        raise RuntimeError(f"Claude failed (exit {out.returncode}): {str(env.get('result') or out.stderr)[:200]}")
    return env, wall


def queries(split: str | None = None, sets: tuple[str, ...] | None = None, file: Path = BENCH) -> list[dict]:
    file = {"hold": HOLD, "hold2": HOLD2, "hold3": HOLD3, "ldev": LOOKUP, "ltest": LOOKUP, "lfresh": LOOKUP_FRESH,
            "ldevc": LOOKUP_CTX, "lfreshc": LOOKUP_CTX, "lheld": LOOKUP_HELD,
            "lheldc": LOOKUP_HELD_CTX, "lset4": LOOKUP_SET4,
            "lset4c": LOOKUP_SET4_CTX, "lset5": LOOKUP_SET5, "lset5c": LOOKUP_SET5_CTX}.get(split, file) if file == BENCH else file
    rows = [json.loads(line) for line in file.read_text().splitlines()] if file.exists() else []
    return [r for r in rows if (split is None or r["split"] == split) and (sets is None or r["set"] in sets)]


def lookup_all() -> list[dict]:
    """Every lookup question in every split and variant (indexing commits, embedding queries)."""
    return (queries(file=LOOKUP) + queries(file=LOOKUP_FRESH) + queries(file=LOOKUP_CTX) + queries(file=LOOKUP_HELD)
            + queries(file=LOOKUP_HELD_CTX) + queries(file=LOOKUP_SET4) + queries(file=LOOKUP_SET4_CTX)
            + queries(file=LOOKUP_SET5) + queries(file=LOOKUP_SET5_CTX))


def chunk_db(repo: str) -> sqlite3.Connection:
    db = sqlite3.connect(CHUNKS / f"{slug(repo)}.sqlite")
    db.execute("CREATE TABLE IF NOT EXISTS blobs (sha TEXT, lang TEXT, chunks TEXT, PRIMARY KEY (sha, lang))")
    return db


def snapshot(repo: str, commit: str) -> list[list[str]]:
    """[[path, blob sha, language], ...] of the indexable source files at a commit (written by build.py)."""
    return json.loads((SNAP / slug(repo) / f"{commit}.json").read_text())
