"""Shared chunk model and language registry for source chunkers."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TypeAlias


@dataclass(frozen=True, slots=True)
class Chunk:
    """A source span ready to index."""

    file_path: str
    start_line: int
    end_line: int
    kind: str
    name: str
    text: str
    docstring: str
    identifiers: tuple[str, ...]
    content_hash: str


Chunker: TypeAlias = Callable[[str | Path, str], list[Chunk]]

_REGISTRY: dict[str, Chunker] = {}
_SUFFIXES: dict[str, str] = {}


def register_language(
    language: str,
    chunker: Chunker,
    *,
    suffixes: tuple[str, ...] = (),
) -> None:
    """Register a source chunker for a language name."""

    normalized = language.casefold()
    if not normalized:
        raise ValueError("language must not be empty")
    _REGISTRY[normalized] = chunker
    for suffix in suffixes:
        normalized_suffix = suffix.casefold()
        if not normalized_suffix.startswith("."):
            raise ValueError(f"file suffix must start with '.': {suffix}")
        _SUFFIXES[normalized_suffix] = normalized


def get_chunker(language: str) -> Chunker:
    """Return the registered chunker for a language."""

    normalized = language.casefold()
    try:
        return _REGISTRY[normalized]
    except KeyError as exc:
        raise KeyError(f"no chunker registered for language: {language}") from exc


def chunk_source(language: str, file_path: str | Path, source: str) -> list[Chunk]:
    """Chunk source text using a registered language chunker."""

    return get_chunker(language)(file_path, source)


def language_for_path(file_path: str | Path) -> str:
    """Return the registered language for a source file suffix."""

    suffix = Path(file_path).suffix.casefold()
    try:
        return _SUFFIXES[suffix]
    except KeyError as exc:
        raise KeyError(f"no language registered for file suffix: {suffix or '<none>'}") from exc


def chunk_file(file_path: str | Path) -> list[Chunk]:
    """Read a source file and dispatch it through the suffix registry."""

    path = Path(file_path)
    return chunk_source(language_for_path(path), path, path.read_text(encoding="utf-8"))


def registered_suffixes() -> frozenset[str]:
    """Return file suffixes accepted by the chunker registry."""

    return frozenset(_SUFFIXES)
