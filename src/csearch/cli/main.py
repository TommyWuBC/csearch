"""Typer CLI entrypoints."""

from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path
from typing import Annotated

import typer

from csearch.core.config import RepoConfig
from csearch.core.engine import (
    EmbedderMismatchError,
    IndexNotFoundError,
    get_index_status,
    index_repository,
    query_repository,
)
from csearch.core.index.embedder import LocalEmbedder, create_embedder
from csearch.core.index.store import sqlite_vec_version

app = typer.Typer(add_completion=False, no_args_is_help=True)

VerboseOption = Annotated[
    int,
    typer.Option(
        "-v",
        "--verbose",
        count=True,
        help="Increase log verbosity (-v INFO, -vv DEBUG).",
    ),
]


def run() -> None:
    """Console script entrypoint."""

    app()


def configure_logging(verbose: int) -> None:
    """Send logs to stderr only."""

    level = logging.WARNING
    if verbose == 1:
        level = logging.INFO
    elif verbose >= 2:
        level = logging.DEBUG
    logging.basicConfig(
        level=level,
        format="%(levelname)s: %(message)s",
        stream=sys.stderr,
        force=True,
    )


def detect_repo_root(start: Path | None = None) -> Path:
    """Detect the git root from cwd, or fall back to the resolved start path."""

    current = (start or Path.cwd()).resolve()
    if current.is_file():
        current = current.parent
    for candidate in (current, *current.parents):
        if (candidate / ".git").is_dir():
            return candidate
    return current


def resolve_repo_option(repo: Path | None) -> Path:
    """Resolve CLI repo option; cwd dependence stays at the CLI boundary."""

    if repo is not None:
        return repo.resolve()
    return detect_repo_root(Path.cwd())


@app.command()
def index(
    repo: Annotated[
        Path | None,
        typer.Option("--repo", help="Repository root to index (defaults to git root of cwd)."),
    ] = None,
    force: Annotated[bool, typer.Option("--force", help="Rebuild the index from scratch (also moves it to a new embedding model).")] = False,
    embedder: Annotated[
        str,
        typer.Option("--embedder", help="Embedder spec: local or api:NAME."),
    ] = "local",
    verbose: VerboseOption = 0,
) -> None:
    """Build or update the local search index."""

    configure_logging(verbose)
    try:
        config = RepoConfig.from_options(resolve_repo_option(repo))
        stats = index_repository(config, create_embedder(embedder), force=force)
    except EmbedderMismatchError as exc:
        logging.getLogger(__name__).error("%s", exc)
        raise typer.Exit(code=4) from exc
    except (ValueError, NotImplementedError) as exc:
        logging.getLogger(__name__).error("%s", exc)
        raise typer.Exit(code=1) from exc

    logging.getLogger(__name__).info(
        "indexed %d files, %d chunks embedded (%d skipped, %d removed)",
        stats.files_indexed,
        stats.chunks_embedded,
        stats.files_skipped,
        stats.files_removed,
    )


@app.command()
def status(
    repo: Annotated[
        Path | None,
        typer.Option("--repo", help="Repository root to inspect (defaults to git root of cwd)."),
    ] = None,
    as_json: Annotated[bool, typer.Option("--json", help="Emit machine-readable JSON.")] = False,
    verbose: VerboseOption = 0,
) -> None:
    """Show index counts, model identity, and staleness."""

    configure_logging(verbose)
    try:
        config = RepoConfig.from_options(resolve_repo_option(repo))
        snapshot = get_index_status(config)
    except ValueError as exc:
        logging.getLogger(__name__).error("%s", exc)
        raise typer.Exit(code=1) from exc

    if as_json:
        typer.echo(json.dumps(_status_payload(snapshot), indent=2))
        return

    if not snapshot.index_exists:
        typer.echo("No index found. Run `csearch index --repo <path>` first.")
        return

    typer.echo(f"repo: {snapshot.repo_root}")
    typer.echo(f"index: {snapshot.db_path}")
    typer.echo(f"files: {snapshot.file_count}")
    typer.echo(f"chunks: {snapshot.chunk_count}")
    typer.echo(f"embedding_model: {snapshot.embedding_model}")
    typer.echo(f"embedding_dims: {snapshot.embedding_dims}")
    typer.echo(f"indexed_at: {snapshot.indexed_at}")
    typer.echo(f"stale_files: {snapshot.stale_files}")


@app.command()
def query(
    text: Annotated[str, typer.Argument(help="Natural-language search query.")],
    repo: Annotated[
        Path | None,
        typer.Option("--repo", help="Repository root to query (defaults to git root of cwd)."),
    ] = None,
    limit: Annotated[
        int,
        typer.Option("-n", help="Maximum number of results to return."),
    ] = 5,
    as_json: Annotated[bool, typer.Option("--json", help="Emit machine-readable JSON.")] = False,
    no_graph: Annotated[
        bool,
        typer.Option("--no-graph", help="Disable graph enhancement when available."),
    ] = False,
    embedder: Annotated[
        str,
        typer.Option("--embedder", help="Embedder spec: local or api:NAME."),
    ] = "local",
    verbose: VerboseOption = 0,
) -> None:
    """Search the index with hybrid vector + lexical retrieval."""

    del no_graph
    configure_logging(verbose)
    try:
        config = RepoConfig.from_options(resolve_repo_option(repo))
        result = query_repository(
            config,
            create_embedder(embedder),
            text,
            limit=limit,
        )
    except EmbedderMismatchError as exc:
        logging.getLogger(__name__).error("%s", exc)
        raise typer.Exit(code=4) from exc
    except IndexNotFoundError as exc:
        logging.getLogger(__name__).error("%s", exc)
        raise typer.Exit(code=2) from exc
    except (ValueError, NotImplementedError) as exc:
        logging.getLogger(__name__).error("%s", exc)
        raise typer.Exit(code=1) from exc

    if as_json:
        typer.echo(result.model_dump_json(indent=2))
        return

    if result.no_confident_match:
        typer.secho("No confident match.", fg=typer.colors.YELLOW)
    for item in result.results:
        typer.secho(
            f"{item.file_path}:{item.start_line}-{item.end_line}",
            fg=typer.colors.CYAN,
        )


@app.command()
def ask(
    text: Annotated[str, typer.Argument(help="The question, ideally the user's whole message.")],
    repo: Annotated[
        Path | None,
        typer.Option("--repo", help="Repository root to query (defaults to git root of cwd)."),
    ] = None,
    limit: Annotated[int, typer.Option("-n", help="Number of results, 1 to 5.")] = 5,
    as_json: Annotated[bool, typer.Option("--json", help="Emit machine-readable JSON.")] = False,
    embedder: Annotated[
        str,
        typer.Option("--embedder", help="Embedder spec: local or api:NAME."),
    ] = "local",
    verbose: VerboseOption = 0,
) -> None:
    """Search, then let Claude (via the `claude` CLI) pick and order the best results. Opt-in; uses your
    Claude Code login. Falls back to plain search results if Claude is unavailable."""

    from csearch.ask import ask_repository

    configure_logging(verbose)
    try:
        config = RepoConfig.from_options(resolve_repo_option(repo))
        result = ask_repository(config, create_embedder(embedder), text, limit=limit)
    except EmbedderMismatchError as exc:
        logging.getLogger(__name__).error("%s", exc)
        raise typer.Exit(code=4) from exc
    except IndexNotFoundError as exc:
        logging.getLogger(__name__).error("%s", exc)
        raise typer.Exit(code=2) from exc
    except (ValueError, NotImplementedError) as exc:
        logging.getLogger(__name__).error("%s", exc)
        raise typer.Exit(code=1) from exc

    if as_json:
        typer.echo(result.model_dump_json(indent=2))
        return
    for item in result.results:
        typer.secho(f"{item.file_path}:{item.start_line}-{item.end_line}", fg=typer.colors.CYAN)


@app.command()
def doctor(
    as_json: Annotated[bool, typer.Option("--json", help="Emit machine-readable JSON.")] = False,
) -> None:
    """Check the local runtime, model cache, and current repository index."""

    configure_logging(0)
    checks = _doctor_checks(detect_repo_root(Path.cwd()))
    ok = all(check["status"] != "fail" for check in checks)
    if as_json:
        typer.echo(json.dumps({"ok": ok, "checks": checks}, indent=2))
    else:
        colors = {
            "pass": typer.colors.GREEN,
            "warn": typer.colors.YELLOW,
            "fail": typer.colors.RED,
        }
        for check in checks:
            status = str(check["status"])
            typer.secho(
                f"{status.upper():4} {check['name']}: {check['detail']}",
                fg=colors[status],
            )
    if not ok:
        raise typer.Exit(code=1)


def _status_payload(snapshot) -> dict[str, object]:
    return {
        "repo_root": snapshot.repo_root,
        "index_exists": snapshot.index_exists,
        "db_path": snapshot.db_path,
        "file_count": snapshot.file_count,
        "chunk_count": snapshot.chunk_count,
        "embedding_model": snapshot.embedding_model,
        "embedding_dims": snapshot.embedding_dims,
        "indexed_at": snapshot.indexed_at,
        "stale_files": snapshot.stale_files,
    }


def _doctor_checks(repo_root: Path) -> list[dict[str, str]]:
    checks = [
        _python_check(),
        _sqlite_vec_check(),
        _model_cache_check(),
    ]
    try:
        snapshot = get_index_status(RepoConfig.from_options(repo_root))
    except (RuntimeError, ValueError) as exc:
        checks.append(_check("index", "fail", f"cannot read index: {exc}"))
        return checks

    if snapshot.index_exists:
        checks.append(
            _check(
                "index",
                "pass",
                f"{snapshot.file_count} files / {snapshot.chunk_count} chunks",
            )
        )
    else:
        checks.append(
            _check("index", "warn", "not found; run `csearch index --repo <path>`")
        )

    if snapshot.embedding_model and snapshot.embedding_model.startswith("api:"):
        checks.append(_api_key_check(snapshot.embedding_model))
    return checks


def _python_check() -> dict[str, str]:
    version = sys.version_info
    detail = f"Python {version.major}.{version.minor}.{version.micro}"
    if version >= (3, 11):
        return _check("python", "pass", detail)
    return _check("python", "fail", f"{detail}; install Python 3.11 or newer")


def _sqlite_vec_check() -> dict[str, str]:
    try:
        version = sqlite_vec_version()
    except Exception as exc:
        return _check("sqlite_vec", "fail", f"failed to load: {exc}")
    return _check("sqlite_vec", "pass", f"version {version}")


def _model_cache_check() -> dict[str, str]:
    from huggingface_hub.constants import HF_HUB_CACHE

    model_id = LocalEmbedder().model_id
    cache_dir = Path(HF_HUB_CACHE) / f"models--{model_id.replace('/', '--')}"
    if cache_dir.is_dir():
        return _check("model_cache", "pass", f"{model_id} is cached")
    return _check(
        "model_cache",
        "warn",
        f"{model_id} is not cached; the first index run will download it",
    )


def _api_key_check(model_id: str) -> dict[str, str]:
    provider = model_id.removeprefix("api:").split(":", 1)[0].casefold()
    key_name = {
        "openai": "OPENAI_API_KEY",
        "voyage": "VOYAGE_API_KEY",
    }.get(provider, f"{provider.upper()}_API_KEY")
    if os.environ.get(key_name):
        return _check("api_key", "pass", f"{key_name} is set for {model_id}")
    return _check("api_key", "fail", f"{key_name} is required by indexed model {model_id}")


def _check(name: str, status: str, detail: str) -> dict[str, str]:
    return {"name": name, "status": status, "detail": detail}
