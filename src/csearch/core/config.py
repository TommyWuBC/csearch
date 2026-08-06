"""Explicit repository and index path configuration."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

INDEX_DIR_NAME = ".csearch"
DB_FILE_NAME = "csearch.db"


@dataclass(frozen=True, slots=True)
class RepoConfig:
    """Resolved repository paths used by the engine."""

    repo_root: Path

    @property
    def db_path(self) -> Path:
        return self.repo_root / INDEX_DIR_NAME / DB_FILE_NAME

    def relative_path(self, path: Path) -> str:
        """Return a repo-relative POSIX path."""

        return path.resolve().relative_to(self.repo_root.resolve()).as_posix()

    @classmethod
    def from_options(cls, repo: Path | str) -> RepoConfig:
        """Build config from an explicit repository root."""

        root = Path(repo).resolve()
        if not root.is_dir():
            raise ValueError(f"repository path does not exist or is not a directory: {root}")
        return cls(repo_root=root)
