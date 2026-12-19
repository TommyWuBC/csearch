"""Can offline search know when it is right? Precision vs coverage of offline confidence rules. No model calls.

  uv run python experiments/2026-11-theory/route.py [splits...]      (default: dev test hold hold2 hold3)
Offline = the local hybrid (granite-small query embedding + keywords, RRF, path prior): no network, no API.
Each rule uses only what offline search can see (the request, the repo, the local rankings), never the answer.
For each rule: coverage (share of requests it accepts) and precision (local #1 right among them), with the 95%
Wilson lower bound. The product target is precision >= 90% on the accepted requests.
Per-question rows: experiments/2026-11-research/.work/diag/route.<split>.json
"""

from __future__ import annotations

import json
import math
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "2026-11-research"))
from lib import WORK, queries  # noqa: E402
from run import Repo, parse, rank  # noqa: E402

LOCAL = "model=granite-r2-small fuse=rrf w=1 prior=1"
DENSE = "model=granite-r2-small fuse=dense prior=1"
LEX = "fuse=bm25 prior=1"
IDENT = re.compile(r"[A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*")


def code_tokens(query: str) -> set[str]:
    """Identifier-looking words: camelCase, snake_case, dotted, or with digits/underscores; plus `backticked`."""
    out = set(re.findall(r"`([^`]+)`", query))
    for w in IDENT.findall(query):
        if "_" in w or "." in w or re.search(r"[a-z][A-Z]", w) or re.search(r"[A-Za-z]\d", w):
            out.add(w)
    return {t.strip("()") for t in out}


def short(name: str) -> str:
    return name.rsplit(".", 1)[-1]


def wilson_low(k: int, n: int, z: float = 1.96) -> float:
    if not n:
        return 0.0
    p, d = k / n, 1 + z * z / n
    return (p + z * z / (2 * n) - z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / d


def rows(split: str) -> list[dict]:
    by_repo = defaultdict(list)
    for q in queries(split):
        by_repo[q["repo"]].append(q)
    out = []
    for name, rq in sorted(by_repo.items()):
        repo = Repo(name)
        u = repo.u
        for q in rq:
            gold = {(g["file"], g["name"]) for g in q["gold"]}
            r = [(u.file[x], u.name[x]) for x in rank(repo, q, parse(LOCAL), k=5)]
            d = [(u.file[x], u.name[x]) for x in rank(repo, q, parse(DENSE), k=3)]
            lx = [(u.file[x], u.name[x]) for x in rank(repo, q, parse(LEX), k=3)]
            toks = code_tokens(q["query"])
            words = {w.lower() for w in re.findall(r"[A-Za-z_$][\w$]*", q["query"])}
            top = r[0] if r else ("", "")
            out.append({
                "id": q["id"], "set": q["set"], "right": top in gold, "top5": bool(gold & set(r)),
                "agree": bool(d and lx and d[0] == lx[0] == top),
                "agree_any": bool(d and lx and (d[0] == top or lx[0] == top)),
                "name_in_query": len(short(top[1])) >= 4 and short(top[1]).lower() in words,
                "code_in_query": bool(toks),
                "code_names_top": any(short(t) == short(top[1]) for t in toks),
                "file_in_query": Path(top[0]).stem.lower() in words and len(Path(top[0]).stem) >= 4,
                "words": len(q["query"].split()),
            })
    (WORK / "diag" / f"route.{split}.json").write_text(json.dumps(out))
    return out


RULES = {
    "all requests": lambda r: True,
    "legs agree on #1": lambda r: r["agree"],
    "#1's name is a word in the request": lambda r: r["name_in_query"],
    "request has a code identifier": lambda r: r["code_in_query"],
    "a code identifier in the request = #1's name": lambda r: r["code_names_top"],
    "name in request AND legs agree": lambda r: r["name_in_query"] and r["agree"],
    "code identifier = #1 AND legs agree": lambda r: r["code_names_top"] and r["agree"],
    "name in request AND file in request": lambda r: r["name_in_query"] and r["file_in_query"],
}


def report(split: str, rs: list[dict]) -> None:
    n = len(rs)
    print(f"\n== {split} ({n})   local top-1 {sum(r['right'] for r in rs) / n:.1%}")
    for label, rule in RULES.items():
        acc = [r for r in rs if rule(r)]
        k = sum(r["right"] for r in acc)
        if acc:
            print(f"  {label:<45} coverage {len(acc) / n:6.1%} ({len(acc):>3})  precision {k / len(acc):6.1%}"
                  f"  (95% low {wilson_low(k, len(acc)):.0%})")


if __name__ == "__main__":
    for s in sys.argv[1:] or ["dev", "test", "hold", "hold2", "hold3"]:
        report(s, rows(s))
