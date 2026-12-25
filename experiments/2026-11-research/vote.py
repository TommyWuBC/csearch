"""V2 (LOG 2026-12-25): merge two pick caches' final lists by vote into a new pick cache that run.py can score.

  uv run python experiments/2026-11-research/vote.py <name> <split> <cache A> <cache B>
Units in both lists first, then by best position (ties: A's order first); top 5. Metadata (spec, n, candidates) is
A's, so A and B must rank the same first-stage candidates.
"""

from __future__ import annotations

import json
import sys

from lib import CACHE, queries
from pick import save


def merge(*lists: list) -> list:
    score: dict = {}
    for ranked in lists:
        for pos, unit in enumerate(ranked):
            votes, best = score.get(tuple(unit), (0, 99))
            score[tuple(unit)] = (votes + 1, min(best, pos))
    return [list(u) for u in sorted(score, key=lambda u: (-score[u][0], score[u][1]))[:5]]


def main() -> None:
    name, split, a, b = sys.argv[1:5]
    ca, cb = (json.loads((CACHE / f"pick.{x}.json").read_text()) for x in (a, b))
    path = CACHE / f"pick.{name}.json"
    cache = json.loads(path.read_text()) if path.exists() else {}
    for q in queries(split):
        x, y = ca[q["id"]], cb[q["id"]]  # KeyError: a run is incomplete
        if x["candidates"] != y["candidates"]:
            raise ValueError(f"different candidates: {q['id']}")
        cache[q["id"]] = {**x, "best": merge(x["best"], y["best"]), "votes_of": [a, b]}
    save(path, cache)
    print(f"pick.{name}: {split} merged")


assert merge([[1], [2], [3]], [[3], [4]]) == [[3], [1], [2], [4]]  # shared unit first, then position, A first on ties

if __name__ == "__main__":
    main()
