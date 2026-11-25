# Experiment: re-rank existing vectors/FTS with chunk filters (no re-embedding). Not product code.
import sys; sys.path.insert(0, "evals")
from pathlib import Path
from csearch.core.index.embedder import create_embedder
from csearch.core.index.lexical import search_bm25
from csearch.core.index.store import IndexStore
from csearch.core.search.fuse import RankedCandidate, reciprocal_rank_fuse
import run_eval

emb = create_embedder("local")
CONFIGS = {
    "as-is": lambda c: True,
    "src only": lambda c: c.file_path.startswith("src/"),
    "no class chunks": lambda c: c.kind != "class",
    "src only + no class": lambda c: c.file_path.startswith("src/") and c.kind != "class",
}
rows = {name: {"rg": [], "lex": [], "dense": [], "hybrid": [], "gap": []} for name in CONFIGS}
gap_dense_ranks = []
for suite in run_eval.load_suites(Path("evals/labeled_queries")):
    with IndexStore(suite.repo_path / ".csearch/csearch.db") as st:
        st.migrate()
        chunks = {s.chunk_id: s.chunk for s in st.list_chunks()} if hasattr(st.list_chunks()[0], "chunk_id") else None
        all_chunks = st.list_chunks()
        n = len(all_chunks)
        for q in suite.queries:
            vec = emb.embed_texts([q.query])[0]
            dense_all = st.search_vectors(vec, limit=n)
            lex_all = search_bm25(st, q.query, limit=n)
            get = {}
            def chunk(cid):
                if cid not in get: get[cid] = st.get_chunk(cid)
                return get[cid]
            for name, keep in CONFIGS.items():
                d = [cid for cid, _ in dense_all if keep(chunk(cid).chunk)][:40]
                l = [h.chunk_id for h in lex_all if keep(chunk(h.chunk_id).chunk)][:40]
                dc = [RankedCandidate(chunk_id=c, rank=i, matched_via="vector") for i, c in enumerate(d, 1)]
                lc = [RankedCandidate(chunk_id=c, rank=i, matched_via="lexical") for i, c in enumerate(l, 1)]
                hy = [h.chunk_id for h in reciprocal_rank_fuse(dc, lc, limit=5)]
                files = sorted({chunk(cid).chunk.file_path for cid in get} | set(st.list_file_paths()))
                if name.startswith("src"):
                    files = [f for f in st.list_file_paths() if f.startswith("src/")]
                else:
                    files = st.list_file_paths()
                rg = run_eval._run_ripgrep(suite.repo_path, files, q.query)
                spans = lambda ids: [run_eval._span(chunk(c)) for c in ids]
                r = rows[name]
                r["rg"].append(run_eval._first_relevant_rank(rg, q.expected))
                r["lex"].append(run_eval._first_relevant_rank(spans(l[:5]), q.expected))
                r["dense"].append(run_eval._first_relevant_rank(spans(d[:5]), q.expected))
                r["hybrid"].append(run_eval._first_relevant_rank(spans(hy), q.expected))
                r["gap"].append("vocab_gap" in q.tags)
                if name == "src only + no class" and "vocab_gap" in q.tags:
                    full = [cid for cid, _ in dense_all if keep(chunk(cid).chunk)]
                    gap_dense_ranks.append((q.id, run_eval._first_relevant_rank(spans(full), q.expected)))
def r5(ranks, mask=None):
    sel = [r for r, m in zip(ranks, mask)] if mask is None else [r for r, m in zip(ranks, mask) if m]
    return f"{sum(x is not None and x <= 5 for x in sel)}/{len(sel)}"
print(f"{'config':22} | {'grep':6} {'kw':6} {'dense':6} {'hybrid':6} | gap: {'grep':5} {'kw':5} {'dense':5} {'hybrid':5}")
for name, r in rows.items():
    g = r["gap"]
    print(f"{name:22} | {r5(r['rg'],[True]*len(g)):6} {r5(r['lex'],[True]*len(g)):6} {r5(r['dense'],[True]*len(g)):6} {r5(r['hybrid'],[True]*len(g)):6} | {r5(r['rg'],g):9} {r5(r['lex'],g):5} {r5(r['dense'],g):5} {r5(r['hybrid'],g):5}")
print("vocab_gap: rank of right answer in dense leg (src only + no class):", gap_dense_ranks)
