"""Which candidate pool would hold more answers at the same size? No model calls. Spent sets (hold, hold2) only.

  uv run python experiments/2026-11-theory/pool.py [hold] [hold2]
Pools of B candidates (B = 100, 150, 200, 300):
  rrf100     current: reciprocal rank fusion over each leg's top 100
  rrf1000    the same fusion over each leg's top 1000
  files:T:M  rrf1000's first M functions, then the other functions of its top T files (best fused score first),
             then rrf1000's next functions, cut at B
"""

from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "2026-11-research"))
from diagnose import S  # noqa: E402
from lib import queries  # noqa: E402
from run import Repo, parse, rank  # noqa: E402

SIZES = (100, 150, 200, 300)


def file_pool(u, rows: np.ndarray, ranked: list[int], t: int, m: int, size: int) -> list[tuple[str, str]]:
    units = [(u.file[r], u.name[r]) for r in ranked]
    pos = {x: i for i, x in enumerate(units)}
    top_files = list(dict.fromkeys(f for f, _ in units))[:t]
    out, seen = [], set()

    def add(x):
        if x not in seen:
            seen.add(x)
            out.append(x)

    for x in units[:m]:
        add(x)
    by_file = defaultdict(set)
    for r in rows.tolist():
        if u.kind[r] != "module" and u.file[r] in top_files:
            by_file[u.file[r]].add((u.file[r], u.name[r]))
    for f in top_files:
        for x in sorted(by_file[f], key=lambda x: pos.get(x, 10**9)):
            add(x)
    for x in units[m:]:
        add(x)
    return out[:size]


def main(split: str) -> None:
    qs = queries(split)
    by_repo = defaultdict(list)
    for q in qs:
        by_repo[q["repo"]].append(q)
    variants = ["rrf100", "rrf1000", "files:5:50", "files:10:50", "files:10:70", "files:20:50"]
    hits = {v: {b: 0 for b in SIZES} for v in variants}
    for name, rq in sorted(by_repo.items()):
        repo = Repo(name)
        u = repo.u
        for q in rq:
            gold = {(g["file"], g["name"]) for g in q["gold"]}
            rows = u.rows(q["commit"])
            r100 = rank(repo, q, parse(S), k=max(SIZES))
            r1000 = rank(repo, q, parse(S + " depth=1000"), k=1000)
            for v in variants:
                for b in SIZES:
                    if v == "rrf100":
                        pool = [(u.file[r], u.name[r]) for r in r100[:b]]
                    elif v == "rrf1000":
                        pool = [(u.file[r], u.name[r]) for r in r1000[:b]]
                    else:
                        _, t, m = v.split(":")
                        pool = file_pool(u, rows, r1000, int(t), int(m), b)
                    hits[v][b] += bool(gold & set(pool))
    print(f"== {split} ({len(qs)}) pool coverage")
    for v in variants:
        print(f"  {v:<12} " + "  ".join(f"@{b} {hits[v][b] / len(qs):.1%}" for b in SIZES))


if __name__ == "__main__":
    for s in sys.argv[1:] or ["hold", "hold2"]:
        main(s)
