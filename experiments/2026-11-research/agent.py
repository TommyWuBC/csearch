"""The reference: Claude Code itself (read-only Read/Grep/Glob) finds the function(s) to change, in a plain export of
the snapshot. Scored like everything else: a cited line inside a ground-truth function's span counts.

  uv run python experiments/2026-11-research/agent.py [model=sonnet] [per_set=15] [split=dev] [workers=3] [seed=<pick>]
seed=<pick cache name>: the prompt lists that pipeline's five (path:line name) as candidates to check first.
lean=1: short agent system prompt, no user settings/plugins/MCP/skills (E1L, LOG 2026-12-25); cache agent.<model>.lean.json
Cache: .work/cache/agent.<model>[.seed-<pick>].json (resumable). Exports go to .work/a/<n> and are deleted after each run.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from lib import CACHE, WORK, git, queries

PROMPT = """Here is a request about this codebase:
<request>
{query}
</request>
Find the function(s) or method(s) that would need to change to address it. Reply with up to 5 locations as \
`path:line` (path relative to the repository root, line = where the function starts), best first, one per line, \
and nothing else."""
SEEDED = """Here is a request about this codebase:
<request>
{query}
</request>
A quick search suggested these candidates, best first (they may all be wrong):
{seeds}
Find the function(s) or method(s) that would need to change to address it. Check the candidates first, and search \
further if none of them is where the change belongs. Reply with up to 5 locations as `path:line` (path relative to \
the repository root, line = where the function starts), best first, one per line, and nothing else."""
LOOKUP = """Here is a question about this codebase:
<question>
{query}
</question>
Find the function(s) or method(s) whose code answers it (the code that implements or explains what it asks about). \
Reply with up to 5 locations as `path:line` (path relative to the repository root, line = where the function starts), \
best first, one per line, and nothing else."""
LOC = re.compile(r"([\w./\[\]()@+-]+\.[A-Za-z]+):(\d+)")


def sample(split: str, per_set: int) -> list[dict]:
    out = []
    for s in ("fresh", "swe", "poly", "hold", "hold2", "hold3", "lookup"):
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


def seed_text(q: dict, best: list, units: dict) -> str:
    """The finalist's five as `n. path:line name` (line = the function's start in the snapshot)."""
    if q["repo"] not in units:
        from run import Repo  # heavy import, only for seeded runs
        units[q["repo"]] = Repo(q["repo"]).u
    u = units[q["repo"]]
    start = {(u.file[r], u.name[r]): int(u.start[r]) for r in u.rows(q["commit"]).tolist()}
    return "\n".join(f"{i}. {f}:{start[(f, n)]} {' '.join(n.split())[:60]}" for i, (f, n) in enumerate(best, 1))


def same_file(f: str, g: str) -> bool:
    return f == g or g.endswith("/" + f) or f.endswith("/" + g)


def locate(u, rows, locs: list) -> list[int]:
    """Each cited `path:line` -> the row of the innermost non-module unit of the snapshot containing it (rank_of's
    file rule); citations outside every unit are dropped. One row per distinct unit, in citation order."""
    by_file: dict[str, list[int]] = {}
    for r in rows:
        if u.kind[r] != "module":
            by_file.setdefault(u.file[r], []).append(r)
    out, seen = [], set()
    for f, line in locs:
        inside = [r for g, rs in by_file.items() if same_file(f, g) for r in rs if u.start[r] <= line <= u.end[r]]
        if inside:
            # Match lookup's unit_at: a short split class fragment can enclose a much longer method.
            best = min(inside, key=lambda r: (u.kind[r] == "class", u.end[r] - u.start[r]))
            if (unit := (u.file[best], u.name[best])) not in seen:
                seen.add(unit)
                out.append(best)
    return out


AGENT_SYSTEM = ("You are a code search agent in a read-only copy of a repository. Use the Grep, Glob and Read tools to "
                "find code. Follow the requested output format exactly.")


def ask(q: dict, n: int, model: str, prompt: str | None = None, lean: bool = False) -> dict:
    d = WORK / "a" / f"{os.getpid()}-{n}"  # short path (long ones made agents mistype); pid: parallel runs
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    try:
        export(q["repo"], q["commit"], d)
        t0 = time.time()
        name, _, effort = model.partition("@")  # "sonnet@low": the CLI's --effort level
        out = subprocess.run(["claude", "-p", "--model", name, *(["--effort", effort] if effort else []),
                              "--tools", "Read,Grep,Glob", "--output-format", "json",
                              "--no-session-persistence",
                              # E1L (LOG 2026-12-25): lean context; else the user's settings as Claude Code runs by itself
                              *(["--system-prompt", AGENT_SYSTEM, "--setting-sources", "", "--strict-mcp-config",
                                 "--disable-slash-commands"] if lean else ["--setting-sources", "user"]), "--",
                              prompt or (LOOKUP if q["set"] == "lookup" else PROMPT).format(query=q["query"])],
                             cwd=d, capture_output=True, text=True, timeout=1500)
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
    seed = args.get("seed")  # seed=<pick cache name>: start the agent from that pipeline's five
    lean = args.get("lean") == "1"
    path = CACHE / (f"agent.{model}.seed-{seed}.json" if seed else f"agent.{model}{'.lean' if lean else ''}.json")
    cache = json.loads(path.read_text()) if path.exists() else {}
    todo = [(i, q) for i, q in enumerate(qs) if q["id"] not in cache]
    prompts, units = {}, {}
    if seed:
        best = json.loads((CACHE / f"pick.{seed}.json").read_text())
        for _, q in todo:
            prompts[q["id"]] = SEEDED.format(query=q["query"], seeds=seed_text(q, best[q["id"]]["best"], units))

    with ThreadPoolExecutor(int(args.get("workers", 3))) as pool:
        pending = {pool.submit(ask, q, i, model, prompts.get(q["id"]), lean): q for i, q in todo}
        for future in as_completed(pending):
            if future.cancelled():
                continue
            q = pending[future]
            try:
                res = future.result()
            except Exception as exc:
                print(f"  {q['id']}: {type(exc).__name__} {str(exc)[:120]}", flush=True)
                for job in pending:
                    job.cancel()
                continue
            cache[q["id"]] = res
            temporary = path.with_suffix(".tmp")
            temporary.write_text(json.dumps(cache))
            temporary.replace(path)
    missing = [q["id"] for q in qs if q["id"] not in cache]
    if missing:
        raise SystemExit(f"Incomplete agent reference: {len(missing)}/{len(qs)} missing; rerun to resume")
    for s in ("fresh", "swe", "poly", "hold", "hold2", "hold3", "lookup", None):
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
