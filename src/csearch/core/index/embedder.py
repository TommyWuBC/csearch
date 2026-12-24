"""Embedding interfaces and test embedders."""

from __future__ import annotations

import hashlib
import logging
import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol

logger = logging.getLogger(__name__)

Embedding = tuple[float, ...]

DEFAULT_LOCAL_MODEL_ID = "ibm-granite/granite-embedding-small-english-r2"
DEFAULT_LOCAL_DIMS = 384
# Pin weights so an index never changes underneath. jina-v2 (the default until 2026-12) also needs
# its own modeling code (without it, transformers silently loads a randomly initialized
# BertModel); pin that remote code too so nothing unreviewed runs.
_PINNED = {
    DEFAULT_LOCAL_MODEL_ID: {"revision": "2ab6fa8ea2d674564defd37171ae19079b864b33"},
    "jinaai/jina-embeddings-v2-base-code": {
        "revision": "516f4baf13dec4ddddda8631e019b5737c8bc250",
        "code_revision": "3baf9e3ac750e76e8edd3019170176884695fb94",
    },
}
DEFAULT_LOCAL_BATCH_SIZE = 16
MEDIUM_TEXT_CHARS = 2_000
LONG_TEXT_CHARS = 6_000


class Embedder(Protocol):
    """A symmetric text embedder used at index and query time."""

    @property
    def model_id(self) -> str:
        """Stable model identifier recorded in the index metadata."""

    @property
    def dims(self) -> int:
        """Embedding dimensionality."""

    def embed_texts(self, texts: Sequence[str]) -> list[Embedding]:
        """Embed a batch of texts."""


@dataclass(frozen=True, slots=True)
class FakeEmbedder:
    """Deterministic no-download embedder for tests."""

    model_id: str = "fake-embedder-v1"
    dims: int = 8

    def __post_init__(self) -> None:
        if self.dims <= 0:
            raise ValueError("dims must be positive")

    def embed_texts(self, texts: Sequence[str]) -> list[Embedding]:
        """Return stable unit-ish vectors derived from SHA-256."""

        return [self._embed_one(text) for text in texts]

    def _embed_one(self, text: str) -> Embedding:
        seed = f"{self.model_id}\0{text}".encode("utf-8")
        raw = bytearray()
        counter = 0
        while len(raw) < self.dims * 4:
            raw.extend(hashlib.sha256(seed + counter.to_bytes(4, "little")).digest())
            counter += 1

        values = []
        for offset in range(0, self.dims * 4, 4):
            integer = int.from_bytes(raw[offset : offset + 4], "little")
            values.append((integer / 0xFFFFFFFF) * 2.0 - 1.0)

        magnitude = math.sqrt(sum(value * value for value in values))
        if magnitude == 0:
            return tuple(0.0 for _ in values)
        return tuple(value / magnitude for value in values)


class LocalEmbedder:
    """Local sentence-transformers embedder used by default at index time."""

    def __init__(
        self,
        model_id: str = DEFAULT_LOCAL_MODEL_ID,
        dims: int = DEFAULT_LOCAL_DIMS,
        batch_size: int = DEFAULT_LOCAL_BATCH_SIZE,
    ) -> None:
        if dims <= 0:
            raise ValueError("dims must be positive")
        if batch_size <= 0:
            raise ValueError("batch_size must be positive")
        self._model_id = model_id
        self._dims = dims
        self._batch_size = batch_size
        self._model: Any | None = None

    @property
    def model_id(self) -> str:
        return self._model_id

    @property
    def dims(self) -> int:
        return self._dims

    def embed_texts(self, texts: Sequence[str]) -> list[Embedding]:
        """Embed texts with the configured local model."""

        if not texts:
            return []
        model = self._load_model()
        buckets: dict[int, list[tuple[int, str]]] = {}
        for index, text in enumerate(texts):
            batch_size = self._batch_size_for(text)
            buckets.setdefault(batch_size, []).append((index, text))

        vectors: list[Embedding | None] = [None] * len(texts)
        for batch_size, indexed_texts in buckets.items():
            encoded = model.encode(
                [text for _index, text in indexed_texts],
                batch_size=batch_size,
                convert_to_numpy=True,
                show_progress_bar=False,
            )
            for (index, _text), row in zip(indexed_texts, encoded, strict=True):
                vectors[index] = tuple(float(value) for value in row)
        return [vector for vector in vectors if vector is not None]

    def _batch_size_for(self, text: str) -> int:
        if len(text) > LONG_TEXT_CHARS:
            return 1
        if len(text) > MEDIUM_TEXT_CHARS:
            return min(self._batch_size, 4)
        return self._batch_size

    def _load_model(self) -> Any:
        if self._model is not None:
            return self._model
        logger.info("loading local embedding model %s", self._model_id)
        _quiet_transformer_startup_logs()
        from sentence_transformers import SentenceTransformer

        pinned = _PINNED.get(self._model_id)
        if pinned is None:
            kwargs: dict[str, Any] = {}
        elif "code_revision" not in pinned:
            kwargs = {"revision": pinned["revision"]}
        else:
            code = {"code_revision": pinned["code_revision"]}
            kwargs = {
                "revision": pinned["revision"],
                "trust_remote_code": True,
                "model_kwargs": code,
                "config_kwargs": code,
            }
        try:
            # A cached model loads without contacting the Hub (~2 s of update checks per query otherwise).
            self._model = SentenceTransformer(self._model_id, local_files_only=True, **kwargs)
        except (OSError, ValueError):  # not cached yet: download it once
            self._model = SentenceTransformer(self._model_id, **kwargs)
        return self._model


def _quiet_transformer_startup_logs() -> None:
    """Keep third-party model chatter off the v1 command output path."""

    logging.getLogger("sentence_transformers").setLevel(logging.ERROR)
    logging.getLogger("transformers").setLevel(logging.ERROR)
    try:
        from transformers.utils import logging as transformers_logging
    except ImportError:
        return
    transformers_logging.set_verbosity_error()


def create_embedder(spec: str) -> Embedder:
    """Build an embedder from a CLI spec string."""

    if spec == "local":
        return LocalEmbedder()
    if spec.startswith("api:"):
        raise NotImplementedError(f"API embedder {spec!r} is not implemented yet")
    raise ValueError(f"unknown embedder spec: {spec!r}")
