"""Reciprocal-rank fusion for hybrid search candidates."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass

RRF_K = 60
CONFIDENCE_FLOOR = 1.0 / (RRF_K + 40)

# Same rules as the lookup research (experiments/2026-11-research/lib.py path_prior).
_TEST = re.compile(
    r"(?:^|/)(?:tests?|__tests__|spec|testing|e2e|cypress|playwright|test_utils|testutils)(?:/|$)|"
    r"(?:^|/)test_[^/]*\.py$|[^/]*_tests?\.py$|\.(?:test|spec)\.[cm]?[jt]sx?$|(?:^|/)conftest\.py$"
)
_OTHER = re.compile(
    r"(?:^|/)(?:_?examples?|docs?|docs?_src|compat|_compat|legacy|benchmarks?|asv_bench|scripts|"
    r"fixtures?|__fixtures__|__mocks__|playground|sandbox)(?:/|$)"
)
_GENERATED = re.compile(r"(?:^|/)(?:generated|__generated__)(?:/|$)|\.generated\.[jt]sx?$")


def path_prior(file_path: str) -> float:
    """Ranking weight by path: tests, examples, docs and generated code rarely answer 'where is X'."""

    if _TEST.search(file_path) or _OTHER.search(file_path) or _GENERATED.search(file_path):
        return 0.3
    if file_path.endswith(".d.ts") or file_path.rsplit("/", 1)[-1] in ("__init__.py", "index.ts", "index.js"):
        return 0.6
    return 1.0


@dataclass(frozen=True, slots=True)
class RankedCandidate:
    """One candidate from a retrieval leg."""

    chunk_id: int
    rank: int
    matched_via: str


@dataclass(frozen=True, slots=True)
class FusedHit:
    """One RRF-fused hit."""

    chunk_id: int
    raw_score: float
    score: float
    matched_via: list[str]


def reciprocal_rank_fuse(
    dense: list[RankedCandidate],
    lexical: list[RankedCandidate],
    *,
    limit: int,
    k: int = RRF_K,
    weights: Mapping[int, float] | None = None,
) -> list[FusedHit]:
    """Fuse dense and lexical rankings with RRF.

    ``weights`` (chunk id -> multiplier, default 1.0) reorders candidates, e.g. by
    ``path_prior``. The returned ``score`` is the weighted score normalized to the best
    candidate in this result set; ``raw_score`` stays the unweighted RRF match strength
    for confidence-floor decisions.
    """

    if limit <= 0:
        return []

    totals: dict[int, float] = {}
    sources: dict[int, list[str]] = {}

    for candidate in [*dense, *lexical]:
        totals[candidate.chunk_id] = totals.get(candidate.chunk_id, 0.0) + (
            1.0 / (k + candidate.rank)
        )
        current_sources = sources.setdefault(candidate.chunk_id, [])
        if candidate.matched_via not in current_sources:
            current_sources.append(candidate.matched_via)

    if not totals:
        return []

    weighted = {cid: raw * (weights or {}).get(cid, 1.0) for cid, raw in totals.items()}
    # Swapped ranks give identical RRF. Use keyword rank within those ties,
    # without preferring lexical-only hits over vector-only vocabulary gaps.
    dense_ids = {hit.chunk_id for hit in dense}
    shared_rank = {hit.chunk_id: hit.rank for hit in lexical if hit.chunk_id in dense_ids}
    ordered = sorted(
        totals.items(),
        key=lambda item: (-weighted[item[0]], shared_rank.get(item[0], float("inf")), item[0]),
    )
    best = weighted[ordered[0][0]]
    return [
        FusedHit(
            chunk_id=chunk_id,
            raw_score=raw_score,
            score=weighted[chunk_id] / best,
            matched_via=sources[chunk_id],
        )
        for chunk_id, raw_score in ordered[:limit]
    ]


def is_confident(hits: list[FusedHit], *, floor: float = CONFIDENCE_FLOOR) -> bool:
    """Return whether the strongest returned match clears the configured confidence floor."""

    return any(hit.raw_score >= floor for hit in hits)

