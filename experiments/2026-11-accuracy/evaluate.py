"""Stage 3: score retrieval configs on a suite set.

  uv run python experiments/2026-11-accuracy/evaluate.py <suite set> 'model=qwen3-0.6b fuse=dense' 'model=... prior=1' ...
Config tokens: model, tpl (default path), fuse (dense|bm25|rrf|blend), w, prior=1, sat=0.5, nomodule=1,
rr=<reranker> rrn=<top-N reranked> rrb=<weight kept on the first-stage score>.
Prints span recall@1/@5, MRR, file recall@5 and the vocab_gap subset.
"""

from __future__ import annotations

import json
import sys

import numpy as np
from common import CACHE, file_hit, first_hit, suites
from first_stage import Repo, stage1


def parse(spec: str) -> dict:
    cfg = {"tpl": "path", "fuse": "dense"}
    for tok in spec.split():
        k, v = tok.split("=")
        ints = ("prior", "nomodule", "rrn", "win", "sum", "skiplow", "lexsum")
        cfg[k] = float(v) if k in ("w", "sat", "rrb") else int(v) if k in ints else v
    return cfg


_repos: dict[str, Repo] = {}
_rr: dict[str, dict] = {}


def ranked(suite, qi: int, cfg: dict) -> list[dict]:
    if suite.repo_path.name not in _repos:
        _repos[suite.repo_path.name] = Repo(suite.repo_path)
    repo = _repos[suite.repo_path.name]
    q = suite.queries[qi]
    qvec = None
    if cfg["fuse"] != "bm25":
        qvecs = [np.load(CACHE / f"{suite.name}.{m}.q.npy")[qi] for m in cfg["model"].split("+")]
        qvec = qvecs if len(qvecs) > 1 else qvecs[0]
    hits = stage1(repo, q.query, qvec, cfg)
    if cfg.get("rr"):
        rr = _rr.setdefault(cfg["rr"], json.loads((CACHE / f"rr.{cfg['rr']}.json").read_text()))
        scores = rr[q.id]
        top = hits[: cfg.get("rrn", 20)]
        s1 = np.array([s for _, s in top])
        s1 = (s1 - s1.min()) / max(s1.max() - s1.min(), 1e-9)
        s2 = np.array([scores[str(i)] for i, _ in top])
        s2 = (s2 - s2.min()) / max(s2.max() - s2.min(), 1e-9)
        b = cfg.get("rrb", 0.0)
        mixed = (1 - b) * s2 + b * s1
        top = [top[j] for j in np.argsort(-mixed)]
        hits = top + hits[len(top):]
    return [repo.chunks[i] for i, _ in hits]


def evaluate(sets: list[str], spec: str, detail: bool = False) -> dict:
    cfg = parse(spec)
    rows = []
    for suite in suites(*sets):
        for qi, q in enumerate(suite.queries):
            r = ranked(suite, qi, cfg)
            rows.append({"id": q.id, "rank": first_hit(r, q.expected), "frank": file_hit(r, q.expected),
                         "gap": "vocab_gap" in q.tags, "tags": q.tags, "ndcg": ndcg10(r, q.expected),
                         "top": [f"{c['file']}:{c['start']} {c['name']}" for c in r[:5]]})
    if detail:
        for row in rows:
            if not row["rank"] or row["rank"] > 5:
                print(f"  MISS {row['id']}: " + " | ".join(row["top"][:3]))
    return summarize(spec, rows)


def summarize(spec, rows) -> dict:
    def r_at(rs, k):
        return sum(r is not None and r <= k for r in rs) / max(len(rs), 1)

    ranks = [r["rank"] for r in rows]
    gap = [r["rank"] for r in rows if r["gap"]]
    out = {"n": len(rows), "R@1": r_at(ranks, 1), "R@5": r_at(ranks, 5),
           "MRR": sum(1 / r for r in ranks if r) / len(rows),
           "fileR@5": r_at([r["frank"] for r in rows], 5), "gapR@5": r_at(gap, 5), "ngap": len(gap)}
    out["nDCG@10"] = sum(r["ndcg"] for r in rows) / len(rows)
    print(f"{spec:<64} n={out['n']:3} R@1 {out['R@1']:.2f}  R@5 {out['R@5']:.2f}  MRR {out['MRR']:.2f}  "
          f"fileR@5 {out['fileR@5']:.2f}  nDCG@10 {out['nDCG@10']:.2f}  gap R@5 {out['gapR@5']:.2f} (n={out['ngap']})",
          flush=True)
    if BY:
        parts = []
        for tag in BY:
            sel = [r for r in rows if tag in r["tags"]]
            if sel:
                parts.append(f"{tag} R@5 {r_at([r['rank'] for r in sel], 5):.2f} "
                             f"nDCG {sum(r['ndcg'] for r in sel) / len(sel):.2f} (n={len(sel)})")
        print("      " + " | ".join(parts), flush=True)
    return out


BY: list[str] = []


def ndcg10(ranked: list[dict], expected) -> float:
    """Semble's metric: every expected target found in the top 10 counts, ideal = all targets at the top."""
    import math

    gains = 0.0
    for e in expected:
        r = first_hit(ranked[:10], (e,))
        if r:
            gains += 1 / math.log2(r + 1)
    ideal = sum(1 / math.log2(i + 2) for i in range(min(10, len(expected))))
    return gains / ideal if ideal else 0.0


if __name__ == "__main__":
    sets = sys.argv[1].split(",")
    detail = "--detail" in sys.argv
    for a in sys.argv:
        if a.startswith("--by="):
            BY.extend(a[5:].split(","))
    for spec in [a for a in sys.argv[2:] if not a.startswith("--")]:
        evaluate(sets, spec, detail)
