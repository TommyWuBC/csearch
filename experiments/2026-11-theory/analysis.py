"""Numbers from our own runs that REVIEW.md cites (no model calls; reads the research caches and scored runs).

  uv run python experiments/2026-11-theory/analysis.py
Prints: the cascade decomposition (holdout and dev), accuracy by whether the request names the target, by request
length (v1 test sets), and the agent-vs-pipeline cross-table on the agent's 60 holdout questions.
"""

from __future__ import annotations

import json
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "2026-11-research"))
from agent import rank_of, sample  # noqa: E402
from lib import CACHE, WORK, queries  # noqa: E402

S = "model=granite-r2-small hyde=haiku fuse=rrf w=1 prior=1 qx=haiku"
LOCAL = "model=granite-r2-small fuse=rrf w=1 prior=1"


def run(spec: str, split: str) -> dict[str, dict]:
    path = WORK / "runs" / (re.sub(r"[^\w=+.-]+", "_", spec) + f".{split}.json")
    return {r["id"]: r for r in json.loads(path.read_text())}


def top1(rows) -> str:
    rows = list(rows)
    return f"{sum(r['rank'] == 1 for r in rows) / max(len(rows), 1):.0%} (n={len(rows)})"


def cascade(split: str, pick: str, final: str) -> None:
    p, f = run(f"{S} pick={pick}", split), run(f"{S} pick={final}", split)
    n = len(p)
    pool = sum(r["rank"] is not None for r in p.values())  # rank within the top 100
    five = sum(r["rank"] is not None and r["rank"] <= 5 for r in f.values())
    one = sum(r["rank"] == 1 for r in f.values())
    print(f"{split}: in pool of 100 {pool / n:.1%} | top 5 given pool {five / pool:.1%} | first given top 5 "
          f"{one / five:.1%} | product {one / n:.1%}  ({final})")


def main() -> None:
    print("== cascade (stage-conditional accuracies)")
    for split in ("hold", "dev"):
        for final in ("fin5nt-gh100t", "fin5nt-sonnet-gh100t"):
            cascade(split, "gh-100x10-think", final)

    print("\n== does the request name the target function? (tag names_target)")
    for split, specs in (("hold", {"local": LOCAL, "pick of 100": f"{S} pick=gh-100x10-think",
                                   "Sonnet finalist": f"{S} pick=fin5nt-sonnet-gh100t"}),
                         ("test", {"local": LOCAL, "pick of 50": f"{S} pick=gh-50x20"})):
        qs = {q["id"]: q for q in queries(split)}
        for name, spec in specs.items():
            rs = run(spec, split)
            named = [rs[i] for i in rs if "names_target" in qs[i]["tags"]]
            other = [rs[i] for i in rs if "names_target" not in qs[i]["tags"]]
            print(f"{split:4} {name:16} names target {top1(named):14} other {top1(other)}")

    print("\n== request length (v1 test, pick of 50)")
    qs = {q["id"]: q for q in queries("test")}
    rs = run(f"{S} pick=gh-50x20", "test")
    for s in ("swe", "poly", "fresh"):
        ids = [i for i in rs if qs[i]["set"] == s]
        print(f"{s:5} median words {statistics.median(len(qs[i]['query'].split()) for i in ids):6} top-1 "
              f"{top1(rs[i] for i in ids)}")

    print("\n== agent vs Sonnet-finalist pipeline on the agent's 60 holdout questions")
    agent = json.loads((CACHE / "agent.sonnet.json").read_text())
    pipe = run(f"{S} pick=fin5nt-sonnet-gh100t", "hold")
    table = Counter()
    sixty = sample("hold", 60)
    for q in sixty:
        hit = rank_of(q, agent[q["id"]]["locs"][:1]) == 1
        r = pipe[q["id"]]["rank"]
        where = "pipeline first" if r == 1 else "ranks 2-5" if r and r <= 5 else "ranks 6-100" if r else "not in 100"
        table[("agent right" if hit else "agent wrong", where)] += 1
    for k in sorted(table):
        print(f"{k[0]:12} {k[1]:15} {table[k]}")
    other = [q for q in sixty if "names_target" not in q["tags"]]
    print(f"not naming the target ({len(other)}): agent {sum(rank_of(q, agent[q['id']]['locs'][:1]) == 1 for q in other)}"
          f", pipeline {sum(pipe[q['id']]['rank'] == 1 for q in other)}")


if __name__ == "__main__":
    main()
