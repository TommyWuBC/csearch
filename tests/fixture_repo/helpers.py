"""Small helpers for the fixture repository."""

from __future__ import annotations


def format_greeting(name: str) -> str:
    """Return a friendly greeting string."""

    cleaned = name.strip()
    if not cleaned:
        raise ValueError("name must not be empty")
    return f"hello, {cleaned}"


def normalize_token(value: str) -> str:
    """Normalize a token for lexical lookup tests."""

    return value.casefold().replace("-", "_")
