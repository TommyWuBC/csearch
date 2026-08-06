"""Dense and lexical retrieval legs for query-time search."""

from __future__ import annotations

from dataclasses import dataclass

from csearch.core.index.embedder import Embedder
from csearch.core.index.lexical import search_bm25
from csearch.core.index.store import IndexStore
from csearch.core.search.fuse import RankedCandidate

TOP_K_PER_LEG = 40


@dataclass(frozen=True, slots=True)
class RetrievedCandidates:
    """Candidate rankings from both retrieval legs."""

    dense: list[RankedCandidate]
    lexical: list[RankedCandidate]


def retrieve_candidates(
    store: IndexStore,
    embedder: Embedder,
    query: str,
    *,
    limit_per_leg: int = TOP_K_PER_LEG,
) -> RetrievedCandidates:
    """Retrieve dense top-k and lexical top-k candidates for a query."""

    query_vector = embedder.embed_texts([query])[0]
    dense = [
        RankedCandidate(chunk_id=chunk_id, rank=rank, matched_via="vector")
        for rank, (chunk_id, _distance) in enumerate(
            store.search_vectors(query_vector, limit=limit_per_leg),
            start=1,
        )
    ]
    lexical = [
        RankedCandidate(chunk_id=hit.chunk_id, rank=rank, matched_via="lexical")
        for rank, hit in enumerate(search_bm25(store, query, limit=limit_per_leg), start=1)
    ]
    return RetrievedCandidates(dense=dense, lexical=lexical)
