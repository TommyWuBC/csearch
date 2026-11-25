"""Repository file discovery with basic gitignore support."""

from __future__ import annotations

import fnmatch
from collections.abc import Iterator
from pathlib import Path

from csearch.core.chunker import registered_suffixes

_ALWAYS_IGNORED_DIRS = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        ".venv",
        "__pycache__",
        ".pytest_cache",
        ".ruff_cache",
        ".uv-cache",
        ".uv-python",
        "build",
        "coverage",
        "dist",
        "node_modules",
        "vendor",
        ".csearch",
        "graphify-out",
    }
)
_ALWAYS_IGNORED_FILES = frozenset(
    {
        "bun.lock",
        "package-lock.json",
        "pnpm-lock.yaml",
        "poetry.lock",
        "uv.lock",
        "yarn.lock",
    }
)
_ALWAYS_IGNORED_PATTERNS = ("*.min.js",)


def _matches_pattern(relative_posix: str, pattern: str) -> bool:
    if pattern.endswith("/"):
        prefix = pattern.rstrip("/")
        return relative_posix == prefix or relative_posix.startswith(f"{prefix}/")
    if "/" in pattern:
        return fnmatch.fnmatch(relative_posix, pattern)
    return fnmatch.fnmatch(relative_posix, pattern) or fnmatch.fnmatch(
        relative_posix, f"**/{pattern}"
    )


class RepoWalker:
    """Walk supported source files under a repo root, skipping ignored paths."""

    def __init__(self, repo_root: Path) -> None:
        self.repo_root = repo_root.resolve()
        self._patterns = _load_gitignore_patterns(self.repo_root)

    def iter_python_files(self) -> Iterator[Path]:
        """Yield absolute paths to indexable Python files."""

        for path in self.iter_source_files():
            if path.suffix.casefold() == ".py":
                yield path

    def iter_source_files(self) -> Iterator[Path]:
        """Yield absolute paths supported by the language registry."""

        suffixes = registered_suffixes()
        for path in sorted(self.repo_root.rglob("*")):
            if not path.is_file():
                continue
            if path.suffix.casefold() not in suffixes:
                continue
            relative = path.relative_to(self.repo_root)
            if self._is_ignored(relative):
                continue
            yield path

    def _is_ignored(self, relative: Path) -> bool:
        parts = relative.parts
        if any(part in _ALWAYS_IGNORED_DIRS for part in parts):
            return True
        if relative.name in _ALWAYS_IGNORED_FILES:
            return True
        relative_posix = relative.as_posix()
        if any(fnmatch.fnmatch(relative.name, pattern) for pattern in _ALWAYS_IGNORED_PATTERNS):
            return True
        for pattern in self._patterns:
            if _matches_pattern(relative_posix, pattern):
                return True
        return False


def _load_gitignore_patterns(repo_root: Path) -> tuple[str, ...]:
    gitignore = repo_root / ".gitignore"
    if not gitignore.is_file():
        return ()
    patterns: list[str] = []
    for raw_line in gitignore.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("!"):
            continue
        patterns.append(line)
    return tuple(patterns)
