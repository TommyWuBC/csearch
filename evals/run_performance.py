"""Measure M2 cold-index and warm-query performance on a real repository."""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import subprocess
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter

from csearch.core.config import RepoConfig
from csearch.core.engine import index_repository, query_repository
from csearch.core.index.embedder import Embedder, create_embedder
from csearch.core.walk import RepoWalker

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RESULT_PATH = PROJECT_ROOT / "evals" / "performance.json"


@dataclass(frozen=True, slots=True)
class PerformanceResult:
    """One reproducible M2 performance measurement."""

    measured_at: str
    repo: str
    revision: str
    machine: str
    source_files: int
    source_lines: int
    chunks: int
    embedding_model: str
    index_seconds: float
    warm_query_ms_p50: float
    index_limit_seconds: float
    query_limit_ms: float
    passed: bool


def measure_performance(
    repo: Path,
    embedder: Embedder,
    query: str,
    *,
    min_lines: int = 50_000,
    index_limit_seconds: float = 900.0,
    query_limit_ms: float = 500.0,
    query_iterations: int = 5,
    revision: str | None = None,
) -> PerformanceResult:
    """Run the M2 benchmark and fail early when the corpus is too small."""

    repo = repo.resolve()
    walker = RepoWalker(repo)
    source_files = list(walker.iter_source_files())
    source_lines = sum(
        len(path.read_text(encoding="utf-8").splitlines()) for path in source_files
    )
    if source_lines < min_lines:
        raise ValueError(
            f"benchmark repo has {source_lines:,} supported source lines; "
            f"at least {min_lines:,} are required"
        )
    config = RepoConfig.from_options(repo)
    if config.db_path.exists():
        raise ValueError(
            f"cold benchmark requires no existing index at {config.db_path}; "
            "use a clean repository checkout"
        )

    started = perf_counter()
    stats = index_repository(config, embedder)
    index_seconds = perf_counter() - started

    query_repository(config, embedder, query)
    timings: list[float] = []
    for _ in range(query_iterations):
        started = perf_counter()
        query_repository(config, embedder, query)
        timings.append((perf_counter() - started) * 1_000)
    query_p50 = statistics.median(timings)

    passed = index_seconds < index_limit_seconds and query_p50 < query_limit_ms
    return PerformanceResult(
        measured_at=datetime.now(UTC).replace(microsecond=0).isoformat(),
        repo=repo.name,
        revision=revision or _git_revision(repo),
        machine=platform.platform(),
        source_files=stats.files_scanned,
        source_lines=source_lines,
        chunks=stats.chunks_embedded,
        embedding_model=embedder.model_id,
        index_seconds=round(index_seconds, 3),
        warm_query_ms_p50=round(query_p50, 3),
        index_limit_seconds=index_limit_seconds,
        query_limit_ms=query_limit_ms,
        passed=passed,
    )


def write_result(result: PerformanceResult, path: Path = DEFAULT_RESULT_PATH) -> Path:
    """Write generated benchmark evidence consumed by the eval report."""

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(asdict(result), indent=2) + "\n", encoding="utf-8")
    return path


def _git_revision(repo: Path) -> str:
    completed = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"],
        capture_output=True,
        check=False,
        text=True,
    )
    return completed.stdout.strip() if completed.returncode == 0 else "unknown"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--query", default="request validation and dependency injection")
    parser.add_argument("--embedder", default="local")
    parser.add_argument("--result", type=Path, default=DEFAULT_RESULT_PATH)
    parser.add_argument("--min-lines", type=int, default=50_000)
    parser.add_argument("--index-limit-seconds", type=float, default=900.0)
    parser.add_argument("--query-limit-ms", type=float, default=500.0)
    parser.add_argument("--revision")
    args = parser.parse_args()

    result = measure_performance(
        args.repo,
        create_embedder(args.embedder),
        args.query,
        min_lines=args.min_lines,
        index_limit_seconds=args.index_limit_seconds,
        query_limit_ms=args.query_limit_ms,
        revision=args.revision,
    )
    path = write_result(result, args.result)
    print(f"Wrote {path}")
    if not result.passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
