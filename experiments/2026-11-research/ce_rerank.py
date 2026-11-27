"""Rerank a first stage's top N with a (local) cross-encoder and write a pick-format cache that run.py scores.

  uv run python experiments/2026-11-research/ce_rerank.py <cache name> <model dir under .work/ce, or HF id> <split>
        '<first-stage spec>' [n=30] [maxlen=384]
Then: run.py <split> '<same spec> pick=<cache name>'
"""

from __future__ import annotations

import json
import sys
import time
from collections import defaultdict

import torch
from ce_data import cand_text
from ce_train import DEV, score
from lib import CACHE, WORK, queries
from run import Repo, candidate_fingerprint, parse, rank
from transformers import AutoModelForSequenceClassification, AutoTokenizer


@torch.no_grad()
def main() -> None:
    name, model_id, split, spec = sys.argv[1:5]
    args = dict(a.split("=", 1) for a in sys.argv[5:] if "=" in a)
    n, maxlen = int(args.get("n", 30)), int(args.get("maxlen", 384))
    path = WORK / "ce" / model_id
    src = str(path) if path.exists() else model_id
    tok = AutoTokenizer.from_pretrained(src)
    model = AutoModelForSequenceClassification.from_pretrained(src).to(DEV).eval()
    cfg = parse(spec)
    cache, walls = {}, []
    by_repo = defaultdict(list)
    for q in queries(None if split == "all" else split):
        by_repo[q["repo"]].append(q)
    for repo_name, qs in sorted(by_repo.items()):
        repo = Repo(repo_name)
        u = repo.u
        for q in qs:
            top = rank(repo, q, cfg, k=n)
            t0 = time.monotonic()
            s = score(model, tok, q["query"], [cand_text(u, r) for r in top], maxlen).cpu().tolist()
            walls.append(time.monotonic() - t0)
            order = sorted(range(len(top)), key=lambda j: -s[j])
            cache[q["id"]] = {"best": [[u.file[top[j]], u.name[top[j]]] for j in order[:5]], "n": n, "spec": spec,
                              "model": model_id, "candidates": candidate_fingerprint(u, q, top),
                              "wall_s": round(walls[-1], 3), "cost_usd": 0.0}
    (CACHE / f"pick.{name}.json").write_text(json.dumps(cache))
    walls.sort()
    print(f"pick.{name}: {len(cache)} reranked locally, median {walls[len(walls) // 2]:.2f}s per search", flush=True)


if __name__ == "__main__":
    main()
