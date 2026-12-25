import os
from types import SimpleNamespace

import pytest

from csearch.core.index.embedder import (
    DEFAULT_LOCAL_MODEL_ID,
    FakeEmbedder,
    LocalEmbedder,
    embed_query,
)


def test_fake_embedder_is_deterministic_without_model_download() -> None:
    embedder = FakeEmbedder(dims=6)

    first = embedder.embed_texts(["same text", "different text"])
    second = FakeEmbedder(dims=6).embed_texts(["same text", "different text"])

    assert first == second
    assert first[0] != first[1]
    assert [len(vector) for vector in first] == [6, 6]


def test_fake_embedder_model_id_changes_vectors() -> None:
    assert FakeEmbedder(model_id="a").embed_texts(["text"]) != FakeEmbedder(
        model_id="b"
    ).embed_texts(["text"])


def test_fake_embedder_rejects_invalid_dimensions() -> None:
    with pytest.raises(ValueError, match="dims"):
        FakeEmbedder(dims=0)


def test_local_embedder_exposes_default_identity() -> None:
    embedder = LocalEmbedder()

    assert embedder.model_id == DEFAULT_LOCAL_MODEL_ID
    assert embedder.dims == 384


def test_local_embedder_rejects_invalid_dimensions() -> None:
    with pytest.raises(ValueError, match="dims"):
        LocalEmbedder(dims=0)


def test_local_embedder_rejects_invalid_batch_size() -> None:
    with pytest.raises(ValueError, match="batch_size"):
        LocalEmbedder(batch_size=0)


def _record_loads(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, dict]]:
    import sentence_transformers

    calls: list[tuple[str, dict]] = []
    monkeypatch.setattr(
        sentence_transformers, "SentenceTransformer", lambda name, **kw: calls.append((name, kw))
    )
    return calls


def test_default_model_loads_pinned_weights_without_remote_code(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _record_loads(monkeypatch)

    LocalEmbedder()._load_model()

    (name, kwargs), = calls
    assert name == DEFAULT_LOCAL_MODEL_ID
    assert len(kwargs["revision"]) == 40
    assert "trust_remote_code" not in kwargs


def test_jina_model_loads_its_pinned_remote_code(monkeypatch: pytest.MonkeyPatch) -> None:
    # Regression: without trust_remote_code, jina-v2 silently loads as a random BertModel.
    calls = _record_loads(monkeypatch)

    LocalEmbedder("jinaai/jina-embeddings-v2-base-code", 768)._load_model()

    (name, kwargs), = calls
    assert kwargs["trust_remote_code"] is True
    assert len(kwargs["revision"]) == 40
    assert len(kwargs["model_kwargs"]["code_revision"]) == 40


def test_local_embedder_batches_by_text_size_and_preserves_order() -> None:
    class RecordingModel:
        def __init__(self) -> None:
            self.batch_sizes: list[int] = []

        def encode(self, texts, *, batch_size, **_kwargs):
            self.batch_sizes.append(batch_size)
            return [[float(text[-1])] for text in texts]

    model = RecordingModel()
    embedder = LocalEmbedder(dims=1)
    embedder._model = model

    vectors = embedder.embed_texts(
        [
            "short-1",
            ("m" * 2_001) + "2",
            ("l" * 6_001) + "3",
        ]
    )

    assert model.batch_sizes == [16, 4, 1]
    assert vectors == [(1.0,), (2.0,), (3.0,)]


def test_granite_limits_multi_row_masks_without_reordering_or_cutting_text() -> None:
    # Shape includes special tokens. A singleton can keep the full model context.
    tokens = {
        "α": 1024,
        "β": 1025,
        "γ": 2048,
        "δ": 2049,
        "ε": 8192,
        "z" * 5000: 4500,
        "x" * 1023: 1025,
    }
    texts = ["short", "δ", "β", "α", "x" * 1022, "ε", "γ", "z" * 5000, "β", "x" * 1023]
    checked, widths = [], {}

    class RecordingModel:
        def tokenize(self, rows):
            (text,) = rows
            checked.append(text)
            return {"input_ids": SimpleNamespace(shape=(1, tokens[text]))}

        def encode(self, rows, *, batch_size, **_kwargs):
            widths.update(dict.fromkeys(rows, batch_size))
            return [[texts.index(t)] for t in rows]

    embedder = LocalEmbedder()
    embedder._model = RecordingModel()
    assert embedder.embed_texts(texts) == [(texts.index(t),) for t in texts]
    assert [widths[t] for t in texts] == [16, 1, 4, 16, 16, 1, 4, 1, 4, 4]
    assert checked == [t for t in texts if t in tokens]


@pytest.mark.parametrize(
    "name,width,expected",
    [
        (DEFAULT_LOCAL_MODEL_ID, 1, 1),
        (DEFAULT_LOCAL_MODEL_ID, 8, 8),
        (DEFAULT_LOCAL_MODEL_ID, 32, 8),
        ("custom-model", 16, 16),
    ],
)
def test_padding_guard_respects_configured_batch_and_model(name, width, expected) -> None:
    class Model:
        def tokenize(self, rows):
            assert name == DEFAULT_LOCAL_MODEL_ID and width > 1
            return {"input_ids": SimpleNamespace(shape=(1, 1100))}

        def encode(self, rows, *, batch_size, **_kwargs):
            return [[batch_size] for _ in rows]

    embedder = LocalEmbedder(name, batch_size=width)
    embedder._model = Model()
    assert embedder.embed_texts(["δ", "δ"]) == [(expected,), (expected,)]


def test_single_warm_query_skips_padding_preflight() -> None:
    class Model:
        def tokenize(self, rows):
            pytest.fail("a single query has no other rows to pad")

        def encode(self, rows, **_kwargs):
            assert rows == ["où est le cache ?"]
            return [[1.0]]

    embedder = LocalEmbedder()
    embedder._model = Model()
    assert embed_query(embedder, "où est le cache ?") == (1.0,)


@pytest.mark.slow
@pytest.mark.skipif(os.environ.get("CSEARCH_RUN_SLOW") != "1", reason="needs pinned Granite")
def test_cached_granite_dense_unicode_isolated_and_matches_singletons(monkeypatch) -> None:
    embedder = LocalEmbedder()
    model = embedder._load_model()
    dense = "\ue000" * 1500
    assert model.tokenize([dense])["input_ids"].shape[1] == 4502
    encode = model.encode
    widths = {}

    def record(rows, **kwargs):
        if dense in rows:
            assert kwargs["batch_size"] == 1
        widths.update(dict.fromkeys(rows, kwargs["batch_size"]))
        return encode(rows, **kwargs)

    monkeypatch.setattr(model, "encode", record)
    texts = ["first", dense, "second", "\ue000" * 350, "last"]
    vectors = embedder.embed_texts(texts)
    assert [widths[t] for t in texts] == [16, 1, 16, 4, 16]
    for t, vector in zip(texts, vectors, strict=True):
        single = encode([t], batch_size=1, show_progress_bar=False)[0]
        assert vector == pytest.approx(single, abs=1e-4)


def test_single_query_preserves_custom_embedder_and_warm_model(monkeypatch) -> None:
    import csearch.core.index.embedder as module

    monkeypatch.setattr(module, "_GraniteQueryEncoder", lambda: pytest.fail("unexpected load"))
    fake = FakeEmbedder()
    assert embed_query(fake, "text") == fake.embed_texts(["text"])[0]
    for local in [LocalEmbedder("another-model"), LocalEmbedder(dims=3), LocalEmbedder()]:
        if local.model_id == DEFAULT_LOCAL_MODEL_ID and local.dims == 384:
            local._model = object()
        monkeypatch.setattr(local, "embed_texts", lambda texts: [(42.0,)])
        assert embed_query(local, "question") == (42.0,)


@pytest.mark.parametrize("cached", [False, True])
def test_missing_or_unrecognized_tokenizer_uses_reference(monkeypatch, tmp_path, cached) -> None:
    import huggingface_hub

    path = tmp_path / "tokenizer.json"
    path.write_text("unrecognized")
    monkeypatch.setattr(
        huggingface_hub, "try_to_load_from_cache", lambda *a, **kw: str(path) if cached else None
    )
    local = LocalEmbedder()
    monkeypatch.setattr(local, "embed_texts", lambda texts: [(float(len(texts[0])),)])
    assert embed_query(local, "abc") == (3.0,)
    assert local._query_encoder is None


def test_long_query_reaches_reference_untruncated(monkeypatch) -> None:
    local = LocalEmbedder()
    monkeypatch.setattr(local, "embed_texts", lambda texts: [(float(len(texts[0])),)])
    assert embed_query(local, "a" * 4097) == (4097.0,)
    assert "_query_encoder" not in vars(local)


@pytest.mark.slow
@pytest.mark.skipif(os.environ.get("CSEARCH_RUN_SLOW") != "1", reason="needs pinned Granite")
def test_cached_granite_matches_reference_across_attention_windows() -> None:
    warm, cold = LocalEmbedder(), LocalEmbedder()
    for text in (
        "where do we validate the checkout form",
        "",
        "  案例\n  café 🚀\t",
        "a " * 64,
        "File: views.py, line 12\n" * 20,
        "a " * 510,
    ):
        expected = warm.embed_texts([text])[0]
        assert embed_query(cold, text) == pytest.approx(expected, abs=1e-4)
        assert cold._model is None
    # 511 single-token words plus start and end tokens exceed the fast attention budget.
    long_text = "a " * 511
    assert embed_query(cold, long_text) == pytest.approx(warm.embed_texts([long_text])[0], abs=1e-4)
    assert cold._model is not None
    assert "_query_encoder" not in vars(cold)
