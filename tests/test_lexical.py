from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from csearch.core.chunker.python import chunk_python_file
from csearch.core.config import RepoConfig
from csearch.core.engine import index_repository
from csearch.core.index.embedder import FakeEmbedder
from csearch.core.index.lexical import (
    build_fts_document,
    prepare_fts_query,
    search_bm25,
    split_identifier,
    words,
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


def test_words_keep_counts_compound_words_parts_and_light_stems() -> None:
    assert words("checkCheckoutFields retries") == ["checkcheckoutfield", "check", "checkout", "field", "retri"]
    assert words("retry retry") == ["retry", "retry"]  # counts kept: BM25 needs term frequency
    assert words("where is the code to validate", drop_stopwords=True) == ["validate"]


def test_build_fts_document_covers_path_name_docstring_code_and_comments() -> None:
    chunks = chunk_python_file(CHECKOUT_PATH)
    target = replace(next(chunk for chunk in chunks if chunk.name == "checkCheckoutFields"), file_path="shop/checkout.py")
    document = build_fts_document(target).split()

    assert {"shop", "checkout", "field", "form"} <= set(document)
    assert document.count("checkout") > 1  # name, path, code and comment occurrences all count


def test_prepare_fts_query_removes_stopwords_and_uses_or() -> None:
    assert prepare_fts_query("where is the checkout form") == '"checkout" OR "form"'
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


def test_pasted_full_message_is_a_valid_query(tmp_path: Path) -> None:
    """Agents pass the user's whole message (LOG 2026-12-07): code, tracebacks and FTS5 syntax must not break it."""

    message = '''Where do we validate the checkout form?

Submitting with an empty email still goes through:

```
Traceback (most recent call last):
  File "app.py", line 12, in submit
ValueError: missing "email"
```
I tried NEAR(checkout form) AND "quotes" OR {braces} [x] ~tilde* ^caret: col:on -- no luck.'''
    store_path = tmp_path / "csearch.db"
    chunks = [
        replace(chunk, file_path="checkout.py") for chunk in chunk_python_file(CHECKOUT_PATH)
    ]
    with IndexStore(store_path) as store:
        store.migrate()
        store.replace_file_chunks("checkout.py", chunks)
        hits = search_bm25(store, message, limit=5)

    assert hits
    assert hits[0].name == "checkCheckoutFields"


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
