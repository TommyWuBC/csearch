"""Dose-response check: does a pick drop the right answer more often the more of the request's matching words sit
outside the excerpt it was shown? No model calls; reads existing pick runs.

  uv run python experiments/2026-11-theory/dose.py <split> <pick name> <n> <lines>
e.g. hold gh-100x10-think 100 10 | hold gh-50x20 50 20 | test gh-50x20 50 20 | dev gh-100x10-think 100 10
Hidden share = idf weight of request words found in the full function (<=150 lines, as the finalist sees it) but not
in the excerpt, divided by the weight found in the full function. Only questions whose answer the pick was shown.
"""

from __future__ import annotations

import json
import math
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "2026-11-research"))
from index import toks  # noqa: E402
from lib import WORK, queries  # noqa: E402
from pick import MAX_CODE_CHARS, candidate, excerpt  # noqa: E402
from run import Repo, parse, rank  # noqa: E402

S = "model=granite-r2-small hyde=haiku fuse=rrf w=1 prior=1 qx=haiku"
BUCKETS = ((0, 0.01), (0.01, 0.3), (0.3, 0.6), (0.6, 0.9), (0.9, 1.01))


def hidden_shares(split: str, n: int, lines: int) -> dict[str, float | None]:
    """{question id: hidden share of the best-placed answer the pick was shown} (None: no request word in it)."""
    cfg, out, by_repo = parse(S), {}, defaultdict(list)
    for q in queries(split):
        by_repo[q["repo"]].append(q)
    limit = min(6000, MAX_CODE_CHARS // n)
    for name, rq in sorted(by_repo.items()):
        repo = Repo(name)
        u, bm = repo.u, repo.bm25(False)
        for q in rq:
            gold = {(g["file"], g["name"]) for g in q["gold"]}
            ranked = rank(repo, q, cfg, k=n)
            g = next((r for r in ranked if (u.file[r], u.name[r]) in gold), None)
            if g is None:
                continue
            w = {t: math.log(1 + (bm.n - len(bm.post[t][0]) + 0.5) / (len(bm.post[t][0]) + 0.5))
                 for t in set(toks(q["query"], drop_stop=True)) if t in bm.post}
            text = candidate(u, g)["text"]
            seen, full = set(toks(excerpt(text, lines)[:limit])), set(toks("\n".join(text.splitlines()[:150])[:8000]))
            bf = sum(v for t, v in w.items() if t in full)
            out[q["id"]] = 1 - sum(v for t, v in w.items() if t in seen) / bf if bf else None
    return out


def main() -> None:
    split, pick, n, lines = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    path = WORK / "runs" / (re.sub(r"[^\w=+.-]+", "_", f"{S} pick={pick}") + f".{split}.json")
    runs = {r["id"]: r for r in json.loads(path.read_text())}
    shares = hidden_shares(split, n, lines)
    sets = {q["id"]: q["set"] for q in queries(split)}
    print(f"{split} pick={pick} (shown {n} x {lines} lines): {len(shares)} answers shown to the pick")
    for group in sorted({sets[i] for i in shares}) + ["ALL"]:
        ids = [i for i in shares if group in ("ALL", sets[i])]
        cells = []
        for lo, hi in BUCKETS:
            b = [i for i in ids if shares[i] is not None and lo <= shares[i] < hi]
            kept = sum(runs[i]["rank"] is not None and runs[i]["rank"] <= 5 for i in b)
            cells.append(f"{kept / len(b):4.0%} (n={len(b):3})" if b else "   -       ")
        print(f"  {group:5} kept in top 5 by hidden share " + " | ".join(
            f"{lo:.2f}-{min(hi, 1):.2f}: {c}" for (lo, hi), c in zip(BUCKETS, cells)))


if __name__ == "__main__":
    main()
