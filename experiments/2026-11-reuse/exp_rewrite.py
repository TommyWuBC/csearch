# Experiment: original questions vs agent-rewritten queries; grep / BM25 / static dense / fused. Src-only. Not product code.
import sys

sys.path.insert(0, "evals")
from pathlib import Path

import numpy as np
import run_eval
from model2vec import StaticModel

from csearch.core.index.lexical import search_bm25
from csearch.core.index.store import IndexStore

S = Path(__file__).parent
lines = (S / "rewrites.txt").read_text().splitlines()
suites = run_eval.load_suites(Path("evals/labeled_queries"))
flask_ids = [q.id for q in suites[0].queries]
req_ids = [q.id for q in suites[1].queries]
# message order for requests differed from suite order after item 21
req_msg_order = req_ids[:21] + ["requests-json-body", "requests-status-code-names",
                                "requests-case-insensitive-headers", "requests-elapsed", "requests-mount-adapter"]
assert set(req_msg_order) == set(req_ids)
rewrite = dict(zip(flask_ids + req_msg_order, lines))

m = StaticModel.from_pretrained("minishlab/potion-code-16M-v2")


def norm(a):
    a = np.asarray(a, dtype=np.float32)
    return a / np.maximum(np.linalg.norm(a, axis=1, keepdims=True), 1e-9)


res = {}
gap = []
for suite in suites:
    st = IndexStore(suite.repo_path / ".csearch/csearch.db")
    st.__enter__()
    st.migrate()
    chunks = [s for s in st.list_chunks() if s.chunk.file_path.startswith("src/")]
    by_id = {s.id: s for s in chunks}
    ids = [s.id for s in chunks]
    doc = norm(m.encode([f"{s.chunk.file_path} :: {s.chunk.name}\n{s.chunk.text}" for s in chunks]))
    files = [f for f in st.list_file_paths() if f.startswith("src/")]
    for q in suite.queries:
        gap.append("vocab_gap" in q.tags)
        for mode, text in (("original", q.query), ("agent-rewritten", rewrite[q.id])):
            dense = [ids[i] for i in np.argsort(-(doc @ norm(m.encode([text]))[0]))[:40]]
            lex = [h.chunk_id for h in search_bm25(st, text, limit=2000) if h.chunk_id in by_id][:40]
            sc = {}
            for r, c in enumerate(dense, 1):
                sc[c] = sc.get(c, 0) + 1 / (60 + r)
            for r, c in enumerate(lex, 1):
                sc[c] = sc.get(c, 0) + 1 / (60 + r)
            fused = sorted(sc, key=lambda c: -sc[c])[:5]
            spans = lambda cs: [run_eval._span(by_id[c]) for c in cs]  # noqa: E731
            for runner, ranked in (
                ("ripgrep", run_eval._run_ripgrep(suite.repo_path, files, text)),
                ("BM25", spans(lex[:5])),
                ("static dense", spans(dense[:5])),
                ("hybrid", spans(fused)),
            ):
                res.setdefault((mode, runner), []).append(run_eval._first_relevant_rank(ranked, q.expected))


def r5(ranks, mask):
    sel = [r for r, k in zip(ranks, mask) if k]
    return f"{sum(r is not None and r <= 5 for r in sel):2}/{len(sel)}"


for (mode, runner), ranks in res.items():
    print(f"{mode:16} {runner:13} | all {r5(ranks, [True] * len(gap))} | vocab_gap {r5(ranks, gap)}")
