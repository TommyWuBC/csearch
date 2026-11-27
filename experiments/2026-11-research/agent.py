"""The reference: Claude Code itself (read-only Read/Grep/Glob) finds the function(s) to change, in a plain export of
the snapshot. Scored like everything else: a cited line inside a ground-truth function's span counts.

  uv run python experiments/2026-11-research/agent.py [model=sonnet] [per_set=15] [split=dev] [workers=3]
Cache: .work/cache/agent.<model>.json (resumable). Exports go to .work/a/<n> and are deleted after each run.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from lib import CACHE, WORK, git, queries

PROMPT = """Here is a request about this codebase:
<request>
{query}
</request>
Find the function(s) or method(s) that would need to change to address it. Reply with up to 5 locations as \
`path:line` (path relative to the repository root, line = where the function starts), best first, one per line, \
and nothing else."""
LOC = re.compile(r"([\w./\[\]()@+-]+\.[A-Za-z]+):(\d+)")


def sample(split: str, per_set: int) -> list[dict]:
    out = []
    for s in ("fresh", "swe", "poly"):
        qs = sorted(queries(split, (s,)), key=lambda q: hashlib.sha1(("agent:" + q["id"]).encode()).hexdigest())
        out += qs[:per_set]
    return out


def export(repo: str, commit: str, dest) -> None:
    """Write the commit's files (minus the >1 MB blobs the partial clone skipped; `git archive` refuses those)."""
    entries = []
    for row in git(repo, "ls-tree", "-r", "-z", commit).split(b"\0"):
        if row:
            meta, path = row.split(b"\t", 1)
            mode, kind, sha = meta.split()
            if kind == b"blob" and mode != b"120000":
                entries.append((path.decode("utf-8", "replace"), sha.decode()))
    raw = git(repo, "cat-file", "--batch", data="".join(sha + "\n" for _, sha in entries).encode())
    i = 0
    for path, sha in entries:
        nl = raw.index(b"\n", i)
        head = raw[i:nl].split()
        if len(head) < 3:  # missing
            i = nl + 1
            continue
        size = int(head[2])
        target = dest / path
        if ".." not in Path(path).parts:  # untrusted tree: never write outside the export
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw[nl + 1 : nl + 1 + size])
        i = nl + 1 + size + 1


def ask(q: dict, n: int, model: str) -> dict:
    d = WORK / "a" / str(n)  # short path: long scratch paths made agents mistype before
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    try:
        export(q["repo"], q["commit"], d)
        t0 = time.time()
        out = subprocess.run(["claude", "-p", "--model", model, "--tools", "Read,Grep,Glob", "--output-format", "json",
                              "--no-session-persistence", "--setting-sources", "user", "--",
                              PROMPT.format(query=q["query"])], cwd=d, capture_output=True, text=True, timeout=1500)
        wall = time.time() - t0
        data = json.loads(out.stdout)
        if out.returncode or data.get("is_error"):  # e.g. a usage limit: must not be cached as "found nothing"
            raise RuntimeError(f"Claude failed (exit {out.returncode}): {str(data.get('result'))[:160]}")
        locs =[(f.lstrip("./"), int(x)) for f, x in LOC.findall(str(data.get("result", "")))][:5]
        return {"wall": round(wall, 1), "turns": data.get("num_turns"), "cost": data.get("total_cost_usd"),
                "locs": locs, "usage": data.get("usage")}
    finally:
        shutil.rmtree(d, ignore_errors=True)


def rank_of(q: dict, locs: list) -> int | None:
    for i, (f, line) in enumerate(locs, 1):
        if any((f == g["file"] or g["file"].endswith("/" + f) or f.endswith("/" + g["file"]))
               and g["start"] <= line <= g["end"] for g in q["gold"]):
            return i
    return None


def main() -> None:
    args = dict(a.split("=", 1) for a in sys.argv[1:] if "=" in a)
    model = args.get("model", "sonnet")
    qs = sample(args.get("split", "dev"), int(args.get("per_set", 15)))
    path = CACHE / f"agent.{model}.json"
    cache = json.loads(path.read_text()) if path.exists() else {}
    todo = [(i, q) for i, q in enumerate(qs) if q["id"] not in cache]

    def work(job):
        i, q = job
        try:
            res = ask(q, i, model)
        except Exception as exc:  # noqa: BLE001 - not cached; rerun retries
            print(f"  {q['id']}: {type(exc).__name__} {str(exc)[:120]}", flush=True)
            return
        cache[q["id"]] = res
        path.write_text(json.dumps(cache))

    with ThreadPoolExecutor(int(args.get("workers", 3))) as pool:
        list(pool.map(work, todo))
    for s in ("fresh", "swe", "poly", None):
        sel = [q for q in qs if q["id"] in cache and (s is None or q["set"] == s)]
        if not sel:
            continue
        ranks = [rank_of(q, cache[q["id"]]["locs"]) for q in sel]
        walls = sorted(cache[q["id"]]["wall"] for q in sel)
        cost = sum(cache[q["id"]].get("cost") or 0 for q in sel) / len(sel)
        print(f"agent {model} {s or 'ALL':6} n={len(sel)} acc@1 {sum(r == 1 for r in ranks) / len(sel):.2f} "
              f"acc@5 {sum(r is not None for r in ranks) / len(sel):.2f} median {walls[len(walls) // 2]:.0f}s "
              f"mean ${cost:.3f}/search", flush=True)


if __name__ == "__main__":
    main()
