# TICKETS.md — csearch implementation queue

This is the dedicated ticket tracker for active implementation work. `AGENTS.md`
remains the operational authority for invariants, architecture, scope, and gate
rules; this file owns the reviewable ticket queue.

Status legend:

- `DONE` — implemented and verified in a prior session.
- `TODO` — not started.
- `BLOCKED` — requires a human decision or an upstream gate.

## Active ticket order

### 2026-12-25 — independent branch · protect strong semantic matches

Status: `DONE` · Negative result on historical transfer. Retained existing fusion. Goal: handle questions phrased differently from the code using
the existing two retrieval legs. Done when the frozen rule improves labeled top-five and gap hits,
preserves first and top-five hits on the historical full-message check and deep candidate coverage
on the pooled full messages, and both generated reports and tests are recorded. Otherwise document
the negative result and keep the old ranking. Files: fusion, engine, harness, tests, audit and logs.
Risks: I5, I8, benchmark reuse, exact identifier regressions and misleading explanations.

### 2026-12-25 — independent branch · bound repeated JavaScript text

Status: `DONE` · verified on the Codex branch. A 146,843-byte Vue bundle in the cached NiceGUI tree expands to
96,693,399 bytes across 838 chunk bodies with only five distinct texts. Line 5 repeats 734 times.
The TypeScript chunker extracts whole lines for each definition. Splitting by lines cannot shrink
one long line. This also gives an unrelated function the wrong words in FTS and the snippet.

Reproduce with adjacent one-line functions and a mixed Unicode line. Investigate extracting exact
Tree-sitter byte spans when definitions share lines. Preserve indentation, JSDoc, exports and the
correct line ranges. Check module and long-line behavior, and version the indexing change so existing
databases cannot silently mix versions. Measure bytes, first-index time, disk usage and query noise.
Done after regression tests, unchanged-file reindex, and generated before/after evals. Risks: I6–I9.
Files: TypeScript chunker, engine index identity, focused tests, evaluation and notes.

### 2026-12-25 — independent branch · locate evidence for offline ranking

Status: `DONE` · See FUSION_EVIDENCE.md. Goal: explain the 47 full-message top-five misses with a correct span
already in the two lists of 40. Use the frozen pre-JS captures from the 148-pair audit, compare
against successful queries and separate code-rich messages from plain questions. Count the ranks
in each leg and the share obscured by competing chunks of the same file or symbol. Done when a
reproducible diagnostic accounts for all 148 and identifies a testable cause or records no signal.
Files: experiments/2026-12-lookup/fusion_audit.py, focused tests and logs. Risks: I8, broad spans
and benchmark reuse. No default changes, new labels, live experiments or external calls.

### 2026-12-25 — independent branch · verify the entry-file penalty separately

Status: `DONE` · See ENTRY_CHECK.md. Only one additional top-five hit, on a partial class.
Retain the current weights. Test the frozen non-module exception from FUSION_EVIDENCE.md on earlier
spent lookup questions outside the 73 discovery repos, using the current chunker and cached local
data. Check eligibility before inspecting results. Reuse the product ranker on identical candidates.
Done when a paired result or specific data limitation is recorded, including first-place and top-five
losses, repo counts and enclosing-class hits. No retuning, paid calls, live sets or default changes.
Files: fusion_audit.py, tests and research notes. Risks: benchmark reuse, I8 and path bias.

### 2026-12-25 — independent branch · prevent excessive padding during indexing

Status: `DONE` · Granite now limits multi-row padding. Both real snapshot candidate lists
and both harness reports reproduced exactly. See the 2026-12-25 research record.
A short Unicode input in Next.js expanded to 4,222 tokens.
It padded a batch of 16, exhausting the GPU budget. Reproduce with the pinned tokenizer and
a synthetic dense Unicode input first. See .work/entry/prep.log and the research record.
Bound batch width using token length or a verified conservative bound. Preserve input order,
vectors within numerical tolerance, truncation behavior and ordinary batching. Avoid an extra
full tokenization pass if possible. Done when regression tests, measured peak memory and
throughput, unchanged-file skips, candidate parity and both eval reports are recorded.
Files: core/index/embedder.py, tests/test_embedder.py and logs. Risks: I1, I7, I8, I9.

### 2026-12-25 — independent branch · identify retained memory during large indexes

Status: `TODO` · medium. Peak footprint was still 11.5 GiB on Next.js. Separate live
inputs, vectors and device allocations from memory retained as sequence lengths vary.
Start with matched, bounded samples in fresh processes. Compare repeated versus varied
lengths at similar total tokens and batch counts. Measure peak and end footprint, throughput
and vector storage costs before proposing a change. Keep the subprocess limits in the
research record. Done when a reproducible diagnostic identifies a material contributor
or documents what the measurements cannot distinguish. No engine or ranking changes.
Files: experiments/2026-12-lookup/padding_cost.py, research notes. Risks: shared-machine
noise, mistaking process footprint for device memory and duplicate tokenization overhead.

### 2026-12-25 — independent branch · fresh-process offline lookup

Status: `DONE` · 52 paired searches, 306 ms median, identical output · owner-directed work on `codex/instant-lookup`.
Goal: keep the pinned embedding space and quality while avoiding full model runtime startup for one query.
Done when fresh-process median falls below 500 ms on a small prebuilt index here, parity checks and both
harnesses are recorded, a missing accelerator falls back cleanly and keyless tests pass. Expected files:
embedder.py, tests, benchmark notes and documentation. Risks: I1, I5, I7, I8 and silent numerical drift.

### 2026-12-24 review — protect the previous index on a forced rebuild

Status: `DONE` (2026-12-24, Claude: rebuilds go to `<db>.rebuild`, swapped in with `os.replace` on success and deleted
on any failure; tests for a failed embed and for unparsable files, which are now indexed empty instead of aborting) ·
urgent product fix · medium. Files: `src/csearch/core/engine.py`, `tests/test_engine.py`.
Goal: keep the last usable database through every failed model change. A local probe indexed one file,
then raised in the new embedder under `force=True`. The old two chunks vanished and status showed an empty
database with the new model. The CLI recommends this path for upgrades.

Build the replacement in a unique sibling file. Close and validate it before atomic replacement. Clean up
only the temporary database on exceptions. Keep SQL in the store and leave incremental updates alone.
Done when injected embedding and write failures preserve the old identity, counts and a working query,
a successful model switch replaces all three, and no temporary files remain. Test first build failure too.
Risks: I7 model identity, I9 incrementality, disk space for two databases during a rebuild.

### 2026-12-24 review — restore real first-result acceptance on the CLI

Status: `DONE` (2026-12-25, Codex branch, both harnesses unchanged) · medium. Files: `src/csearch/core/search/fuse.py`, query tests,
and generated evaluation deltas. Goal: meet AGENTS §14 step 3 using the actual default model.

Index a clean copy of `tests/fixture_repo` and run `csearch query "parse configuration from environment"
--repo <copy> --json`. Granite puts the module first and function second. Keywords reverse them.
The fused scores tie and chunk ID puts lines 1–5 before the function at 17–20. The CLI tests substitute
a deterministic embedder that favors the function. Add a slow pinned-model CLI test and a fast synthetic
tie case with reversed insertion order. Test an evidence-based secondary sort on exact ties, such as best
lexical rank then stable location. Check broader effects before choosing it. Never special-case the fixture.
Done when the actual first span covers the function, the fake tests still pass, and both harness deltas
are generated and reviewed. Risks: I5, I8 and changing rank for other ties without checking recall.

### 2026-12-24 review — reject incomplete comparisons before judging or announcing results

Status: `TODO` · urgent research fix · medium. Files: `experiments/2026-12-lookup/pool.py`,
`tests/test_research_integrity.py`. Goal: every advertised system accounts for every question exactly once.

Repro: pass one correct prediction for a two-question split. The scorer prints 1/2 and zero unjudged.
Check the declared systems before generating cards. Compare run IDs against the split before converting
to dictionaries. For shared agent caches check all expected IDs while allowing unrelated splits.
Distinguish explicit empty answers from missing output. Refuse to overwrite pending cards. Require every
non-gold alternative to have a judgment before a final or paired comparison. Keep partial diagnostics labeled.
Done when missing system, missing ID, duplicate ID, foreign run ID, pending map and unjudged alternative
all fail clearly in fixtures. A complete run including an explicit abstention must reproduce its old score.
Risks: I8, blindness and frozen denominators. Preserve the active run and its labels.

### 2026-12-24 review — preserve citation order when reporting first-answer accuracy

Status: `TODO` · urgent before first-citation claims · medium. Files: research `agent.py`, lookup `pool.py`,
`tests/test_research_integrity.py` and report notes. Goal: explain exactly which citation was measured.

Give `locate` an unmappable line followed by a valid symbol. The pool currently credits the later symbol
as the first answer. Retain original positions, distinguish unmapped from empty, and name the old measure
“first mappable symbol”. Keep the frozen comparison intact. Obtain owner review before changing any metric.
Done when unmapped-first, duplicate, ambiguous suffix and normal citations have regression coverage and
the report identifies any promoted citations. Risks: I8, changing a baseline after seeing predictions.

### 2026-12-24 review — scope the relay status to the current checkpoint

Status: `TODO` · urgent before unattended handoff · simple. Files: `scripts/relay.py`, `tests/test_relay.py`.
Goal: read only the current Live status. A missing Live status let a superseded DONE stop eligibility.
Require one valid status at the start of Live before history or a subheading. Surface malformed input
explicitly in status and the automation log. Never use a historical value as a fallback.
Done when tests cover all three valid states, absent and duplicate status, and stale DONE or WAITING in
history. Use fixtures only, with no real agent launch. Risk: unattended agent starts or missed takeovers.

### 2026-12-24 review — verify research ranking and replay independently

Status: `TODO` · before reusing research code on new data · medium. Files: research `run.py`, lookup
`product_eval.py`, `tests/test_research_integrity.py`. Goal: preserve repeatability of historical evidence.
First pin the historical product comparison to its original engine or fail explicitly with replay instructions.
The old `lexr` builder calls a removed class. Confirm saved dumps still compare and a clean miniature replay
works under the documented version. Separately exercise an empty lexical list and missing vectors during
research fusion. Exclude nonmatches before assigning ranks in a new version, test that the dense winner
survives, and measure the delta on spent sets only. Risks: I8, invalidating frozen caches or old results.

Review details and remaining reporting limitations are in
[`PEER_REVIEW_2026-12-24.md`](experiments/2026-12-lookup/PEER_REVIEW_2026-12-24.md).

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
