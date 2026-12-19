from pathlib import Path

import pytest

from csearch.core.chunker.python import chunk_python_file
from csearch.core.index.embedder import FakeEmbedder, LocalEmbedder
from csearch.core.index.store import IndexStore


FIXTURE_PATH = Path(__file__).parent / "fixtures" / "python" / "nasty.py"


def test_store_migrates_expected_tables_and_records_embedder(tmp_path: Path) -> None:
    store_path = tmp_path / "csearch.db"

    with IndexStore(store_path) as store:
        store.migrate()
        store.record_embedder(LocalEmbedder())

        assert {"files", "chunks", "chunks_fts", "vectors", "meta"}.issubset(
            store.table_names()
        )
        assert store.get_meta("embedding_model") == "ibm-granite/granite-embedding-small-english-r2"
        assert store.get_meta("embedding_dims") == "384"


def test_store_round_trips_chunks_and_vectors(tmp_path: Path) -> None:
    store_path = tmp_path / "csearch.db"
    chunks = chunk_python_file(FIXTURE_PATH)[:6]
    embedder = FakeEmbedder(dims=6)
    vectors = embedder.embed_texts([chunk.text for chunk in chunks])

    with IndexStore(store_path) as store:
        store.migrate()
        store.record_embedder(embedder)
        inserted_ids = store.replace_file_chunks(
            str(FIXTURE_PATH),
            chunks,
            file_content_hash="fixture-file-hash",
            vectors=vectors,
            embedding_model=embedder.model_id,
        )

        assert len(inserted_ids) == len(chunks)
        assert store.get_meta("embedding_model") == embedder.model_id
        assert store.get_meta("embedding_dims") == str(embedder.dims)

    with IndexStore(store_path) as store:
        store.migrate()
        stored = store.list_chunks(str(FIXTURE_PATH))

        assert [row.chunk for row in stored] == chunks
        for row, expected_vector in zip(stored, vectors, strict=True):
            assert store.get_vector(row.id) == pytest.approx(expected_vector)
        assert store.search_vectors(vectors[0], limit=1)[0][0] == stored[0].id

        matching_ids = store.search_fts("collide")
        matching_names = {row.chunk.name for row in stored if row.id in matching_ids}
        assert "Outer.Inner.collide" in matching_names


def test_store_replaces_file_chunks_and_cleans_auxiliary_tables(tmp_path: Path) -> None:
    store_path = tmp_path / "csearch.db"
    chunks = chunk_python_file(FIXTURE_PATH)
    embedder = FakeEmbedder(dims=4)

    with IndexStore(store_path) as store:
        store.migrate()
        store.replace_file_chunks(
            str(FIXTURE_PATH),
            chunks,
            vectors=embedder.embed_texts([chunk.text for chunk in chunks]),
            embedding_model=embedder.model_id,
        )
        replacement = chunks[:1]
        replacement_ids = store.replace_file_chunks(
            str(FIXTURE_PATH),
            replacement,
            vectors=embedder.embed_texts([chunk.text for chunk in replacement]),
            embedding_model=embedder.model_id,
        )

        assert [row.chunk for row in store.list_chunks(str(FIXTURE_PATH))] == replacement
        assert store.search_fts("collide") == []
        assert store.get_vector(replacement_ids[0]) == pytest.approx(
            embedder.embed_texts([replacement[0].text])[0]
        )


def test_v2_index_upgrades_its_keyword_table_in_place(tmp_path: Path) -> None:
    from dataclasses import replace

    from csearch.core.index.lexical import search_bm25

    store_path = tmp_path / "csearch.db"
    chunks = [replace(c, file_path="nasty.py") for c in chunk_python_file(FIXTURE_PATH)]
    with IndexStore(store_path) as store:
        store.migrate()
        store.replace_file_chunks("nasty.py", chunks)
        # Recreate the v2 layout: the old four-column keyword table, empty
        store._conn.execute("DROP TABLE chunks_fts")
        store._conn.execute(
            "CREATE VIRTUAL TABLE chunks_fts USING fts5(chunk_id UNINDEXED, name, identifiers, docstring, comments)"
        )
        store._conn.execute("PRAGMA user_version = 2")
        store._conn.commit()

    with IndexStore(store_path) as store:
        store.migrate()
        hits = search_bm25(store, chunks[1].name, limit=3)

    assert hits and hits[0].name == chunks[1].name
