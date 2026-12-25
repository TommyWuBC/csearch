"""Headless indexing facade."""

from __future__ import annotations

import hashlib
import logging
import os
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from csearch.core.chunker import Chunk, chunk_file, language_for_path
from csearch.core.config import RepoConfig
from csearch.core.index.embedder import Embedder
from csearch.core.index.store import IndexStore
from csearch.core.schema import IndexMeta, OpenCommands, QueryResult, ResultItem
from csearch.core.search.explain import explain_match
from csearch.core.search.fuse import is_confident, reciprocal_rank_fuse
from csearch.core.search.retrieve import TOP_K_PER_LEG, path_weights, retrieve_candidates
from csearch.core.walk import RepoWalker

logger = logging.getLogger(__name__)
QUERY_STALE_SAMPLE_SIZE = 64
# What each chunk vector embeds. Bump it when that text changes: an index embedded the old way is rebuilt once.
EMBEDDING_TEXT = "path-name-v1"


@dataclass(frozen=True, slots=True)
class IndexStats:
    """Summary of one indexing run."""

    files_scanned: int
    files_indexed: int
    files_skipped: int
    files_removed: int
    chunks_embedded: int


@dataclass(frozen=True, slots=True)
class IndexStatus:
    """Snapshot of the current index for one repository."""

    repo_root: str
    index_exists: bool
    db_path: str
    file_count: int
    chunk_count: int
    embedding_model: str | None
    embedding_dims: int | None
    indexed_at: str | None
    stale_files: int


def index_repository(
    config: RepoConfig,
    embedder: Embedder,
    *,
    force: bool = False,
) -> IndexStats:
    """Chunk, embed, and store supported source files under repo_root."""

    config.db_path.parent.mkdir(parents=True, exist_ok=True)
    if not force and not _embedding_text_outdated(config.db_path):
        return _index_into(config.db_path, config, embedder, force=False)
    # A clean rebuild (also the way to move an index to a different embedding model) is built beside the old index
    # and swapped in only once complete, so a failed rebuild keeps the old index and leaves no partial file.
    rebuild = config.db_path.with_name(config.db_path.name + ".rebuild")
    rebuild.unlink(missing_ok=True)
    try:
        stats = _index_into(rebuild, config, embedder, force=True)
    except BaseException:
        rebuild.unlink(missing_ok=True)
        raise
    os.replace(rebuild, config.db_path)
    return stats


def _index_into(db_path: Path, config: RepoConfig, embedder: Embedder, *, force: bool) -> IndexStats:
    walker = RepoWalker(config.repo_root)
    source_files = list(walker.iter_source_files())
    seen_paths: set[str] = set()

    files_indexed = 0
    files_skipped = 0
    chunks_embedded = 0
    pending_files: list[tuple[str, str, list[Chunk]]] = []

    with IndexStore(db_path) as store:
        store.migrate()
        _ensure_embedder_compatible(store, embedder)
        store.record_embedder(embedder)

        for path in source_files:
            rel_path = config.relative_path(path)
            seen_paths.add(rel_path)
            content_hash = file_content_hash(path)
            if not force and store.get_file_hash(rel_path) == content_hash:
                files_skipped += 1
                continue

            try:
                chunks = [_with_relative_path(chunk, rel_path) for chunk in chunk_file(path)]
            except (SyntaxError, UnicodeDecodeError, ValueError, RecursionError) as exc:
                # One unparsable file (e.g. newer Python syntax than this interpreter's) must not abort the index.
                # shortcut: such a file is indexed empty, not searchable; parse Python with tree-sitter if users hit it.
                logger.warning("skipped %s: cannot parse (%s)", rel_path, type(exc).__name__)
                chunks = []

            pending_files.append((rel_path, content_hash, chunks))

        all_texts = [
            embedding_text(chunk)
            for _rel_path, _content_hash, chunks in pending_files
            for chunk in chunks
        ]
        all_vectors = embedder.embed_texts(all_texts) if all_texts else []
        vector_offset = 0
        for rel_path, content_hash, chunks in pending_files:
            next_offset = vector_offset + len(chunks)
            store.replace_file_chunks(
                rel_path,
                chunks,
                file_content_hash=content_hash,
                vectors=all_vectors[vector_offset:next_offset],
                embedding_model=embedder.model_id,
            )
            vector_offset = next_offset
            files_indexed += 1
            chunks_embedded += len(chunks)
            logger.info("indexed %s (%d chunks)", rel_path, len(chunks))

        files_removed = 0
        for indexed_path in store.list_file_paths():
            if indexed_path not in seen_paths:
                store.remove_file(indexed_path)
                files_removed += 1
                logger.info("removed stale index entry for %s", indexed_path)

        store.set_meta("repo_root", str(config.repo_root.resolve()))
        store.set_meta("indexed_at", datetime.now(UTC).replace(microsecond=0).isoformat())
        store.set_meta("embedding_text", EMBEDDING_TEXT)

    return IndexStats(
        files_scanned=len(source_files),
        files_indexed=files_indexed,
        files_skipped=files_skipped,
        files_removed=files_removed,
        chunks_embedded=chunks_embedded,
    )


def get_index_status(config: RepoConfig) -> IndexStatus:
    """Return counts, model identity, and staleness for the repository index."""

    if not config.db_path.is_file():
        return IndexStatus(
            repo_root=str(config.repo_root.resolve()),
            index_exists=False,
            db_path=str(config.db_path.resolve()),
            file_count=0,
            chunk_count=0,
            embedding_model=None,
            embedding_dims=None,
            indexed_at=None,
            stale_files=0,
        )

    with IndexStore(config.db_path) as store:
        store.migrate()
        stale_files = count_stale_files(store, config)
        dims_raw = store.get_meta("embedding_dims")
        return IndexStatus(
            repo_root=str(config.repo_root.resolve()),
            index_exists=True,
            db_path=str(config.db_path.resolve()),
            file_count=store.count_files(),
            chunk_count=store.count_chunks(),
            embedding_model=store.get_meta("embedding_model"),
            embedding_dims=int(dims_raw) if dims_raw is not None else None,
            indexed_at=store.get_meta("indexed_at") or store.latest_indexed_at(),
            stale_files=stale_files,
        )


def query_repository(
    config: RepoConfig,
    embedder: Embedder,
    query: str,
    *,
    limit: int = 5,
) -> QueryResult:
    """Run hybrid retrieval and assemble the v1 query-result schema."""

    if limit <= 0:
        raise ValueError("result limit must be positive")
    if not config.db_path.is_file():
        raise IndexNotFoundError(config.db_path)

    with IndexStore(config.db_path) as store:
        store.migrate()
        _ensure_embedder_compatible(store, embedder)
        if store.count_chunks() == 0:
            raise IndexNotFoundError(config.db_path)
        if store.get_meta("embedding_text") != EMBEDDING_TEXT:
            logger.warning("index was built by an older csearch; run `csearch index --repo %s` to rebuild it",
                           config.repo_root)

        # Deep lists (e.g. `ask`'s 100 candidates) search each leg as deep; the default 5 still uses 40 per leg.
        retrieved = retrieve_candidates(store, embedder, query, limit_per_leg=max(TOP_K_PER_LEG, limit))
        fused_hits = reciprocal_rank_fuse(
            retrieved.dense,
            retrieved.lexical,
            limit=limit,
            weights=path_weights(store, retrieved),
        )

        results: list[ResultItem] = []
        for rank, hit in enumerate(fused_hits, start=1):
            stored = store.get_chunk(hit.chunk_id)
            if stored is None:
                continue
            results.append(chunk_result(config, stored.chunk, rank=rank, score=hit.score, matched_via=hit.matched_via))

        stale_files = count_stale_files(
            store,
            config,
            sample_size=QUERY_STALE_SAMPLE_SIZE,
        )
        if stale_files:
            logger.warning(
                "index may be stale: sampled files include %d changed or missing; "
                "run `csearch index --repo %s`",
                stale_files,
                config.repo_root,
            )
        indexed_at = store.get_meta("indexed_at") or store.latest_indexed_at() or ""
        embedding_model = store.get_meta("embedding_model") or embedder.model_id
        return QueryResult(
            query=query,
            index_meta=IndexMeta(
                repo_root=store.get_meta("repo_root") or str(config.repo_root.resolve()),
                indexed_at=indexed_at,
                embedding_model=embedding_model,
                graph_source="none",
                stale_files=stale_files,
            ),
            results=results,
            no_confident_match=not is_confident(fused_hits),
        )


def count_stale_files(
    store: IndexStore,
    config: RepoConfig,
    *,
    sample_size: int | None = None,
) -> int:
    """Count indexed files whose on-disk content no longer matches the index."""

    file_paths = store.list_file_paths()
    if sample_size is not None:
        if sample_size <= 0:
            raise ValueError("stale-file sample size must be positive")
        file_paths = _even_sample(file_paths, sample_size)
    stale = 0
    for rel_path in file_paths:
        path = config.repo_root / Path(rel_path)
        if not path.is_file():
            stale += 1
            continue
        if store.get_file_hash(rel_path) != file_content_hash(path):
            stale += 1
    return stale


def _even_sample(file_paths: list[str], sample_size: int) -> list[str]:
    if len(file_paths) <= sample_size:
        return file_paths
    return [
        file_paths[index * len(file_paths) // sample_size]
        for index in range(sample_size)
    ]


def file_content_hash(path: Path) -> str:
    """Invalidate older whole-line JS chunks once, leaving Python indexes intact."""

    digest = hashlib.sha256()
    if language_for_path(path) in {"typescript", "tsx", "javascript"}:
        digest.update(b"js-byte-spans-v1\0")
    digest.update(path.read_bytes())
    return digest.hexdigest()


def _ensure_embedder_compatible(store: IndexStore, embedder: Embedder) -> None:
    stored_model = store.get_meta("embedding_model")
    stored_dims = store.get_meta("embedding_dims")
    if stored_model is None and stored_dims is None:
        return
    if stored_model is not None and stored_model != embedder.model_id:
        raise EmbedderMismatchError(stored_model, embedder.model_id)
    if stored_dims is not None and int(stored_dims) != embedder.dims:
        raise EmbedderMismatchError(
            stored_model or "<unknown>",
            embedder.model_id,
            indexed_dims=int(stored_dims),
            requested_dims=embedder.dims,
        )


def embedding_text(chunk: Chunk) -> str:
    """The text a chunk's vector embeds: its path and qualified name, then a docstring kept outside the code (JSDoc),
    then the code. The header tells the model where the code lives; for a small method it is most of the signal."""

    doc = f"{chunk.docstring}\n" if chunk.docstring and chunk.docstring not in chunk.text else ""
    return f"{chunk.file_path} :: {chunk.name}\n{doc}{chunk.text}"


def _embedding_text_outdated(db_path: Path) -> bool:
    """True for an existing index whose vectors embed another text than EMBEDDING_TEXT (before it: the bare code)."""

    if not db_path.is_file():
        return False
    with IndexStore(db_path) as store:
        store.migrate()
        return store.count_chunks() > 0 and store.get_meta("embedding_text") != EMBEDDING_TEXT


def _with_relative_path(chunk, rel_path: str):
    from dataclasses import replace

    return replace(chunk, file_path=rel_path)


class EmbedderMismatchError(RuntimeError):
    """Raised when the requested embedder does not match the indexed model."""

    def __init__(
        self,
        indexed_model: str,
        requested_model: str,
        *,
        indexed_dims: int | None = None,
        requested_dims: int | None = None,
    ) -> None:
        self.indexed_model = indexed_model
        self.requested_model = requested_model
        self.indexed_dims = indexed_dims
        self.requested_dims = requested_dims
        dimension_detail = ""
        if indexed_dims is not None and requested_dims is not None:
            dimension_detail = (
                f" and {indexed_dims} dimensions, but {requested_dims} dimensions "
                "were requested"
            )
        super().__init__(
            "index was built with embedding model "
            f"{indexed_model!r}{dimension_detail}; query requested "
            f"{requested_model!r}. Re-run `csearch index --force` to rebuild the "
            "index with the requested model"
        )


class IndexNotFoundError(RuntimeError):
    """Raised when a query needs an index that does not exist."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        super().__init__(f"no csearch index found at {db_path}; run `csearch index` first")


def chunk_result(config: RepoConfig, chunk: Chunk, *, rank: int, score: float, matched_via: list[str]) -> ResultItem:
    """One stored chunk as a result item of the v1 schema."""

    return ResultItem(
        rank=rank,
        file_path=chunk.file_path,
        start_line=chunk.start_line,
        end_line=chunk.end_line,
        kind=chunk.kind,
        symbol=chunk.name,
        language=language_for_path(chunk.file_path),
        score=round(score, 6),
        matched_via=matched_via,
        explanation=explain_match(matched_via),
        snippet=_snippet(chunk.text),
        open=_open_commands(config, chunk.file_path, chunk.start_line),
        related=[],
    )


def _snippet(text: str) -> str:
    return "\n".join(text.splitlines()[:3])


def _open_commands(config: RepoConfig, file_path: str, start_line: int) -> OpenCommands:
    absolute = config.repo_root / Path(file_path)
    return OpenCommands(
        vscode=f"code -g {absolute}:{start_line}",
        generic=f"{absolute}:{start_line}",
    )
