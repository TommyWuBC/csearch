"""Where do the misses of the focused pipeline sit? No model calls. Spent sets only (hold, hold2).

  uv run python experiments/2026-11-theory/remaining.py [hold] [hold2]
Pipeline: S + focused Haiku pick of 100 (gh-100x10-think-focus2) + Sonnet finalist of 5 (fin5nt-sonnet-focus2).
Prints, per split: outcomes, pool coverage at larger pools, retrieval position of picked vs dropped answers, how
many answers sit at pick-list ranks 6-10 (what a finalist reading 10 could reach), file-level accuracy, and whether
misses land in the answer's file.
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "2026-11-research"))
from diagnose import S, run_file  # noqa: E402
from lib import CACHE, WORK, queries  # noqa: E402
from run import Repo, apply_pick, parse, rank  # noqa: E402

PICK, FINAL = "gh-100x10-think-focus2", "fin5nt-sonnet-focus2"
POOLS = (100, 200, 300, 500)


def rows(split: str) -> list[dict]:
    pick_run, final_run = run_file(f"{S} pick={PICK}", split), run_file(f"{S} pick={FINAL}", split)
    picks = json.loads((CACHE / f"pick.{PICK}.json").read_text())
    cfg = parse(S)
    by_repo = defaultdict(list)
    for q in queries(split):
        by_repo[q["repo"]].append(q)
    out = []
    for name, rq in sorted(by_repo.items()):
        repo = Repo(name)
        u = repo.u
        for q in rq:
            pr, fr = pick_run[q["id"]], final_run[q["id"]]
            outcome = ("pool" if pr["rank"] is None else "select" if pr["rank"] > 5
                       else "order" if fr["rank"] != 1 else "ok")
            gold = {(g["file"], g["name"]) for g in q["gold"]}
            ranked = rank(repo, q, cfg, k=max(POOLS))
            units = [(u.file[r], u.name[r]) for r in ranked]
            ret = next((i + 1 for i, x in enumerate(units) if x in gold), None)
            after = [(u.file[r], u.name[r]) for r in apply_pick(u, ranked[:100], picks[q["id"]]["best"])]
            fin1 = fr["top"][0].rsplit(":", 1)[0] if fr["top"] else None
            out.append({"id": q["id"], "outcome": outcome, "retrieval_rank": ret, "pick_rank": pr["rank"],
                        "final_rank": fr["rank"], "final_file_rank": fr["frank"], "gold_n": len(gold),
                        "gold_files": len({f for f, _ in gold}),
                        "fin1_in_gold_file": fin1 in {f for f, _ in gold},
                        "gold_file_in_pick5": bool({f for f, _ in gold} & {f for f, _ in after[:5]})})
    (WORK / "diag" / f"remaining.{split}.json").write_text(json.dumps(out, indent=1))
    return out


def report(split: str, rs: list[dict]) -> None:
    n = len(rs)
    oc = Counter(r["outcome"] for r in rs)
    print(f"\n== {split} ({n})  " + ", ".join(f"{k} {oc[k]} ({oc[k] / n:.1%})" for k in ("pool", "select", "order", "ok")))
    print("pool coverage: " + ", ".join(
        f"top {k} {sum(r['retrieval_rank'] is not None and r['retrieval_rank'] <= k for r in rs) / n:.1%}" for k in POOLS))
    inpool = [r for r in rs if r["outcome"] != "pool"]
    for lo, hi in ((1, 10), (11, 30), (31, 60), (61, 100)):
        b = [r for r in inpool if lo <= r["retrieval_rank"] <= hi]
        if b:
            print(f"  retrieval rank {lo:>3}-{hi:<3} n={len(b):>3}  pick kept {sum(r['pick_rank'] <= 5 for r in b) / len(b):.0%}")
    top10 = sum(r["pick_rank"] is not None and r["pick_rank"] <= 10 for r in rs)
    print(f"answer in pick top 5 {sum(r['pick_rank'] is not None and r['pick_rank'] <= 5 for r in rs) / n:.1%}, "
          f"pick top 5 + next 5 retrieved {top10 / n:.1%}")
    print(f"right first: function {oc['ok'] / n:.1%}, file {sum(r['final_file_rank'] == 1 for r in rs) / n:.1%}")
    for o in ("order", "select", "pool"):
        b = [r for r in rs if r["outcome"] == o]
        print(f"  {o:<6} n={len(b):>3}: finalist's #1 in an answer file {sum(r['fin1_in_gold_file'] for r in b):>3}, "
              f"answer file among pick top 5 {sum(r['gold_file_in_pick5'] for r in b):>3}, "
              f"several answer functions {sum(r['gold_n'] > 1 for r in b):>3}")
    ok = [r for r in rs if r["outcome"] == "ok"]
    print(f"  ok     n={len(ok):>3}: several answer functions {sum(r['gold_n'] > 1 for r in ok)}")


if __name__ == "__main__":
    for split in sys.argv[1:] or ["hold", "hold2"]:
        report(split, rows(split))
