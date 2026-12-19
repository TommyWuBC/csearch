# TICKETS.md — csearch implementation queue

This is the dedicated ticket tracker for active implementation work. `AGENTS.md`
remains the operational authority for invariants, architecture, scope, and gate
rules; this file owns the reviewable ticket queue.

Status legend:

- `DONE` — implemented and verified in a prior session.
- `TODO` — not started.
- `BLOCKED` — requires a human decision or an upstream gate.

## Active ticket order

### Research audit follow-up — candidate keys collapse distinct spans (2026-12-05)

Status: `TODO` before relabeling lookup or claiming precise-location accuracy.
Problem: research results and pooled labels identify candidates by `file:symbol`. HTTPX `BaseClient.base_url`
has separate getter (267–272) and setter (274–276) spans under one key; `pool.code_of` shows only the first.
The independent audit initially disagreed after seeing the setter. That is an identity ambiguity, not a proven
annotation error. Split classes have a related granularity issue. `pool inspect` now reports every matching span.
Fix direction: preserve span identity through ranking, caches and judging in a separately versioned research
format; explicitly define when class fragments count as an answer. Do not silently migrate frozen labels.
Done: getter/setter and split-class regression cases preserve the selected span; a versioned dataset/report
and annotation migration are reviewed before scoring. Expected files: research run.py, pool.py, versioned labels,
integrity tests. Invariants: eval integrity, unchanged published comparison denominators; owner review for labels.

### Audit follow-up — confidence floor cannot reject unrelated queries (2026-12-04)

Status: `TODO` (before using confidence for offline/agent routing).
Problem: in `core/search/fuse.py`, every dense rank-1 hit contributes 1/61, exceeding the 1/100 floor even when
the query is unrelated. A nonempty index therefore cannot signal `no_confident_match` in normal retrieval.
Fix direction: retain evidence about match strength, define a calibration protocol with both relevant and
irrelevant queries, and evaluate abstention coverage/error before selecting a threshold. Do not just raise the
RRF constant or change the score/schema meaning. Any new eval labels need the normal owner review.
Expected files: `core/search/retrieve.py`, `core/search/fuse.py`, query tests and an eval delta report.
Done: unrelated-query cases can abstain while vocabulary-gap recall remains measured; keyless and schema tests
pass; before/after retrieval and abstention results recorded. Invariants: I6, I8, zero-key baseline.


1. T1 — DONE
2. T2 — DONE
3. T3 — DONE
4. T4 — DONE
5. T5 — DONE
6. T6 — DONE
7. T7 — DONE
8. T7.1 — DONE
9. T7.2 — BLOCKED
10. T8 — DONE
11. T9 — DONE
12. T10 — BLOCKED
13. T10.1 — TODO

T11+ are still described in AGENTS.md §17–§19 because their branch selection depends on
the G1 verdict and later milestone state.

---

## M1 / M2 tickets

### T1 — Scaffold + schema contract

Status: `DONE`

Goal: Set up the uv project skeleton, CI, formatter/linter/test tooling, and the frozen
v1 output schema contract.

Expected files:

- `pyproject.toml`
- `.github/workflows/ci.yml`
- `src/csearch/core/schema.py`
- `tests/fixtures/result_v1.json`
- schema round-trip tests

Invariants most at risk:

- I5 — stdout is data
- I6 — schema versioning

Original scope:

`core/schema.py` pydantic models (`QueryResult`, `ResultItem`, `RelatedItem`,
`IndexMeta`, `schema_version="1.0"`); golden fixture `tests/fixtures/result_v1.json` +
round-trip test.

Done condition:

pytest green in CI; fixture matches AGENTS.md §6 shape exactly.

---

### T2 — Python chunker

Status: `DONE`

Goal: Add the first language chunker for Python source.

Expected files:

- `src/csearch/core/chunker/base.py`
- `src/csearch/core/chunker/python.py`
- Python chunker fixtures and tests

Invariants most at risk:

- I4 — core is headless
- I9 — stable incremental indexing inputs

Original scope:

`core/chunker/base.py` (`Chunk` dataclass, language registry) + `python.py`:
functions/methods/classes + module chunk; ~1,500-token split with overlap; extract name,
docstring, identifiers, content_hash. Fixture file with nested classes, decorators,
async defs, and same-name methods in two classes; exact span assertions.

Done condition:

spans exact; hashes stable across runs.

---

### T3 — Store + embedder interfaces

Status: `DONE`

Goal: Add the SQLite persistence layer and embedding abstraction.

Expected files:

- `src/csearch/core/index/store.py`
- `src/csearch/core/index/embedder.py`
- store/embedder tests

Invariants most at risk:

- I1 — zero-key baseline
- I7 — model identity is index identity
- I9 — incremental/idempotent indexing

Original scope:

`core/index/store.py`: chunks, chunks_fts (FTS5), vectors (sqlite-vec), files, meta
tables + migrations. `core/index/embedder.py`: `Embedder` protocol, `FakeEmbedder`
(deterministic), `LocalEmbedder` stub recording model id to meta.

Done condition:

store round-trips chunks; FakeEmbedder tests need no model download.

---

### T4 — `csearch index` + `status` (Python-only)

Status: `DONE`

Goal: Wire the first end-to-end indexing command and status command.

Expected files:

- `src/csearch/core/engine.py`
- `src/csearch/core/walk.py`
- `src/csearch/core/config.py`
- `src/csearch/cli/main.py`
- CLI/engine tests

Invariants most at risk:

- I4 — core is headless
- I5 — stdout is data
- I7 — model identity is index identity
- I9 — incremental/idempotent indexing

Original scope:

`core/engine.py` facade + `cli/` typer app. Walk repo respecting `.gitignore`;
incremental via file hashes; logs → stderr; real `LocalEmbedder` (default local code
model) behind a `slow` pytest marker.

Done condition:

M1 acceptance test 2 passes; `status` reports counts, model id, staleness.

---

### T5 — Lexical leg

Status: `DONE`

Goal: Implement identifier-aware lexical retrieval over the SQLite FTS table.

Expected files:

- `src/csearch/core/index/lexical.py`
- store FTS population updates
- lexical tests

Invariants most at risk:

- I4 — core is headless
- I8 — retrieval changes must be evaluated once harness exists

Original scope:

`core/index/lexical.py`: camelCase/snake_case identifier splitting; FTS5 population
(name + split identifiers + docstring + comments); BM25 top-k function with tests
(`"checkout form"` finds `checkCheckoutFields` with no embeddings involved).

Done condition:

lexical-only retrieval works end-to-end on the fixture repo.

---

### T6 — `csearch query` hybrid

Status: `DONE`

Goal: Add the first query command and hybrid retrieval path.

Expected files:

- `src/csearch/core/search/retrieve.py`
- `src/csearch/core/search/fuse.py`
- `src/csearch/core/engine.py`
- `src/csearch/cli/main.py`
- query tests

Invariants most at risk:

- I2 — no generative LLM in query path
- I4 — core is headless
- I5 — stdout is data
- I6 — schema shape
- I7 — model identity is index identity

Original scope:

`core/search/retrieve.py` (dense top-40 + lexical top-40), `fuse.py` (RRF k=60),
score floor → `no_confident_match`; assemble schema output with `matched_via`,
placeholder explanation, snippet (first 3 lines), `open` commands; `--json` and
minimal pretty print; exit codes per AGENTS.md §5.

Done condition:

M1 acceptance tests 3–6 pass.

---

### T7 — Eval harness + G1 run

Status: `DONE`

Goal: Create the retrieval eval harness and record the first G1 result.

Expected files:

- `evals/run_eval.py`
- `evals/queries/<repo>.yaml`
- `evals/REPORT.md`
- CI workflow updates
- eval harness tests

Invariants most at risk:

- I1 — zero-key baseline
- I8 — eval-first quality reporting
- A2/I3 — Graphify gate discipline

Original scope:

`evals/queries/<repo>.yaml` format (`query`, `expected` file+line-ranges, `tags`);
runners for ripgrep / lexical / dense / hybrid; recall@1/@5 + MRR overall and
per-tag; writes `evals/REPORT.md`. Starter set: ≥10 queries against a public mid-size
repo, wired into CI; separately, the ≥30-query personal-repo set (human supplies labels
— agent must ask, not invent them, per AGENTS.md §12).

Done condition:

M1 acceptance tests 7–8 pass; G1 verdict committed.

Notes:

The current report records G1 as failed/ineligible because the committed starter set does
not meet the full AGENTS.md §10 labeled-set requirements.

---

### T7.1 — Fix lexical query strategy + clarify G1 report status

Status: `DONE`

Goal: Clean up the T7 smoke eval semantics before proceeding deeper into retrieval work.
The current report says `G1 Verdict: FAIL`, but the actual situation is more precise:
the starter smoke set is not eligible for a real G1 verdict because the dataset
requirements are unmet. The lexical leg also returns no eval hits because query
preparation is too strict.

Expected files:

- `src/csearch/core/index/lexical.py`
- `evals/run_eval.py`
- `evals/REPORT.md`
- lexical/eval tests

Invariants most at risk:

- I5 — stdout/data purity if CLI paths are touched
- I8 — eval numbers must be generated, not hand-edited
- I10 — keep this as a mini-ticket; do not expand into full retrieval remediation

Scope:

- Change report wording from `G1 Verdict: FAIL` to a clearer split, such as:
  - `G1 Verdict: INELIGIBLE`
  - `Starter smoke result: FAIL` or `Starter smoke result: PASS`
  - `Reason: dataset requirements unmet`
- Fix lexical query preparation:
  - remove stopwords;
  - avoid strict `AND` over all query terms;
  - use OR/union-style matching or per-token BM25 retrieval.
- Keep tests proving `"checkout form"` finds `checkCheckoutFields`.
- Rename the fake ripgrep runner if it is not literal ripgrep:
  - prefer `token_baseline`; or
  - implement actual ripgrep separately later.

Done condition:

`uv run pytest`, `uv run ruff check .`, and `uv run python evals/run_eval.py` pass.
`evals/REPORT.md` distinguishes true G1 eligibility from the starter smoke result.
Lexical eval results are nonzero on obvious keyword-overlap queries without breaking the
existing checkout-form regression.

---

### T7.2 — Eligible G1 dataset + literal ripgrep baseline

Status: `BLOCKED`

Goal: Convert the current starter smoke eval into a true AGENTS.md §10 G1 gate run.

Why blocked:

The official G1 gate requires at least 30 labeled queries across at least 2 real repos,
including at least 10 true `vocab_gap` queries. Per AGENTS.md §12, personal-repo eval
labels must come from a human; agents must not invent labels after seeing retrieval
results. This ticket also needs a real ripgrep baseline, whereas the current
`token_baseline` runner is explicitly only token-overlap retrieval.

Expected files:

- `evals/run_eval.py`
- `evals/queries/*.yaml`
- `evals/REPORT.md`
- eval harness tests

Invariants most at risk:

- I1 — zero-key baseline
- I8 — eval numbers must be generated, not hand-edited
- A2/I3 — product Graphify remains blocked until G1 truly passes

Scope:

- Add a literal ripgrep runner separately from `token_baseline`, or clearly model the
  exact command-line baseline used for G1.
- Add/validate an eligible labeled set:
  - at least 30 queries;
  - at least 2 real repositories;
  - at least 10 `vocab_gap` queries;
  - human-supplied labels for personal repos.
- Keep `token_baseline` available as a deterministic CI smoke comparator if useful.
- Regenerate `evals/REPORT.md` so `G1 Verdict` is `PASS` or `FAIL` only when the dataset
  requirements are satisfied.

Done condition:

`uv run pytest`, `uv run ruff check .`, and `uv run python evals/run_eval.py` pass.
`evals/REPORT.md` contains an eligible official G1 verdict generated from the harness.

---

### T8 — TypeScript/TSX/JS chunker

Status: `DONE`

Goal: Extend chunking and indexing beyond Python into TypeScript, TSX, and JavaScript.

Expected files:

- `src/csearch/core/chunker/typescript.py`
- language registry updates
- TS/TSX/JS fixtures and tests
- mixed-language fixture repo updates

Invariants most at risk:

- I4 — core is headless
- I10 — ticket size; split if tree-sitter setup balloons

Original scope:

`core/chunker/typescript.py` via tree-sitter grammars: functions, arrow-function consts,
classes/methods, module chunk; fixtures incl. React component file and a `.tsx` with
generics.

Done condition:

span-exact tests; mixed-language fixture repo indexes and queries cleanly.

---

### T9 — Explanations, pretty output, doctor

Status: `DONE`

Goal: Improve user-facing output and add install/environment diagnostics.

Expected files:

- `src/csearch/core/search/explain.py`
- `src/csearch/cli/main.py`
- doctor tests
- pretty output snapshot tests

Invariants most at risk:

- I4 — core remains headless
- I5 — stdout is data
- I6 — no schema drift

Original scope:

`core/search/explain.py`: `matched_via` → one-line sentence templates (identifier hit,
docstring term, semantic similarity, later: graph neighbor); colorized pretty printer in
`cli/`; `csearch doctor` checking Python version, model cache presence, index existence,
sqlite-vec load, key presence only for opted-in api embedder.

Done condition:

pretty output matches a snapshot test; doctor exits 0 on healthy env with no keys.

---

### T10 — Robustness + staleness

Status: `BLOCKED`

Goal: Harden repository walking, query-time staleness reporting, and large-repo behavior.

Expected files:

- `src/csearch/core/walk.py`
- `src/csearch/core/engine.py`
- status/query tests
- performance/report updates if measured

Invariants most at risk:

- I4 — core is headless
- I5 — warnings go to stderr
- I8 — performance/quality numbers come from reports
- I9 — incremental/idempotent indexing

Original scope:

Generated-code filters (`node_modules`, `dist`, `*.min.js`, lockfiles); staleness
detection at query time (hash sample) with stderr warning + `stale_files` in
`index_meta`; large-repo smoke test (clone a 50k-LOC public repo in CI weekly job,
assert index < 15 min / query < 500 ms warm).

Done condition:

M2 performance DoD measured and recorded in REPORT.md.

Implementation note:

The robustness portion is implemented and tested: generated/vendor filters, deterministic
query-time stale-file sampling, stderr-only warnings, a generated performance harness, and
a scheduled pinned-repository CI job. T10 is not `DONE` because the real local-model cold
index benchmark exceeded the 15-minute limit on a 55,112-line Transformers 4.57.6 source
snapshot. Warm full-query p50 passed at 100.263 ms. T10.1 owns the remaining performance
remediation and report evidence.

---

### T10.1 — Cold-index performance remediation + M2 closure

Status: `TODO`

Difficulty: `HARD`

Goal: Bring real local-model cold indexing below 15 minutes on a reproducible 50k+ LOC
repository without weakening retrieval quality, changing the default model, or hiding
failed measurements.

Why this follow-up exists:

- A first 67,448-line run exceeded 15 minutes while embedding files independently.
- Cross-file batching exposed SentenceTransformers' default batch of 32 attempting a
  103 GB CPU attention allocation for long chunks.
- A fixed batch of 2 was memory-safe but still exceeded the time limit.
- Adaptive batches (16 short / 4 medium / 1 long) were memory-safe but still exceeded the
  15-minute limit on 2,132 chunks from a deterministic 55,112-line real-code snapshot.
- The full warm query path passed: 100.263 ms p50 over five timed queries.

Expected files:

- `src/csearch/core/index/embedder.py`
- `src/csearch/core/engine.py`
- `evals/run_performance.py`
- `evals/performance.json`
- `evals/REPORT.md`
- performance regression tests

Invariants most at risk:

- I7 — model identity must remain stable and symmetric
- I8 — retrieval-impacting changes require an eval delta
- I9 — batching must preserve incremental/idempotent indexing
- I10 — split further rather than mixing model, chunking, and storage experiments

Scope:

- Add stage/chunk-length throughput telemetry and ensure timeout/failure evidence is written
  even when a benchmark does not complete.
- Profile long-chunk model throughput separately from parsing, SQLite, and short chunks.
- Try behavior-preserving levers first: bounded streaming batches, reduced Python object
  conversion overhead, transaction/write batching, and safe model execution settings.
- Any proposal to change the 1,500-token chunk policy or shipped embedding model must first
  run the retrieval eval and then stop for human sign-off under AGENTS.md §12.
- Re-run the pinned weekly FastAPI job and a local 50k+ LOC benchmark.

Done condition:

`evals/performance.json` is generated by the harness from a completed real local-model run;
`evals/REPORT.md` records cold index under 900 seconds and warm query p50 under 500 ms;
Ruff, full pytest, garbage-key pytest, and the retrieval eval are green. Only then mark T10
and T10.1 `DONE` and declare M2 complete.
