"""Embedding throughput on the M5 for different settings, on a fixed sample of real implementation chunks.
Also checks that faster settings produce the same vectors (cosine vs the fp32 reference).

  uv run python experiments/2026-11-indexing/speed.py [n=600]
"""

import json
import random
import sys
import time
from pathlib import Path

import numpy as np
import torch
from sentence_transformers import SentenceTransformer

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "2026-11-accuracy"))
from common import CACHE, TEMPLATES  # noqa: E402
from first_stage import path_prior  # noqa: E402

n = int(next((a.split("=")[1] for a in sys.argv[1:] if a.startswith("n=")), 600))
chunks = json.loads((CACHE / "umami-software-umami.chunks.json").read_text())
impl = [c for c in chunks if path_prior(c["file"]) == 1.0 and c["kind"] != "module"]
random.Random(0).shuffle(impl)
texts = sorted((TEMPLATES["doc"](c) for c in impl[:n]), key=len)  # length-sorted, as embed.py does

SETTINGS = [  # (label, model, dtype, batch, max tokens)
    ("qwen3 fp32 b8 L1024 (current)", "Qwen/Qwen3-Embedding-0.6B", torch.float32, 8, 1024),
    ("qwen3 fp16 b8 L1024", "Qwen/Qwen3-Embedding-0.6B", torch.float16, 8, 1024),
    ("qwen3 fp16 b32 L1024", "Qwen/Qwen3-Embedding-0.6B", torch.float16, 32, 1024),
    ("qwen3 fp16 b32 L512", "Qwen/Qwen3-Embedding-0.6B", torch.float16, 32, 512),
    ("qwen3 fp16 b32 L256", "Qwen/Qwen3-Embedding-0.6B", torch.float16, 32, 256),
    ("granite-r2 fp16 b32 L512", "ibm-granite/granite-embedding-english-r2", torch.float16, 32, 512),
    ("granite-small-r2 fp16 b32 L512", "ibm-granite/granite-embedding-small-english-r2", torch.float16, 32, 512),
]
ref = {}
for label, hf, dtype, batch, max_len in SETTINGS:
    model = SentenceTransformer(hf, device="mps", model_kwargs={"torch_dtype": dtype})
    model.max_seq_length = max_len
    model.encode(texts[:16], batch_size=batch)  # warm-up
    t0 = time.time()
    vecs = model.encode(texts, batch_size=batch, normalize_embeddings=True)
    torch.mps.synchronize()
    rate = len(texts) / (time.time() - t0)
    name = hf.split("/")[-1]
    ref.setdefault(name, vecs)
    cos = float(np.mean(np.sum(ref[name] * vecs, axis=1)))
    print(f"{label:34} {rate:7.1f} chunks/s   mean cosine vs this model's first setting {cos:.4f}", flush=True)
    del model
    torch.mps.empty_cache()
