# Experiment: embedding bake-off on src-only chunks of the labeled repos. Not product code.
import sys
import time

sys.path.insert(0, "evals")
from pathlib import Path

import numpy as np
import run_eval
from sentence_transformers import SentenceTransformer

from csearch.core.index.lexical import search_bm25
from csearch.core.index.store import IndexStore
from csearch.core.search.fuse import RankedCandidate, reciprocal_rank_fuse

MODELS = [  # (label, hf id, query prefix)
    ("jina-v2-code (current)", "jinaai/jina-embeddings-v2-base-code", ""),
    ("Qwen3-Embedding-0.6B", "Qwen/Qwen3-Embedding-0.6B",
     "Instruct: Given a natural-language question about a codebase, retrieve the code that implements it\nQuery: "),
]
suites = run_eval.load_suites(Path("evals/labeled_queries"))
data = []
for suite in suites:
    st = IndexStore(suite.repo_path / ".csearch/csearch.db")
    st.__enter__()
    st.migrate()
    chunks = [s for s in st.list_chunks() if s.chunk.file_path.startswith("src/")]
    data.append((suite, st, chunks))


def score(ranks, mask):
    sel = [r for r, m in zip(ranks, mask) if m]
    return f"{sum(r is not None and r <= 5 for r in sel)}/{len(sel)}"


for label, hf, qp in MODELS:
    # remote code only for the already-shipped default model
    model = SentenceTransformer(hf, trust_remote_code=hf.startswith("jinaai/"), device="mps")
    model.max_seq_length = 1024  # shortcut: truncate long chunks for experiment speed
    for prefix_mode in ("raw", "path+name"):
        t0 = time.time()
        dense_r, hyb_r, gap = [], [], []
        for suite, st, chunks in data:
            texts = [
                (f"{s.chunk.file_path} :: {s.chunk.name}\n" if prefix_mode == "path+name" else "")
                + s.chunk.text
                for s in chunks
            ]
            order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
            embs = model.encode([texts[i] for i in order], batch_size=8, normalize_embeddings=True)
            doc = np.zeros_like(embs)
            doc[order] = embs
            ids = [s.id for s in chunks]
            idset = set(ids)
            for q in suite.queries:
                qv = model.encode([qp + q.query], normalize_embeddings=True)[0]
                d = [ids[i] for i in np.argsort(-(doc @ qv))[:40]]
                lex = [h.chunk_id for h in search_bm25(st, q.query, limit=2000) if h.chunk_id in idset][:40]
                fused = reciprocal_rank_fuse(
                    [RankedCandidate(chunk_id=c, rank=i, matched_via="vector") for i, c in enumerate(d, 1)],
                    [RankedCandidate(chunk_id=c, rank=i, matched_via="lexical") for i, c in enumerate(lex, 1)],
                    limit=5,
                )

                def span(cid, st=st):
                    return run_eval._span(st.get_chunk(cid))

                dense_r.append(run_eval._first_relevant_rank([span(c) for c in d[:5]], q.expected))
                hyb_r.append(run_eval._first_relevant_rank([span(h.chunk_id) for h in fused], q.expected))
                gap.append("vocab_gap" in q.tags)
        all_ = [True] * len(gap)
        print(
            f"{label:24} {prefix_mode:9} | dense {score(dense_r, all_):6} hybrid {score(hyb_r, all_):6}"
            f" | gap dense {score(dense_r, gap):5} hybrid {score(hyb_r, gap):5} | {time.time() - t0:.0f}s",
            flush=True,
        )
    del model
