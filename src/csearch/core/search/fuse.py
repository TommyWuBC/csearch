"""Reciprocal-rank fusion for hybrid search candidates."""

from __future__ import annotations

from dataclasses import dataclass

RRF_K = 60
CONFIDENCE_FLOOR = 1.0 / (RRF_K + 40)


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
) -> list[FusedHit]:
    """Fuse dense and lexical rankings with RRF.

    The returned ``score`` is normalized relative to the best fused candidate in
    this result set; ``raw_score`` is retained for confidence-floor decisions.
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

    ordered = sorted(totals.items(), key=lambda item: (-item[1], item[0]))
    best_raw_score = ordered[0][1]
    return [
        FusedHit(
            chunk_id=chunk_id,
            raw_score=raw_score,
            score=raw_score / best_raw_score,
            matched_via=sources[chunk_id],
        )
        for chunk_id, raw_score in ordered[:limit]
    ]


def is_confident(hits: list[FusedHit], *, floor: float = CONFIDENCE_FLOOR) -> bool:
    """Return whether the best fused hit clears the configured confidence floor."""

    return bool(hits) and hits[0].raw_score >= floor

