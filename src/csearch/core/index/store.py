"""SQLite-backed index storage."""

from __future__ import annotations

import json
import re
import sqlite3
import struct
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Self

import sqlite_vec

from csearch.core.chunker import Chunk
from csearch.core.index.embedder import Embedder, Embedding
from csearch.core.index.lexical import build_fts_document

SCHEMA_VERSION = 3
_VECTOR_DIMENSION_RE = re.compile(r"embedding\s+float\[(\d+)\]", re.IGNORECASE)


def sqlite_vec_version() -> str:
    """Load sqlite-vec in memory and return its runtime version."""

    connection = sqlite3.connect(":memory:")
    try:
        connection.enable_load_extension(True)
        sqlite_vec.load(connection)
        connection.enable_load_extension(False)
        row = connection.execute("SELECT vec_version()").fetchone()
        return str(row[0])
    finally:
        connection.close()


@dataclass(frozen=True, slots=True)
class StoredChunk:
    """A chunk row with its database id."""

    id: int
    chunk: Chunk


class IndexStore:
    """Owns csearch's SQLite schema and persistence operations."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = db_path
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._load_vector_extension()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def close(self) -> None:
        """Close the underlying SQLite connection."""

        self._conn.close()

    def migrate(self) -> None:
        """Apply all known schema migrations."""

        version = self._conn.execute("PRAGMA user_version").fetchone()[0]
        if version > SCHEMA_VERSION:
            raise RuntimeError(
                f"database schema version {version} is newer than supported {SCHEMA_VERSION}"
            )
        if version < 1:
            self._migrate_v1()
        if version < 2:
            self._migrate_v2()
        if version < 3:
            self._migrate_v3()
        if version < SCHEMA_VERSION:
            self._conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        self._conn.commit()

    def set_meta(self, key: str, value: str) -> None:
        """Set one metadata key."""

        with self._conn:
            self._conn.execute(
                """
                INSERT INTO meta(key, value)
                VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, value),
            )

    def get_meta(self, key: str) -> str | None:
        """Get one metadata value."""

        row = self._conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        if row is None:
            return None
        return str(row["value"])

    def all_meta(self) -> dict[str, str]:
        """Return every metadata key/value."""

        rows = self._conn.execute("SELECT key, value FROM meta ORDER BY key").fetchall()
        return {str(row["key"]): str(row["value"]) for row in rows}

    def record_embedder(self, embedder: Embedder) -> None:
        """Record embedder identity in the metadata table."""

        with self._conn:
            self._ensure_vector_table(embedder.dims)
            self._conn.execute(
                """
                INSERT INTO meta(key, value)
                VALUES ('embedding_model', ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (embedder.model_id,),
            )
            self._conn.execute(
                """
                INSERT INTO meta(key, value)
                VALUES ('embedding_dims', ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (str(embedder.dims),),
            )

    def upsert_file(self, file_path: str, content_hash: str) -> None:
        """Insert or update file-level index metadata."""

        with self._conn:
            self._conn.execute(
                """
                INSERT INTO files(file_path, content_hash)
                VALUES (?, ?)
                ON CONFLICT(file_path) DO UPDATE
                SET content_hash = excluded.content_hash,
                    indexed_at = CURRENT_TIMESTAMP
                """,
                (file_path, content_hash),
            )

    def replace_file_chunks(
        self,
        file_path: str,
        chunks: Sequence[Chunk],
        *,
        file_content_hash: str | None = None,
        vectors: Sequence[Embedding] | None = None,
        embedding_model: str | None = None,
    ) -> list[int]:
        """Replace all chunks for one file, optionally storing vectors too."""

        if vectors is not None and len(vectors) != len(chunks):
            raise ValueError("vectors length must match chunks length")
        if vectors is not None and embedding_model is None:
            raise ValueError("embedding_model is required when vectors are provided")

        content_hash = file_content_hash or _combined_hash(chunk.content_hash for chunk in chunks)
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO files(file_path, content_hash)
                VALUES (?, ?)
                ON CONFLICT(file_path) DO UPDATE
                SET content_hash = excluded.content_hash,
                    indexed_at = CURRENT_TIMESTAMP
                """,
                (file_path, content_hash),
            )

            old_ids = [
                int(row["id"])
                for row in self._conn.execute(
                    "SELECT id FROM chunks WHERE file_path = ?",
                    (file_path,),
                )
            ]
            if old_ids:
                placeholders = ", ".join("?" for _ in old_ids)
                self._conn.execute(
                    f"DELETE FROM chunks_fts WHERE chunk_id IN ({placeholders})",
                    old_ids,
                )
                self._delete_vectors(old_ids)
            self._conn.execute("DELETE FROM chunks WHERE file_path = ?", (file_path,))

            inserted_ids: list[int] = []
            for index, chunk in enumerate(chunks):
                row_id = self._insert_chunk(chunk)
                inserted_ids.append(row_id)
                self._insert_chunk_fts(row_id, chunk)
                if vectors is not None:
                    self._insert_vector(row_id, vectors[index], embedding_model)

        return inserted_ids

    def list_chunks(self, file_path: str | None = None) -> list[StoredChunk]:
        """List stored chunks in source order."""

        if file_path is None:
            rows = self._conn.execute(
                """
                SELECT * FROM chunks
                ORDER BY file_path, start_line, end_line, id
                """
            ).fetchall()
        else:
            rows = self._conn.execute(
                """
                SELECT * FROM chunks
                WHERE file_path = ?
                ORDER BY start_line, end_line, id
                """,
                (file_path,),
            ).fetchall()
        return [_stored_chunk_from_row(row) for row in rows]

    def get_chunk(self, chunk_id: int) -> StoredChunk | None:
        """Return one stored chunk by database id."""

        row = self._conn.execute(
            """
            SELECT * FROM chunks
            WHERE id = ?
            """,
            (chunk_id,),
        ).fetchone()
        if row is None:
            return None
        return _stored_chunk_from_row(row)

    def get_vector(self, chunk_id: int) -> Embedding | None:
        """Return a stored vector by chunk id."""

        dims = self._vector_table_dims()
        if dims is None:
            return None
        row = self._conn.execute(
            "SELECT embedding FROM vectors WHERE rowid = ?",
            (chunk_id,),
        ).fetchone()
        if row is None:
            return None
        return _decode_vector(row["embedding"], dims)

    def search_vectors(
        self,
        vector: Embedding,
        *,
        limit: int = 40,
    ) -> list[tuple[int, float]]:
        """Return (chunk_id, distance) nearest-neighbor matches via sqlite-vec."""

        dims = self._vector_table_dims()
        if dims is None:
            return []
        if len(vector) != dims:
            raise ValueError(
                f"query vector has {len(vector)} dimensions, but the index has {dims}"
            )
        rows = self._conn.execute(
            """
            SELECT rowid AS chunk_id, distance
            FROM vectors
            WHERE embedding MATCH ? AND k = ?
            ORDER BY distance
            """,
            (_encode_vector(vector), limit),
        ).fetchall()
        return [(int(row["chunk_id"]), float(row["distance"])) for row in rows]

    def search_fts(self, query: str, *, limit: int = 10) -> list[int]:
        """Return chunk ids matching the FTS table."""

        return [chunk_id for chunk_id, *_ in self.search_fts_ranked(query, limit=limit)]

    def search_fts_ranked(
        self,
        query: str,
        *,
        limit: int = 10,
    ) -> list[tuple[int, float, str, str]]:
        """Return (chunk_id, bm25_score, name, file_path) ranked by BM25."""

        rows = self._conn.execute(
            """
            SELECT
                chunks_fts.chunk_id AS chunk_id,
                bm25(chunks_fts) AS score,
                chunks.name AS name,
                chunks.file_path AS file_path
            FROM chunks_fts
            JOIN chunks ON chunks.id = chunks_fts.chunk_id
            WHERE chunks_fts MATCH ?
            ORDER BY score
            LIMIT ?
            """,
            (query, limit),
        ).fetchall()
        return [
            (int(row["chunk_id"]), float(row["score"]), str(row["name"]), str(row["file_path"]))
            for row in rows
        ]

    def table_names(self) -> set[str]:
        """Return SQLite table names, useful for migration tests."""

        rows = self._conn.execute(
            """
            SELECT name FROM sqlite_master
            WHERE type IN ('table', 'virtual table')
            """
        ).fetchall()
        return {str(row["name"]) for row in rows}

    def get_file_hash(self, file_path: str) -> str | None:
        """Return the stored content hash for one indexed file."""

        row = self._conn.execute(
            "SELECT content_hash FROM files WHERE file_path = ?",
            (file_path,),
        ).fetchone()
        if row is None:
            return None
        return str(row["content_hash"])

    def list_file_paths(self) -> list[str]:
        """Return every indexed file path."""

        rows = self._conn.execute("SELECT file_path FROM files ORDER BY file_path").fetchall()
        return [str(row["file_path"]) for row in rows]

    def remove_file(self, file_path: str) -> None:
        """Delete one file and all of its chunks from the index."""

        with self._conn:
            old_ids = [
                int(row["id"])
                for row in self._conn.execute(
                    "SELECT id FROM chunks WHERE file_path = ?",
                    (file_path,),
                )
            ]
            if old_ids:
                placeholders = ", ".join("?" for _ in old_ids)
                self._conn.execute(
                    f"DELETE FROM chunks_fts WHERE chunk_id IN ({placeholders})",
                    old_ids,
                )
                self._delete_vectors(old_ids)
            self._conn.execute("DELETE FROM chunks WHERE file_path = ?", (file_path,))
            self._conn.execute("DELETE FROM files WHERE file_path = ?", (file_path,))

    def document_frequencies(self, terms: Sequence[str]) -> dict[str, int]:
        """How many chunks contain each keyword-index term (terms in no chunk are left out)."""

        if not terms:
            return {}
        self._conn.execute("CREATE VIRTUAL TABLE IF NOT EXISTS temp.chunks_vocab USING fts5vocab(main, chunks_fts, row)")
        marks = ",".join("?" * len(terms))
        rows = self._conn.execute(f"SELECT term, doc FROM temp.chunks_vocab WHERE term IN ({marks})", list(terms))
        return {str(row["term"]): int(row["doc"]) for row in rows}

    def count_chunks(self) -> int:
        """Return the number of stored chunks."""

        row = self._conn.execute("SELECT COUNT(*) AS count FROM chunks").fetchone()
        return int(row["count"])

    def count_files(self) -> int:
        """Return the number of indexed files."""

        row = self._conn.execute("SELECT COUNT(*) AS count FROM files").fetchone()
        return int(row["count"])

    def latest_indexed_at(self) -> str | None:
        """Return the most recent file indexed_at timestamp."""

        row = self._conn.execute("SELECT MAX(indexed_at) AS indexed_at FROM files").fetchone()
        if row is None or row["indexed_at"] is None:
            return None
        return str(row["indexed_at"])

    def _migrate_v1(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS files (
                file_path TEXT PRIMARY KEY,
                content_hash TEXT NOT NULL,
                indexed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS chunks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                file_path TEXT NOT NULL REFERENCES files(file_path) ON DELETE CASCADE,
                start_line INTEGER NOT NULL,
                end_line INTEGER NOT NULL,
                kind TEXT NOT NULL,
                name TEXT NOT NULL,
                text TEXT NOT NULL,
                docstring TEXT NOT NULL,
                identifiers_json TEXT NOT NULL,
                content_hash TEXT NOT NULL
            );

            CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
                chunk_id UNINDEXED,
                name,
                identifiers,
                docstring,
                comments
            );

            CREATE TABLE IF NOT EXISTS meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """
        )

    def _migrate_v2(self) -> None:
        self._conn.execute("DROP TABLE IF EXISTS vectors")  # its keyword table is rebuilt by v3

    def _migrate_v3(self) -> None:
        # One column of every code word with counts (lexical.build_fts_document), rebuilt from stored chunks.
        self._conn.execute("DROP TABLE IF EXISTS chunks_fts")
        self._conn.execute("CREATE VIRTUAL TABLE chunks_fts USING fts5(chunk_id UNINDEXED, words)")
        rows = self._conn.execute(
            """
            SELECT * FROM chunks
            ORDER BY file_path, start_line, end_line, id
            """
        ).fetchall()
        for row in rows:
            stored = _stored_chunk_from_row(row)
            self._insert_chunk_fts(stored.id, stored.chunk)

    def _insert_chunk(self, chunk: Chunk) -> int:
        cursor = self._conn.execute(
            """
            INSERT INTO chunks(
                file_path,
                start_line,
                end_line,
                kind,
                name,
                text,
                docstring,
                identifiers_json,
                content_hash
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                chunk.file_path,
                chunk.start_line,
                chunk.end_line,
                chunk.kind,
                chunk.name,
                chunk.text,
                chunk.docstring,
                json.dumps(list(chunk.identifiers), ensure_ascii=False),
                chunk.content_hash,
            ),
        )
        return int(cursor.lastrowid)

    def _insert_chunk_fts(self, chunk_id: int, chunk: Chunk) -> None:
        self._conn.execute(
            "INSERT INTO chunks_fts(chunk_id, words) VALUES (?, ?)",
            (chunk_id, build_fts_document(chunk)),
        )

    def _insert_vector(
        self,
        chunk_id: int,
        vector: Embedding,
        embedding_model: str | None,
    ) -> None:
        del embedding_model
        self._ensure_vector_table(len(vector))
        self._conn.execute(
            """
            INSERT INTO vectors(rowid, embedding)
            VALUES (?, ?)
            """,
            (chunk_id, _encode_vector(vector)),
        )

    def _load_vector_extension(self) -> None:
        self._conn.enable_load_extension(True)
        try:
            sqlite_vec.load(self._conn)
        finally:
            self._conn.enable_load_extension(False)

    def _ensure_vector_table(self, dims: int) -> None:
        if dims <= 0:
            raise ValueError("vector dimensions must be positive")

        existing_dims = self._vector_table_dims()
        if existing_dims is None:
            self._conn.execute(
                f"CREATE VIRTUAL TABLE vectors USING vec0(embedding float[{dims}])"
            )
            return
        if existing_dims != dims:
            raise ValueError(
                f"existing vector table has {existing_dims} dimensions, "
                f"but {dims} dimensions were requested"
            )

    def _vector_table_dims(self) -> int | None:
        row = self._conn.execute(
            """
            SELECT sql FROM sqlite_master
            WHERE name = 'vectors'
            """
        ).fetchone()
        if row is None or row["sql"] is None:
            return None
        match = _VECTOR_DIMENSION_RE.search(str(row["sql"]))
        if match is None:
            raise RuntimeError("vectors table exists but is not a sqlite-vec table")
        return int(match.group(1))

    def _delete_vectors(self, chunk_ids: Sequence[int]) -> None:
        if not chunk_ids or self._vector_table_dims() is None:
            return
        placeholders = ", ".join("?" for _ in chunk_ids)
        self._conn.execute(
            f"DELETE FROM vectors WHERE rowid IN ({placeholders})",
            list(chunk_ids),
        )


def _stored_chunk_from_row(row: sqlite3.Row) -> StoredChunk:
    return StoredChunk(
        id=int(row["id"]),
        chunk=Chunk(
            file_path=str(row["file_path"]),
            start_line=int(row["start_line"]),
            end_line=int(row["end_line"]),
            kind=str(row["kind"]),
            name=str(row["name"]),
            text=str(row["text"]),
            docstring=str(row["docstring"]),
            identifiers=tuple(json.loads(str(row["identifiers_json"]))),
            content_hash=str(row["content_hash"]),
        ),
    )


def _encode_vector(vector: Sequence[float]) -> bytes:
    if not vector:
        return b""
    return sqlite_vec.serialize_float32(vector)


def _decode_vector(blob: bytes, dims: int) -> Embedding:
    if dims == 0:
        return ()
    return struct.unpack(f"<{dims}f", blob)


def _combined_hash(hashes: Iterable[str]) -> str:
    return "|".join(hashes)
