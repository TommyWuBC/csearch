"""Configuration helpers for the starter eval repository."""

from __future__ import annotations

import os


def read_environment_settings(prefix: str) -> dict[str, str]:
    """Collect environment variables that share a prefix."""

    return {
        key[len(prefix) :].lower(): value
        for key, value in os.environ.items()
        if key.startswith(prefix)
    }


def coerce_boolean_flag(value: str | None) -> bool:
    """Turn common string values into a boolean flag."""

    if value is None:
        return False
    return value.strip().casefold() in {"1", "true", "yes", "on"}


def load_database_url(default: str = "sqlite:///local.db") -> str:
    """Read the application database connection string."""

    configured = os.environ.get("DATABASE_URL")
    if configured:
        return configured
    return default


def parse_retry_budget(raw_value: str | None, fallback: int = 3) -> int:
    """Parse a retry-count setting with a safe fallback."""

    if raw_value is None:
        return fallback
    try:
        return max(0, int(raw_value))
    except ValueError:
        return fallback

