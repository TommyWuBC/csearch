"""Embed a repo's unique implementation texts (and all benchmark queries) with one model; incremental.

  uv run python experiments/2026-11-research/embed.py <model> <tpl: code|desc> [repo ...]
  model2vec models: uv run --with model2vec python ...
Writes .work/vec/<repo>.<model>.<tpl>.npz (key -> row via `keys`, float16) and .work/vec/q.<model>.npz.
Only implementation code gets a vector (tests/examples/generated stay keyword-only, as measured before: no loss).
"""

from __future__ import annotations

import os
import sys
import time

import numpy as np
from index import Units
from lib import VEC, lookup_all, queries, slug

CR_Q = "Represent this query for searching relevant code: "
QWEN_Q = "Instruct: Given a question about a codebase, retrieve the code that implements it\nQuery: "
MODELS = {  # name: (hf id, query prefix, max tokens; None = static model2vec)
    "qwen3-0.6b": ("Qwen/Qwen3-Embedding-0.6B", QWEN_Q, 1024),
    "granite-r2-small": ("ibm-granite/granite-embedding-small-english-r2", "", 1024),
    "granite-r2": ("ibm-granite/granite-embedding-english-r2", "", 1024),
    "potion-code": ("minishlab/potion-code-16M-v2", "", None),
    # 137M nomic-bert models with custom modeling code: pinned revisions (trust_remote_code runs that file)
    "swerank-small": ("Salesforce/SweRankEmbed-Small@745d2a06103a66d3cfa600aa52fc0d3523010daa", CR_Q, 512),
    "coderank": ("nomic-ai/CodeRankEmbed@3c4b60807d71f79b43f3c4363786d9493691f8b1", CR_Q, 512),
    # csearch's shipped default, loaded through the product's own LocalEmbedder (same pinned weights + remote code)
    "jina-code": ("csearch:LocalEmbedder", "", None),
}


def load(name: str):
    hf, qp, max_len = MODELS[name]
    if hf == "csearch:LocalEmbedder":
        # Shipped weights + pinned remote code, but fp16, capped length and small slices: the product's fp32/8192-token
        # settings exhausted laptop memory on long texts (2026-12-08). Chunks are split near 1,500 tokens anyway.
        import torch
        from csearch.core.index.embedder import _PINNED
        from sentence_transformers import SentenceTransformer

        jina = "jinaai/jina-embeddings-v2-base-code"  # by name: the product default may change (2026-12-09)
        pin, code = _PINNED[jina], {}
        code["code_revision"] = pin["code_revision"]
        m = SentenceTransformer(jina, device="mps", revision=pin["revision"], trust_remote_code=True,
                                model_kwargs={**code, "torch_dtype": torch.float16}, config_kwargs=code)
        m.max_seq_length = int(os.environ.get("MAXLEN", 2048))
        bs = int(os.environ.get("BATCH", 4))

        def enc(xs, q=False):
            out = []
            for i in range(0, len(xs), 256):
                out.append(m.encode(list(xs[i:i + 256]), batch_size=bs, normalize_embeddings=True))
                torch.mps.empty_cache()
            return np.concatenate(out) if out else np.zeros((0, 768), np.float32)

        return enc
    if max_len is None:
        from model2vec import StaticModel

        m = StaticModel.from_pretrained(hf)
        return lambda xs, q=False: m.encode([(qp if q else "") + x for x in xs])
    import torch
    from sentence_transformers import SentenceTransformer

    hf, _, rev = hf.partition("@")
    m = SentenceTransformer(hf, device="mps", model_kwargs={"torch_dtype": torch.float16}, revision=rev or None,
                            trust_remote_code=bool(rev))
    m.max_seq_length = int(os.environ.get("MAXLEN", max_len))
    return lambda xs, q=False: m.encode([(qp if q else "") + x for x in xs], batch_size=8, normalize_embeddings=True)


def norm(a) -> np.ndarray:
    a = np.asarray(a, np.float32)
    return a / np.maximum(np.linalg.norm(a, axis=1, keepdims=True), 1e-9)


def main() -> None:
    name, tpl, *repos = sys.argv[1:]
    qs = queries() + queries("hold") + queries("hold2") + queries("hold3") + lookup_all()
    if os.environ.get("QSPLITS"):  # embed only these splits' queries (keeps a one-off model run small)
        qs = [q for q in qs if q.get("split") in os.environ["QSPLITS"].split(",")]
    repos = repos or sorted({q["repo"] for q in qs})
    enc = None
    qpath = VEC / f"q.{name}.npz"
    have_q = dict(np.load(qpath, allow_pickle=True).items()) if qpath.exists() else {"ids": np.array([]), "v": None}
    todo_q = [q for q in qs if q["id"] not in set(have_q["ids"].tolist())]
    hyde = os.environ.get("HYDE")  # HYDE=<qx cache name>: also embed the LLM-guessed terms + snippet per query
    if hyde:
        import json

        from lib import CACHE

        qx = json.loads((CACHE / f"qx.{hyde}.json").read_text())
        hpath = VEC / f"q.{name}.hyde-{hyde}.npz"
        # Append only: re-embedding in new batches shifts existing vectors slightly and would stale every pick cache.
        have_h = dict(np.load(hpath, allow_pickle=True).items()) if hpath.exists() else {"ids": np.array([]), "v": None}
        known = set(have_h["ids"].tolist())
        sel = [q for q in qs if q["id"] in qx and q["id"] not in known]
        if sel:
            enc = enc or load(name)
            v = norm(enc([" ".join(qx[q["id"]]["terms"]) + "\n" + qx[q["id"]]["code"] for q in sel])).astype(np.float16)
            ids = np.concatenate([have_h["ids"], np.array([q["id"] for q in sel])])
            np.savez(hpath, ids=ids, v=v if have_h["v"] is None else np.concatenate([have_h["v"], v]))
        print(f"hyde {hyde}: {len(sel)} new query snippets embedded ({len(known)} kept)", flush=True)
        return
    if todo_q:
        enc = enc or load(name)
        v = norm(enc([q["query"] for q in todo_q], q=True)).astype(np.float16)
        ids = np.concatenate([have_q["ids"], np.array([q["id"] for q in todo_q])])
        vs = v if have_q["v"] is None else np.concatenate([have_q["v"], v])
        np.savez(qpath, ids=ids, v=vs)
    for repo in repos:
        u = Units.load(repo)
        path = VEC / f"{slug(repo)}.{name}.{tpl}.npz"
        old = dict(np.load(path, allow_pickle=True).items()) if path.exists() else None
        known = set(old["keys"].tolist()) if old else set()
        if tpl == "desc":
            descs = u.descriptions()
            texts = {k: f"{u.texts[k].split(chr(10), 1)[0]}\n{descs[k]}" for k in np.flatnonzero(u.impl_keys) if descs[k]}
        else:
            texts = {k: u.texts[k] for k in np.flatnonzero(u.impl_keys)}
        # keys are indices into u.texts; a rebuilt Units can renumber, so store the text hash too
        from index import desc_key

        hashes = {k: desc_key(u.texts[k]) for k in texts}
        todo = [k for k in texts if hashes[k] not in known]
        t0 = time.time()
        if todo:
            enc = enc or load(name)
            order = sorted(todo, key=lambda k: len(texts[k]))
            v = norm(enc([texts[k] for k in order])).astype(np.float16)
            new_keys = np.array([hashes[k] for k in order])
            keys = new_keys if old is None else np.concatenate([old["keys"], new_keys])
            vecs = v if old is None else np.concatenate([old["v"], v])
            np.savez(path, keys=keys, v=vecs)
        print(f"{repo} {name}.{tpl}: {len(texts)} texts, embedded {len(todo)} in {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
