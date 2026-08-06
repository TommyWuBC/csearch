"""Deterministic, non-generative explanations for retrieval matches."""

from __future__ import annotations

from collections.abc import Sequence


def explain_match(matched_via: Sequence[str]) -> str:
    """Turn retrieval provenance into one concise English sentence."""

    sources = set(matched_via)
    reasons: list[str] = []
    if "identifier" in sources:
        reasons.append("an identifier match")
    if "docstring" in sources:
        reasons.append("a documentation match")
    if "lexical" in sources and not sources.intersection({"identifier", "docstring"}):
        reasons.append("matching identifiers or documentation terms")
    if "vector" in sources:
        reasons.append("semantic similarity")
    if "graph" in sources:
        reasons.append("a related code symbol")

    if not reasons:
        return "Matched by hybrid retrieval."
    if len(reasons) == 1:
        joined = reasons[0]
    else:
        joined = ", ".join(reasons[:-1]) + f" and {reasons[-1]}"
    return f"Matched by {joined}."
