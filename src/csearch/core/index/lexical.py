"""Identifier splitting and FTS5 BM25 lexical retrieval."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from csearch.core.chunker import Chunk

if TYPE_CHECKING:
    from csearch.core.index.store import IndexStore

# Split camelCase / PascalCase / digit boundaries.
_CAMEL_BOUNDARY = re.compile(
    r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])|(?<=[A-Za-z])(?=[0-9])|(?<=[0-9])(?=[A-Za-z])"
)
_SEPARATORS = re.compile(r"[_\-.]+")
_TOKEN = re.compile(r"[A-Za-z0-9]+")
_COMMENT_LINE = re.compile(r"(?m)^\s*#\s?(.*)$")
_TRIPLE_STRING = re.compile(r'"""[\s\S]*?"""|\'\'\'[\s\S]*?\'\'\'')
_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "how",
        "in",
        "is",
        "it",
        "of",
        "on",
        "or",
        "that",
        "the",
        "to",
        "where",
        "with",
    }
)


@dataclass(frozen=True, slots=True)
class LexicalHit:
    """One BM25 hit from the lexical index."""

    chunk_id: int
    score: float
    name: str
    file_path: str


@dataclass(frozen=True, slots=True)
class FtsDocument:
    """Column values written into chunks_fts."""

    name: str
    identifiers: str
    docstring: str
    comments: str


def split_identifier(identifier: str) -> list[str]:
    """Split one identifier into lowercase lexical tokens.

    Examples:
        checkCheckoutFields → check, checkout, fields
        check_checkout_fields → check, checkout, fields
        HTTPResponse → http, response
        parse-config-v2 → parse, config, v, 2
    """

    if not identifier:
        return []

    tokens: list[str] = []
    for piece in _SEPARATORS.split(identifier):
        if not piece:
            continue
        for camel_part in _CAMEL_BOUNDARY.split(piece):
            if camel_part:
                tokens.append(camel_part.casefold())
    return _unique(tokens)


def split_identifiers(identifiers: Sequence[str]) -> list[str]:
    """Split many identifiers and return unique lowercase tokens."""

    tokens: list[str] = []
    for identifier in identifiers:
        tokens.extend(split_identifier(identifier))
    return _unique(tokens)


def extract_comments(source: str) -> str:
    """Extract #-style comments from source text for FTS (triple-quoted strings skipped)."""

    without_strings = _TRIPLE_STRING.sub(" ", source)
    parts = [match.group(1).strip() for match in _COMMENT_LINE.finditer(without_strings)]
    return " ".join(part for part in parts if part)


def build_fts_document(chunk: Chunk) -> FtsDocument:
    """Build FTS column values: split name/identifiers + docstring + comments."""

    name_tokens: list[str] = []
    for segment in chunk.name.split("."):
        name_tokens.extend(split_identifier(segment))
    name_tokens = _unique(name_tokens)

    identifier_tokens = _unique([*split_identifiers(chunk.identifiers), *name_tokens])

    return FtsDocument(
        name=" ".join(name_tokens),
        identifiers=" ".join(identifier_tokens),
        docstring=chunk.docstring,
        comments=extract_comments(chunk.text),
    )


def prepare_fts_query(query: str) -> str | None:
    """Turn a natural-language query into an FTS5 MATCH expression."""

    tokens: list[str] = []
    for raw_token in _TOKEN.findall(query):
        split_tokens = split_identifier(raw_token) or [raw_token.casefold()]
        tokens.extend(token for token in split_tokens if token not in _STOPWORDS)
    if not tokens:
        return None
    # OR semantics keeps natural-language filler words from zeroing out useful hits.
    return " OR ".join(_unique(tokens))


def search_bm25(
    store: IndexStore,
    query: str,
    *,
    limit: int = 40,
) -> list[LexicalHit]:
    """Return top-k BM25 hits for a natural-language query (lexical-only)."""

    match_query = prepare_fts_query(query)
    if match_query is None:
        return []

    rows = store.search_fts_ranked(match_query, limit=limit)
    return [
        LexicalHit(
            chunk_id=chunk_id,
            score=score,
            name=name,
            file_path=file_path,
        )
        for chunk_id, score, name, file_path in rows
    ]


def _unique(tokens: Sequence[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for token in tokens:
        if not token or token in seen:
            continue
        seen.add(token)
        ordered.append(token)
    return ordered
