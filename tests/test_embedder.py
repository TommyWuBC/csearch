import pytest

from csearch.core.index.embedder import (
    DEFAULT_LOCAL_MODEL_ID,
    FakeEmbedder,
    LocalEmbedder,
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
