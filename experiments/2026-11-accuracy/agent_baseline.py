"""The real competitor: ask Claude Code itself "where is X?" (read-only tools, its own search strategy).
Scores its cited file:line answers with the same rule (a cited line inside an expected span counts), and records
wall time, turns and cost. Caches CACHE/agent.<model>.json; resumable.

  uv run python experiments/2026-11-accuracy/agent_baseline.py <model> <suite set> [every=2]
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from common import CACHE, suites

PROMPT = """Find where in this codebase the following is implemented: "{query}"
Reply with up to 5 locations as `path:line` (path relative to the repo root, line = where the relevant function \
starts), best first, one per line, and nothing else."""
LOC = re.compile(r"([\w./\[\]()@-]+\.[A-Za-z]+):(\d+)")


def ask(model: str, repo, query: str) -> dict:
    t0 = time.time()
    out = subprocess.run(["claude", "-p", "--model", model, "--tools", "Read,Grep,Glob", "--output-format", "json",
                          "--no-session-persistence", "--setting-sources", "user", PROMPT.format(query=query)],
                         cwd=repo, capture_output=True, text=True, timeout=900)
    wall = time.time() - t0
    try:
        data = json.loads(out.stdout)
    except ValueError:
        return {"wall": wall, "error": out.stderr[-300:], "locs": []}
    locs = [(f.lstrip("./"), int(n)) for f, n in LOC.findall(str(data.get("result", "")))][:5]
    return {"wall": wall, "turns": data.get("num_turns"), "cost": data.get("total_cost_usd"), "locs": locs,
            "tokens": sum(v for k, v in (data.get("usage") or {}).items() if k.endswith("tokens") and isinstance(v, int))}


model, sets = sys.argv[1], sys.argv[2]
every = int(next((a.split("=")[1] for a in sys.argv[3:] if a.startswith("every=")), 1))
path = CACHE / f"agent.{model}.json"
cache = json.loads(path.read_text()) if path.exists() else {}
jobs = [(s, q) for s in suites(*sets.split(",")) for q in s.queries][::every]
todo = [(s, q) for s, q in jobs if q.id not in cache]
with ThreadPoolExecutor(4) as pool:
    for (s, q), res in zip(todo, pool.map(lambda j: ask(model, j[0].repo_path, j[1].query), todo)):
        cache[q.id] = res
        path.write_text(json.dumps(cache))
hits, walls, costs = [], [], []
for s, q in jobs:
    r = cache[q.id]
    rank = next((n for n, (f, line) in enumerate(r["locs"], 1)
                 if any(f.endswith(e.file) or e.file.endswith(f) for e in q.expected if e.start_line <= line <= e.end_line)
                 ), None)
    hits.append(rank)
    walls.append(r["wall"])
    costs.append(r.get("cost") or 0)
n = len(jobs)
print(f"claude-code {model}: n={n} R@1 {sum(h == 1 for h in hits) / n:.2f} R@5 {sum(h is not None for h in hits) / n:.2f}  "
      f"median wall {sorted(walls)[n // 2]:.0f}s  mean cost ${sum(costs) / n:.3f}/question")
