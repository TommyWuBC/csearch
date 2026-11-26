"""Stage 2: embed chunks and queries with one model.

  uv run python experiments/2026-11-accuracy/embed.py <model> <template> <suite set>...
model2vec models need their own env:  uv run --with model2vec python ... (separate process)
"""

import json
import sys
import time

import numpy as np
from common import CACHE, TEMPLATES, chunks, suites

QWEN_Q = "Instruct: Given a question about a codebase, retrieve the code that implements it\nQuery: "
MODELS = {  # name: (hf id, query prefix, doc prefix, max tokens)
    "jina-v2": ("jinaai/jina-embeddings-v2-base-code", "", "", 1024),
    "qwen3-0.6b": ("Qwen/Qwen3-Embedding-0.6B", QWEN_Q, "", 1024),
    "qwen3-4b": ("Qwen/Qwen3-Embedding-4B", QWEN_Q, "", 1024),
    "granite-r2": ("ibm-granite/granite-embedding-english-r2", "", "", 1024),
    "granite-r2-small": ("ibm-granite/granite-embedding-small-english-r2", "", "", 1024),
    "gte-modernbert": ("Alibaba-NLP/gte-modernbert-base", "", "", 1024),
    "jina-code-0.5b": ("jinaai/jina-code-embeddings-0.5b",
                       "Find the most relevant code snippet given the following query:\n",
                       "Candidate code snippet:\n", 1024),
    "potion-code": ("minishlab/potion-code-16M-v2", "", "", None),
    "blink-code": ("minishlab/blink-code-16M-int8", "", "", None),
}


def load(name):
    hf, qp, dp, max_len = MODELS[name]
    if max_len is None:
        from model2vec import StaticModel

        m = StaticModel.from_pretrained(hf)
        return (lambda xs: m.encode([qp + x for x in xs])), (lambda xs: m.encode([dp + x for x in xs]))
    if name == "jina-v2":
        from csearch.core.index.embedder import LocalEmbedder

        e = LocalEmbedder()
        e._load_model()  # noqa: SLF001 - reuse the product's pinned loader
        m = e._model  # noqa: SLF001
    else:
        from sentence_transformers import SentenceTransformer

        import os

        import torch

        dtype = torch.float16 if os.environ.get("FP16") else torch.float32  # FP16=1: ~1.7x faster, same vectors
        m = SentenceTransformer(hf, device="mps", model_kwargs={"torch_dtype": dtype})
    m.max_seq_length = int(__import__("os").environ.get("MAXLEN", max_len))

    def enc(prefix):
        return lambda xs: m.encode([prefix + x for x in xs], batch_size=8, normalize_embeddings=True)

    return enc(qp), enc(dp)


def norm(a):
    a = np.asarray(a, dtype=np.float32)
    return a / np.maximum(np.linalg.norm(a, axis=1, keepdims=True), 1e-9)


WIN, STRIDE, MIN_LINES = 20, 10, 30


def windows(repo_chunks: list[dict]) -> tuple[list[str], list[int]]:
    """20-line slices (stride 10) of chunks longer than 30 lines, with the parent chunk index of each slice."""
    texts, parents = [], []
    for i, c in enumerate(repo_chunks):
        lines = c["text"].splitlines()
        if len(lines) <= MIN_LINES:
            continue
        for start in range(0, len(lines) - STRIDE, STRIDE):
            texts.append(f"{c['file']} :: {c['name']}\n" + "\n".join(lines[start : start + WIN]))
            parents.append(i)
    return texts, parents


name, template, *sets = sys.argv[1:]
enc_q, enc_d = None, None
for suite in suites(*sets):
    qpath = CACHE / f"{suite.name}.{name}.q.npy"
    dpath = CACHE / f"{suite.repo_path.name}.{name}.{template}.npy"
    if qpath.exists() and dpath.exists():
        continue
    if enc_q is None:
        enc_q, enc_d = load(name)
    if not qpath.exists():
        np.save(qpath, norm(enc_q([q.query for q in suite.queries])))
    if not dpath.exists():
        if template == "win":
            texts, parents = windows(chunks(suite.repo_path))
            (CACHE / f"{suite.repo_path.name}.win.json").write_text(json.dumps(parents))
        elif template == "sum":
            summaries = json.loads((CACHE / f"{suite.repo_path.name}.summaries.json").read_text())
            texts = [f"{c['file']} :: {c['name']}\n{summaries.get(str(i), '')}\n{TEMPLATES['doc'](c).split(chr(10), 1)[1]}"
                     for i, c in enumerate(chunks(suite.repo_path))]
        elif template in ("descimpl", "sumimpl"):  # implementation chunks only: description alone / description + code
            from first_stage import path_prior

            summaries = json.loads((CACHE / f"{suite.repo_path.name}.summaries.json").read_text())
            texts = [(f"{c['file']} :: {c['name']}\n{summaries.get(str(i), '')}"
                      + (f"\n{TEMPLATES['doc'](c).split(chr(10), 1)[1]}" if template == "sumimpl" else ""))
                     if path_prior(c["file"]) == 1.0 and c["kind"] != "module" else "" for i, c in enumerate(chunks(suite.repo_path))]
        elif template == "docimpl":  # only implementation code gets a vector; tests/examples/generated stay zero
            from first_stage import path_prior

            texts = [TEMPLATES["doc"](c) if path_prior(c["file"]) == 1.0 else "" for c in chunks(suite.repo_path)]
        else:
            texts = [TEMPLATES[template](c) for c in chunks(suite.repo_path)]
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))  # length-sorted batches are faster
        t0 = time.time()
        vecs = norm(enc_d([texts[i] for i in order]))
        out = np.zeros_like(vecs)
        out[order] = vecs
        out[[i for i, t in enumerate(texts) if not t]] = 0.0
        np.save(dpath, out)
        print(f"{suite.repo_path.name} {name}: {len(texts)} chunks in {time.time() - t0:.0f}s", flush=True)
