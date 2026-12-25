"""R90b (LOG 2026-12-24 later): `csearch ask` on lookup questions through the product path.

  uv run python experiments/2026-12-lookup/ask_eval.py run <split> [repo ...]   per question: sync the tree to its
      snapshot, index it with the shipped default (in-process), then time one cold `csearch ask` process
  uv run python experiments/2026-12-lookup/ask_eval.py export <split>           -> .work/runs/ask-k1.<split>.json for
      pool.py (config K1): each result mapped to the research unit with the same file and name, else the unit in
      that file whose line span overlaps it most (product chunks do not split out nested functions)
  uv run python experiments/2026-12-lookup/ask_eval.py time <split>             end-to-end timing and fallbacks
  RUN=k2 ... : a later product version, kept apart (<split>.k2.jsonl, config K2); rows also hold `ask`'s 100 candidates
  RUN=k3 ... : `ask` with its search agent (LOG 2026-12-25); the tree is the whole snapshot (docs and configs too)

Snapshot files are data: written and parsed, never run. Model calls: two per question (Haiku pick, Sonnet order),
through the user's `claude` login. Resumable (done ids in the jsonl).
"""

from __future__ import annotations

import json
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "2026-11-research"))
from index import Units  # noqa: E402
from lib import SNAP, WORK, git, queries, slug  # noqa: E402
from product_eval import free_memory_pct, sync  # noqa: E402

from csearch.core.config import RepoConfig  # noqa: E402
from csearch.core.engine import index_repository  # noqa: E402
from csearch.core.index.embedder import create_embedder  # noqa: E402
from csearch.ask import CANDIDATES, SEARCH_DEPTH  # noqa: E402
from csearch.core.engine import query_repository  # noqa: E402

OUT = WORK / "lookup/ask"
RUN = os.environ.get("RUN", "k1")  # k1: the first product run; k2 (LOG R90c): header vectors, 100 distinct, repo idf


FULL = RUN not in ("k1", "k2")  # k3+: the agent reads every file, as in a user's repo


def full_manifest(repo: str, commit: str) -> list:
    """Every regular blob of the commit as (path, sha, None); sync drops the >1 MB ones the clone skipped."""
    out = []
    for row in git(repo, "ls-tree", "-r", "-z", commit).split(b"\0"):
        if row:
            meta, path = row.split(b"\t", 1)
            mode, kind, sha = meta.split()
            if kind == b"blob" and mode != b"120000":
                out.append((path.decode("utf-8", "replace"), sha.decode(), None))
    return out


def out_file(split: str) -> Path:
    return OUT / (f"{split}.jsonl" if RUN == "k1" else f"{split}.{RUN}.jsonl")


CLI = Path(__file__).resolve().parents[2] / ".venv/bin/csearch"


def run(split: str, repos: list[str]) -> None:
    qs, out = queries(split), out_file(split)
    OUT.mkdir(parents=True, exist_ok=True)
    done = {json.loads(x)["id"] for x in out.read_text().splitlines()} if out.exists() else set()
    emb = create_embedder("local")
    for repo in repos or sorted({q["repo"] for q in qs}):
        todo = sorted((q for q in qs if q["repo"] == repo and q["id"] not in done), key=lambda q: q["created"])
        if not todo:
            continue
        if (free := free_memory_pct()) < int(os.environ.get("MINFREE", 25)):
            print(f"STOP: free memory {free}% before {repo}", file=sys.stderr)
            sys.exit(3)
        tree, state = OUT / f"{slug(repo)}", OUT / f"{slug(repo)}.state.json"
        tree.mkdir(exist_ok=True)
        have = json.loads(state.read_text()) if state.exists() else {}
        for q in todo:
            manifest = (full_manifest(repo, q["commit"]) if FULL
                        else json.loads((SNAP / slug(repo) / f"{q['commit']}.json").read_text()))
            have = sync(repo, tree, manifest, have)
            state.write_text(json.dumps(have))
            t0 = time.time()
            index_repository(RepoConfig(repo_root=tree), emb)
            t1 = time.time()
            proc = subprocess.run([str(CLI), "ask", q["query"], "--repo", str(tree), "--json", "-v"],
                                  capture_output=True, text=True, timeout=600)
            wall = time.time() - t1
            if proc.returncode:
                raise SystemExit(f"csearch ask failed on {q['id']} (exit {proc.returncode}): {proc.stderr[-300:]}")
            results = json.loads(proc.stdout)["results"]
            # The candidate pool `ask` builds (same search, same filter), to score search and choice separately
            deep = query_repository(RepoConfig(repo_root=tree), emb, q["query"], limit=SEARCH_DEPTH).results
            pool: dict = {}
            for r in deep:
                if r.kind != "module":
                    pool.setdefault((r.file_path, r.symbol), r)
            pool = list(pool.values())
            if not any("ai_pick" in r["matched_via"] for r in results) or "search agent failed" in proc.stderr:
                # a fallback means Claude was unavailable (usage limit): not a measurement of `ask`; rerun resumes
                raise SystemExit(f"STOP: {q['id']} fell back: {proc.stderr[-300:]}")
            row = {"id": q["id"], "repo": repo, "index_s": round(t1 - t0, 1), "wall_s": round(wall, 2),
                   "ai": any("ai_pick" in r["matched_via"] for r in results),
                   "agent_timeout": "search agent took over" in proc.stderr,
                   "log": [x for x in proc.stderr.splitlines() if "csearch ask" in x][-3:],
                   "results": [[r["file_path"], r["start_line"], r["end_line"], r["symbol"]] for r in results],
                   "pool": [[r.file_path, r.start_line, r.end_line, r.symbol] for r in pool[:CANDIDATES]]}
            with out.open("a") as f:
                f.write(json.dumps(row) + "\n")
            print(f"{q['id']} index {row['index_s']}s ask {row['wall_s']}s ai={row['ai']}", file=sys.stderr, flush=True)


def to_unit(u, rows: list[int], file: str, start: int, end: int, symbol: str) -> str:
    same = [r for r in rows if u.file[r] == file and u.kind[r] != "module"]
    if any(u.name[r] == symbol for r in same):
        return f"{file}:{symbol}"

    def overlap(r: int) -> tuple[int, int]:
        common = min(end, int(u.end[r])) - max(start, int(u.start[r])) + 1
        return common, -(int(u.end[r]) - int(u.start[r]))  # most shared lines, then the smallest unit
    best = max(same, key=overlap, default=None)
    return f"{file}:{u.name[best]}" if best is not None and overlap(best)[0] > 0 else f"{file}:{symbol}"


def export(split: str) -> None:
    rows = [json.loads(x) for x in out_file(split).read_text().splitlines()]
    qs, out = {q["id"]: q for q in queries(split)}, []
    for row in rows:
        q = qs[row["id"]]
        u = Units.load(q["repo"])
        snap = u.rows(q["commit"]).tolist()
        out.append({"id": row["id"], "top": [to_unit(u, snap, *r) for r in row["results"]]})
    (WORK / "runs" / f"ask-{RUN}.{split}.json").write_text(json.dumps(out))
    print(f"ask-{RUN}.{split}: {len(out)} of {len(qs)} questions", file=sys.stderr)


def timing(split: str) -> None:
    rows = [json.loads(x) for x in out_file(split).read_text().splitlines()]
    w = sorted(r["wall_s"] for r in rows)
    print(f"{split}: n={len(rows)} median {statistics.median(w):.2f} s, p90 {w[int(0.9 * (len(w) - 1))]:.2f} s, "
          f"fallbacks {sum(not r['ai'] for r in rows)}")


def coverage(split: str, ids: list[str]) -> None:
    """Rank of the first accepted unit in the product's 100 candidates (as `ask` builds its pool) vs research F2's."""
    import pool
    from run import Repo, parse, rank
    qs, done, emb = {q["id"]: q for q in queries(split)}, pool.judged(), create_embedder("local")
    cfg = parse("model=granite-r2-small fuse=rrf w=1 prior=1")
    for qid in ids or list(qs):
        q = qs[qid]
        ok = pool.gold_units(q) | {u for (i, u), v in done.items() if i == qid and v}
        tree, state = OUT / f"{slug(q['repo'])}", OUT / f"{slug(q['repo'])}.state.json"
        have = json.loads(state.read_text()) if state.exists() else {}
        have = sync(q["repo"], tree, json.loads((SNAP / slug(q["repo"]) / f"{q['commit']}.json").read_text()), have)
        state.write_text(json.dumps(have))
        index_repository(RepoConfig(repo_root=tree), emb)
        found = query_repository(RepoConfig(repo_root=tree), emb, q["query"], limit=100).results
        u = Units.load(q["repo"])
        snap = u.rows(q["commit"]).tolist()
        prod = list(dict.fromkeys(to_unit(u, snap, r.file_path, r.start_line, r.end_line, r.symbol)
                                  for r in found if r.kind != "module"))
        repo = Repo(q["repo"])
        res = [f"{u.file[r]}:{u.name[r]}" for r in rank(repo, q, cfg, k=100)]
        first = lambda xs: next((i + 1 for i, x in enumerate(xs) if x in ok), None)  # noqa: E731
        print(json.dumps({"id": qid, "product": first(prod), "research": first(res), "pool": len(prod),
                          "overlap": len(set(prod) & set(res))}), flush=True)


if __name__ == "__main__":
    cmd, split = sys.argv[1], sys.argv[2]
    {"run": lambda: run(split, sys.argv[3:]), "export": lambda: export(split), "time": lambda: timing(split),
     "cov": lambda: coverage(split, sys.argv[3:])}[cmd]()
