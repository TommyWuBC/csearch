# Experiment: more models + fusion weights on src-only chunks of the labeled repos. Not product code.
import sys
import time

sys.path.insert(0, "evals")
from pathlib import Path

import numpy as np
import run_eval

from csearch.core.index.lexical import search_bm25
from csearch.core.index.store import IndexStore

WHICH = sys.argv[1:] or ["potion", "jina-code-0.5b", "qwen3"]


def load(name):
    if name == "potion":
        from model2vec import StaticModel

        m = StaticModel.from_pretrained("minishlab/potion-code-16M-v2")
        return (lambda xs: m.encode(xs)), (lambda xs: m.encode(xs))
    from sentence_transformers import SentenceTransformer

    if name == "jina-code-0.5b":
        m = SentenceTransformer("jinaai/jina-code-embeddings-0.5b", device="mps")
        qp, dp = "Find the most relevant code snippet given the following query:\n", "Candidate code snippet:\n"
    elif name == "qwen3":
        m = SentenceTransformer("Qwen/Qwen3-Embedding-0.6B", device="mps")
        qp = "Instruct: Given a natural-language question about a codebase, retrieve the code that implements it\nQuery: "
        dp = ""
    else:
        raise SystemExit(name)
    m.max_seq_length = 1024  # shortcut: truncate long chunks for experiment speed
    return (lambda xs: m.encode([qp + x for x in xs], normalize_embeddings=True)), (
        lambda xs: m.encode([dp + x for x in xs], batch_size=8, normalize_embeddings=True)
    )


def norm(a):
    a = np.asarray(a, dtype=np.float32)
    return a / np.maximum(np.linalg.norm(a, axis=1, keepdims=True), 1e-9)


suites = run_eval.load_suites(Path("evals/labeled_queries"))
data = []
for suite in suites:
    st = IndexStore(suite.repo_path / ".csearch/csearch.db")
    st.__enter__()
    st.migrate()
    chunks = [s for s in st.list_chunks() if s.chunk.file_path.startswith("src/")]
    data.append((suite, st, chunks))

FUSIONS = {"dense only": None, "rrf w=1": 1.0, "rrf w=.5": 0.5, "rrf w=.25": 0.25}


def r5(ranks, mask):
    sel = [r for r, m in zip(ranks, mask) if m]
    return f"{sum(r is not None and r <= 5 for r in sel):2}/{len(sel)}"


for name in WHICH:
    enc_q, enc_d = load(name)
    res = {f: [] for f in FUSIONS}
    gap = []
    t_index = 0.0
    n_chunks = 0
    for suite, st, chunks in data:
        texts = [f"{s.chunk.file_path} :: {s.chunk.name}\n{s.chunk.text}" for s in chunks]
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        t0 = time.time()
        embs = norm(enc_d([texts[i] for i in order]))
        t_index += time.time() - t0
        n_chunks += len(texts)
        doc = np.zeros_like(embs)
        doc[order] = embs
        ids = [s.id for s in chunks]
        idset = set(ids)
        by_id = {s.id: s for s in chunks}
        for q in suite.queries:
            qv = norm(enc_q([q.query]))[0]
            dense = [ids[i] for i in np.argsort(-(doc @ qv))[:40]]
            lex = [h.chunk_id for h in search_bm25(st, q.query, limit=2000) if h.chunk_id in idset][:40]
            for fname, w in FUSIONS.items():
                if w is None:
                    top = dense[:5]
                else:
                    sc = {}
                    for r, c in enumerate(dense, 1):
                        sc[c] = sc.get(c, 0) + 1 / (60 + r)
                    for r, c in enumerate(lex, 1):
                        sc[c] = sc.get(c, 0) + w / (60 + r)
                    top = sorted(sc, key=lambda c: -sc[c])[:5]
                res[fname].append(
                    run_eval._first_relevant_rank([run_eval._span(by_id[c]) for c in top], q.expected)
                )
            gap.append("vocab_gap" in q.tags)
    all_ = [True] * len(gap)
    for fname, ranks in res.items():
        print(f"{name:15} {fname:11} | all {r5(ranks, all_)} | vocab_gap {r5(ranks, gap)}", flush=True)
    print(f"{name:15} index speed: {n_chunks / t_index:.0f} chunks/s ({n_chunks} chunks)", flush=True)
