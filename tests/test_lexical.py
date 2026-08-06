from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from csearch.core.chunker.python import chunk_python_file
from csearch.core.config import RepoConfig
from csearch.core.engine import index_repository
from csearch.core.index.embedder import FakeEmbedder
from csearch.core.index.lexical import (
    build_fts_document,
    extract_comments,
    prepare_fts_query,
    search_bm25,
    split_identifier,
    split_identifiers,
)
from csearch.core.index.store import IndexStore

FIXTURE_REPO = Path(__file__).parent / "fixture_repo"
CHECKOUT_PATH = FIXTURE_REPO / "checkout.py"


def test_split_identifier_handles_camel_snake_kebab_and_digits() -> None:
    assert split_identifier("checkCheckoutFields") == ["check", "checkout", "fields"]
    assert split_identifier("check_checkout_fields") == ["check", "checkout", "fields"]
    assert split_identifier("HTTPResponse") == ["http", "response"]
    assert split_identifier("parse-config-v2") == ["parse", "config", "v", "2"]
    assert split_identifier("XMLHttpRequest") == ["xml", "http", "request"]
    assert split_identifier("") == []


def test_split_identifiers_deduplicates() -> None:
    assert split_identifiers(["checkCheckoutFields", "check_checkout_fields"]) == [
        "check",
        "checkout",
        "fields",
    ]


def test_extract_comments_skips_docstrings() -> None:
    source = '''
def f():
    """docstring with # not a comment"""
    # real comment about checkout
    return 1
'''
    assert "real comment about checkout" in extract_comments(source)
    assert "docstring" not in extract_comments(source)


def test_build_fts_document_splits_symbol_name() -> None:
    chunks = chunk_python_file(CHECKOUT_PATH)
    target = next(chunk for chunk in chunks if chunk.name == "checkCheckoutFields")
    document = build_fts_document(target)

    assert "checkout" in document.name.split()
    assert "fields" in document.name.split()
    assert "checkout" in document.identifiers.split()
    assert "form" in document.docstring.casefold()
    assert "checkout form" in document.comments.casefold()


def test_prepare_fts_query_removes_stopwords_and_uses_or() -> None:
    assert prepare_fts_query("where is the checkout form") == "checkout OR form"
    assert prepare_fts_query("   ") is None


def test_checkout_form_finds_check_checkout_fields_without_embeddings(
    tmp_path: Path,
) -> None:
    """Lexical-only: 'checkout form' ranks checkCheckoutFields with no vector use."""

    store_path = tmp_path / "csearch.db"
    chunks = [
        replace(chunk, file_path="checkout.py") for chunk in chunk_python_file(CHECKOUT_PATH)
    ]

    with IndexStore(store_path) as store:
        store.migrate()
        store.replace_file_chunks("checkout.py", chunks)

        hits = search_bm25(store, "checkout form", limit=5)

    assert hits
    assert hits[0].name == "checkCheckoutFields"
    # Prove embeddings were not required: no vectors table rows needed.
    with IndexStore(store_path) as store:
        store.migrate()
        for hit in hits:
            assert store.get_vector(hit.chunk_id) is None


def test_lexical_retrieval_end_to_end_on_fixture_repo(tmp_path: Path) -> None:
    """Index the fixture repo with FakeEmbedder; lexical search still finds the symbol."""

    # Copy-free: index the real fixture_repo path into a temp db via engine.
    # Use a temp repo clone so we don't pollute fixture_repo/.csearch.
    repo = tmp_path / "repo"
    repo.mkdir()
    for source in FIXTURE_REPO.glob("*.py"):
        (repo / source.name).write_text(source.read_text(encoding="utf-8"), encoding="utf-8")

    config = RepoConfig(repo_root=repo)
    index_repository(config, FakeEmbedder(dims=4))

    with IndexStore(config.db_path) as store:
        store.migrate()
        hits = search_bm25(store, "checkout form", limit=5)

    assert hits
    assert hits[0].name == "checkCheckoutFields"
    assert hits[0].file_path == "checkout.py"
