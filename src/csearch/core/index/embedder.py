"""Embedding interfaces and test embedders."""

from __future__ import annotations

import hashlib
import json
import logging
import math
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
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
# Granite pads each batch to its longest row. Bound one float32 attention mask
# to 64 MiB for multiple rows. A singleton still gets the full model context.
_GRANITE_MASK_CELLS = 16 * 1024**2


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
        single = len(texts) == 1  # No padding risk or extra tokenization for a warm query.
        for index, text in enumerate(texts):
            batch_size = 1 if single else self._batch_size_for(text, model)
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

    def _batch_size_for(self, text: str, model: Any) -> int:
        if len(text) > LONG_TEXT_CHARS:
            return 1
        width = min(self._batch_size, 4) if len(text) > MEDIUM_TEXT_CHARS else self._batch_size
        if width == 1 or self.model_id != DEFAULT_LOCAL_MODEL_ID:
            return width

        # Pinned Granite uses byte-level BPE with two special tokens. ASCII is
        # unchanged by NFC, so most inputs need no extra tokenizer call.
        if text.isascii() and width * (len(text) + 2) ** 2 <= _GRANITE_MASK_CELLS:
            return width
        tokens = model.tokenize([text])["input_ids"].shape[1]
        # Keep the usual 16 / 4 / 1 buckets. model.encode still gets the original text.
        while width > 1 and width * tokens**2 > _GRANITE_MASK_CELLS:
            width = max(1, width // 4)
        return width

    @cached_property
    def _query_encoder(self) -> _GraniteQueryEncoder | None:
        if self.model_id != DEFAULT_LOCAL_MODEL_ID or self.dims != DEFAULT_LOCAL_DIMS:
            return None
        try:
            return _GraniteQueryEncoder()
        except (ImportError, OSError, ValueError) as exc:
            logger.debug("Using SentenceTransformers for queries: %s", exc)
            return None

    def _load_model(self) -> Any:
        if self._model is not None:
            return self._model
        # A long input or an index run switches this instance to the general backend.
        self.__dict__.pop("_query_encoder", None)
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


def embed_query(embedder: Embedder, text: str) -> Embedding:
    """Avoid starting Torch for a single local lookup. Indexing always uses embed_texts."""
    # Subclasses can supply their own embed_texts implementation.
    if type(embedder) is LocalEmbedder and embedder._model is None and len(text) <= 4096:
        if embedder._query_encoder is not None:
            vector = embedder._query_encoder.encode(text)
            if vector is not None:
                return vector
    return embedder.embed_texts([text])[0]


class _GraniteQueryEncoder:
    """Single, unpadded ModernBERT input using the already cached Granite Small r2 files.

    The layout, layer constants and CLS pooling below are specific to these exact bytes.
    Never interpret another revision using this implementation.
    """

    TOKENIZER_SHA256 = "6c8aaa9a542084f2457eab775d4eeb51f92a70c0fd9de28d5edb0ddec3c08d30"
    WEIGHTS_SHA256 = "dcbfaf2ee50d358763cbc0c08e5b045ecbf6aeb02dc0e86ffb910029bf9ebb5f"

    def __init__(self) -> None:
        import numpy as np
        from huggingface_hub import try_to_load_from_cache
        from scipy.special import ndtr
        from tokenizers import Tokenizer

        def cached(name: str) -> Path:
            path = try_to_load_from_cache(
                DEFAULT_LOCAL_MODEL_ID, name, revision=_PINNED[DEFAULT_LOCAL_MODEL_ID]["revision"]
            )
            if not isinstance(path, str):
                raise FileNotFoundError(name)
            return Path(path)

        tokenizer = cached("tokenizer.json").read_bytes()
        if hashlib.sha256(tokenizer).hexdigest() != self.TOKENIZER_SHA256:
            raise ValueError("unrecognized Granite tokenizer")
        self.tokenizer = Tokenizer.from_buffer(tokenizer)
        self.data = np.memmap(cached("model.safetensors"), dtype="u1", mode="r")
        if hashlib.sha256(self.data).hexdigest() != self.WEIGHTS_SHA256:
            raise ValueError("unrecognized Granite weights")
        self.start = 8 + int.from_bytes(self.data[:8], "little")
        self.header = json.loads(self.data[8 : self.start].tobytes())
        self.ndtr = ndtr

    def _weight(self, name: str, rows: list[int] | None = None) -> Any:
        import numpy as np

        # BF16 stores the upper half of a float32. Expand only one matrix at a time,
        # and only the requested rows of the large token embedding table.
        meta = self.header[name + ".weight"]
        begin, end = meta["data_offsets"]
        raw = np.frombuffer(self.data, "<u2", (end - begin) // 2, self.start + begin)
        matrix = raw.reshape(meta["shape"])
        if rows is not None:
            matrix = matrix[rows]
        return (matrix.astype(np.uint32) << 16).view(np.float32)

    def encode(self, text: str) -> Embedding | None:
        import numpy as np

        ids = self.tokenizer.encode(text.strip()).ids
        n = len(ids)
        if n > 512:  # bound quadratic attention memory, never truncate the question
            return None
        positions = np.arange(n, dtype=np.float32)
        outside_window = abs(positions[:, None] - positions) > 64

        def norm(x, name):
            centered = x - x.mean(axis=-1, keepdims=True)
            scale = np.sqrt((centered**2).mean(axis=-1, keepdims=True) + 1e-5)
            return centered / scale * self._weight(name)

        def rotary(base):
            frequencies = 1.0 / base ** (np.arange(16, dtype=np.float32) / 16)
            angle = positions[:, None] * frequencies
            return np.cos(angle), np.sin(angle)

        def rotate(x, cos, sin):
            left, right = np.split(x, 2, axis=-1)
            return np.concatenate((left * cos - right * sin, left * sin + right * cos), axis=-1)

        global_angles, local_angles = rotary(80000.0), rotary(10000.0)
        x = norm(self._weight("embeddings.tok_embeddings", ids), "embeddings.norm")
        for i in range(12):
            prefix = f"layers.{i}."
            y = norm(x, prefix + "attn_norm") if i else x
            qkv = y @ self._weight(prefix + "attn.Wqkv").T
            q, k, v = qkv.reshape(n, 3, 12, 32).transpose(1, 2, 0, 3)
            local = i % 3 != 0
            angles = local_angles if local else global_angles
            scores = rotate(q, *angles) @ rotate(k, *angles).swapaxes(1, 2) / math.sqrt(32)
            if local:
                scores[:, outside_window] = -np.inf
            scores -= scores.max(axis=-1, keepdims=True)
            np.exp(scores, out=scores)
            scores /= scores.sum(axis=-1, keepdims=True)
            attended = (scores @ v).transpose(1, 0, 2).reshape(n, -1)
            x += attended @ self._weight(prefix + "attn.Wo").T

            y = norm(x, prefix + "mlp_norm") @ self._weight(prefix + "mlp.Wi").T
            value, gate = np.split(y, 2, axis=1)
            # Gated GELU. ndtr is the standard normal cumulative distribution.
            x += (value * self.ndtr(value) * gate) @ self._weight(prefix + "mlp.Wo").T
        return tuple(map(float, norm(x[0], "final_norm")))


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
