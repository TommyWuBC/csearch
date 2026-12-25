"""Pass q for the fresh set while mining may still be running. Cards and labels are keyed by thread URL, never by list
position (the mined files keep growing). Same card text and rules as `resolve.py cards q` (LOG 2026-12-01).
Within a repo, threads come in the bench's stable-hash order; a repo stops getting cards once CAP + 3 of its kept
threads are verified or still awaiting pass a (bench keeps the first CAP verified in that order, so the result is the
same as reviewing everything). No model calls.

  uv run python experiments/2026-12-lookup/fresh_review.py [--set=held] cards [n=40]    next undecided fresh threads
  uv run python experiments/2026-12-lookup/fresh_review.py label '<json>'  {"f3": "v" | "rewritten query", ...};
                                                                           every other code of the batch is dropped
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "2026-11-research"))
from build import h  # noqa: E402
from lib import slug  # noqa: E402
from resolve import CAP, LABELS, LK, TEMPLATE, candidates, fresh_repos, held_repos, set4_repos, set5_repos  # noqa: E402

HELD = "--set=held" in sys.argv  # R90 held-out set 3 (LOG 2026-12-21): same rules, its own card map
SET4 = "--set=set4" in sys.argv  # R90b held-out set 4 (LOG 2026-12-24): same rules, its own card map
SET5 = "--set=set5" in sys.argv  # held-out set 5 (LOG 2026-12-25): same rules, its own card map
MAP = LK / ("held_q_map.json" if HELD else "set4_q_map.json" if SET4 else "set5_q_map.json" if SET5 else "fresh_q_map.json")


def decisions() -> tuple[dict, dict]:
    q, a = {}, {}
    for x in LABELS.read_text().splitlines() if LABELS.exists() else []:
        rec = json.loads(x)
        (q if rec["stage"] == "q" else a)[rec["url"]] = rec
    return q, a


def thread_id(r: dict) -> str:
    return f"{slug(r['repo'])}-{r['kind'][0]}{r['number']}"  # the bench's question id


def todo(n: int) -> list[dict]:
    q, a = decisions()
    new, by_repo = held_repos() if HELD else set4_repos() if SET4 else set5_repos() if SET5 else fresh_repos(), {}
    for r in sorted((r for r in candidates() if r["repo"] in new), key=lambda r: h(thread_id(r))):
        by_repo.setdefault(r["repo"], []).append(r)
    out = []
    for repo in sorted(by_repo):
        good = 0
        for r in by_repo[repo]:
            d = q.get(r["url"])
            if d is None:
                out.append(r)
            elif d["keep"] and (r["url"] not in a or a[r["url"]]["gold"]):
                good += 1
            if good >= CAP + 3:
                break
    return out[:n]


def cards(n: int) -> None:
    codes = {}
    for k, r in enumerate(todo(n)):
        codes[f"f{k}"] = r["url"]
        body = re.sub(r"\s+", " ", TEMPLATE.sub(" ", r["body"]))
        print(f"#### f{k} {r['repo']} {r['kind']} {r['number']} ({r['created'][:10]})\nQ: {r['title']}\n{body[:220]}\n")
    MAP.write_text(json.dumps(codes))
    print(f"{len(codes)} cards", file=sys.stderr)


def label(picks: dict) -> None:
    codes, (q, _) = json.loads(MAP.read_text()), decisions()
    if unknown := set(picks) - set(codes):
        raise SystemExit(f"unknown codes: {sorted(unknown)}")
    with LABELS.open("a") as f:
        for code, url in codes.items():
            if url in q:  # never overwrite an earlier decision
                continue
            v = picks.get(code)
            f.write(json.dumps({"url": url, "stage": "q", "keep": v is not None,
                                "query": (None if v is None else v if v != "v" else
                                          next(r["title"] for r in candidates() if r["url"] == url)),
                                "query_source": None if v is None else "verbatim" if v == "v" else "rewritten"}) + "\n")
    MAP.write_text("{}")  # a batch is labeled once


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a not in ("--set=held", "--set=set4", "--set=set5")]
    if args[0] == "cards":
        cards(int(args[1]) if len(args) > 1 else 40)
    else:
        label(json.loads(args[1]))
