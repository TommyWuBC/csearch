"""Parse configuration values from the environment."""

from __future__ import annotations

import os


def load_settings() -> dict[str, str]:
    """Read application settings from environment variables."""

    return {
        "debug": os.environ.get("APP_DEBUG", "false"),
        "database_url": os.environ.get("DATABASE_URL", "sqlite:///local.db"),
    }


def parse_configuration_from_environment() -> dict[str, str]:
    """Entry point used by integration tests and sample callers."""

    return load_settings()
