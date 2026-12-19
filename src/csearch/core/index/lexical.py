"""Keyword tokenization and FTS5 BM25 lexical retrieval."""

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
_WORD = re.compile(r"[A-Za-z_$][A-Za-z0-9_$]*")
_WORD_PARTS = re.compile(r"[_$]+")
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


# Keyword-search stopwords: the set above plus question filler (the lookup research's tokenizer, 2026-11).
_KEYWORD_STOPWORDS = _STOPWORDS | frozenset(
    "can do does has have i if its our so their them then there this us was we what when which who why will code "
    "function functions logic handle handles handled happen happens get gets make makes".split()
)


@dataclass(frozen=True, slots=True)
class LexicalHit:
    """One BM25 hit from the lexical index."""

    chunk_id: int
    score: float
    name: str
    file_path: str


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


def words(text: str, *, drop_stopwords: bool = False) -> list[str]:
    """Keyword tokens, the same for documents and queries: every word with its counts, plus the camelCase /
    snake_case parts of compound words, lowercased and lightly stemmed (checkCheckoutFields -> checkcheckoutfield,
    check, checkout, field)."""

    tokens: list[str] = []
    for word in _WORD.findall(text):
        parts = [part for part in _WORD_PARTS.split(_CAMEL_BOUNDARY.sub("_", word)) if part]
        for part in [word, *parts] if len(parts) > 1 else parts:
            part = part.casefold()
            if not (drop_stopwords and part in _KEYWORD_STOPWORDS):
                tokens.append(_stem(part))
    return tokens


def _stem(token: str) -> str:
    for suffix in ("ing", "ed", "es", "s"):
        if len(token) > len(suffix) + 3 and token.endswith(suffix):
            return token[: -len(suffix)]
    return token


def build_fts_document(chunk: Chunk) -> str:
    """The FTS text for a chunk: path, name, docstring and the whole code, so BM25 sees term counts and comments."""

    return " ".join(words(f"{chunk.file_path} :: {chunk.name}\n{chunk.docstring}\n{chunk.text}"))


def prepare_fts_query(query: str) -> str | None:
    """Turn a natural-language query into an FTS5 MATCH expression."""

    tokens = dict.fromkeys(words(query, drop_stopwords=True))
    # OR semantics keeps filler words from zeroing out useful hits; quoting makes any pasted text a valid query.
    return " OR ".join(f'"{token}"' for token in tokens) or None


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
