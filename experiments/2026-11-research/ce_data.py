"""Training groups for a local reranker: for each training request (train.jsonl, repos never in the benchmark), the
changed functions are positives and the first stage's other top-50 results are hard negatives.

  uv run python experiments/2026-11-research/ce_data.py ['<first-stage spec>']   (default: keywords + path prior)
Writes .work/ce/train.jsonl: {"id", "repo", "query", "pos": [text], "neg": [text]}.
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict

from lib import TRAIN, WORK, queries
from run import Repo, parse, rank

OUT = WORK / "ce/train.jsonl"
LINES = 40


def cand_text(u, r: int) -> str:
    """What a reranker sees per candidate: 'path :: name' + the first LINES lines (as the LLM pick sees)."""
    head, _, body = u.texts[u.key[r]].partition("\n")
    return head + "\n" + "\n".join(body.splitlines()[:LINES])


def main() -> None:
    cfg = parse(sys.argv[1] if len(sys.argv) > 1 else "fuse=bm25 prior=1")
    OUT.parent.mkdir(exist_ok=True)
    by_repo = defaultdict(list)
    for q in queries(file=TRAIN):
        by_repo[q["repo"]].append(q)
    n_rows = 0
    with OUT.open("w") as f:
        for name, qs in sorted(by_repo.items()):
            repo = Repo(name)
            u = repo.u
            for q in qs:
                gold = {(g["file"], g["name"]) for g in q["gold"]}
                top = rank(repo, q, cfg, k=50)
                rows = u.rows(q["commit"])
                pos = [r for r in rows.tolist() if (u.file[r], u.name[r]) in gold and u.kind[r] != "module"]
                neg = [r for r in top if (u.file[r], u.name[r]) not in gold]
                if not pos or len(neg) < 8:
                    continue
                seen, pos_texts = set(), []
                for r in pos:  # one text per gold function (split parts collapse to the first)
                    if (u.file[r], u.name[r]) not in seen:
                        seen.add((u.file[r], u.name[r]))
                        pos_texts.append(cand_text(u, r))
                f.write(json.dumps({"id": q["id"], "repo": name, "query": q["query"], "pos": pos_texts,
                                    "neg": [cand_text(u, r) for r in neg]}) + "\n")
                n_rows += 1
            print(f"{name}: {len(qs)} requests", flush=True)
    print(f"wrote {n_rows} training groups to {OUT}", flush=True)


if __name__ == "__main__":
    main()
