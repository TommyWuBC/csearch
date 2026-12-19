"""Paired comparison of scored runs (run.py writes .work/runs/<spec>.<split>.json).

  uv run python experiments/2026-11-research/compare.py <split> '<baseline spec>' '<spec>' ...
For each spec vs the baseline, on the same questions: acc@1 / acc@5 with 95% Wilson intervals, wins / losses and an
exact two-sided sign test. Both methods assume independent questions; shared repos can make either optimistic.
"""

from __future__ import annotations

import json
import math
import re
import sys

from lib import WORK


def load(spec: str, split: str) -> dict[str, dict]:
    safe = re.sub(r"[^\w=+.-]+", "_", spec)
    return {r["id"]: r for r in json.loads((WORK / "runs" / f"{safe}.{split}.json").read_text())}


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if not n:
        return 0.0, 0.0
    p, d = k / n, 1 + z * z / n
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (p + z * z / (2 * n)) / d - half, (p + z * z / (2 * n)) / d + half


def sign_p(wins: int, losses: int) -> float:
    n = wins + losses
    if not n:
        return 1.0
    tail = sum(math.comb(n, i) for i in range(min(wins, losses) + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def hit(r: dict, k: int) -> bool:
    return r["rank"] is not None and r["rank"] <= k


def main() -> None:
    split, base, *specs = sys.argv[1:]
    a = load(base, split)
    for spec in [base, *specs]:
        b = load(spec, split)
        if not a or set(a) != set(b):
            raise ValueError("Comparison requires identical nonempty question sets; finish both runs first")
        ids = sorted(a)
        parts = []
        for k in (1, 5):
            n_hit = sum(hit(b[i], k) for i in ids)
            lo, hi = wilson(n_hit, len(ids))
            w = sum(hit(b[i], k) and not hit(a[i], k) for i in ids)
            lose = sum(hit(a[i], k) and not hit(b[i], k) for i in ids)
            paired = f" +{w}/-{lose} p={sign_p(w, lose):.3f}" if spec != base else ""
            parts.append(f"acc@{k} {n_hit / len(ids):.1%} [{lo:.0%}-{hi:.0%}]{paired}")
        print(f"{spec}\n   n={len(ids)}  " + "   ".join(parts), flush=True)


if __name__ == "__main__":
    main()
