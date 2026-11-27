## 2026-07-09 — Codex — T1 scaffold and schema contract

Built the first ticket’s project scaffold around uv, pytest, ruff, and a GitHub Actions CI workflow. Added the frozen v1 query-result schema in `core/schema.py` with a golden JSON fixture and round-trip test matching the AGENTS.md §6 / CLAUDE.md §2 shape. Local verification found an interrupted/broken `.venv`, so it was recreated with uv and then both `uv run ruff check .` and `uv run pytest` passed. No Graphify product code was touched; the next real ticket is T2, the Python chunker.

## 2026-07-09 — Codex — T2 Python chunker

Implemented the Python chunking layer with an immutable `Chunk` dataclass, a minimal language registry, and an `ast`-based walker that builds a parent map to classify methods versus nested functions. The chunker includes decorator lines in `start_line`, uses qualified names like `Outer.Inner.collide` to disambiguate same-name methods, extracts docstrings with `ast.get_docstring`, collects raw identifiers from names/args/attributes/import aliases, and hashes normalized chunk text with SHA-256 for stable reruns. Oversized chunks are split by a simple source-token approximation with configurable overlap, keeping split spans line-based for downstream jump-to-code accuracy. Added a deliberately awkward fixture plus tests for exact spans, identifier/docstring extraction, stable hashes, split overlap, and registry dispatch; `uv run pytest` and `uv run ruff check .` are green, and the coding-assistant Graphify graph was refreshed without adding any product graph adapter code.

## 2026-07-09 — Codex — T3 store and embedder interfaces

Added the first persistence layer in `core/index`: `IndexStore` applies a user-versioned SQLite migration and owns the `files`, `chunks`, `chunks_fts`, `vectors`, and `meta` tables. Chunk rows round-trip back into the T2 `Chunk` dataclass, FTS5 is populated from names/identifiers/docstrings/text, replacement deletes stale chunk/FTS/vector rows for a file, and vectors are packed as little-endian float32 blobs so tests can verify persistence without introducing a new runtime dependency. Added `Embedder` as a protocol, `FakeEmbedder` as a deterministic SHA-256-derived unit-vector generator for tests, and `LocalEmbedder` as a stub that exposes the planned local model id/dims without downloading anything. The T3 tests cover migration/table creation, embedder metadata, DB reopen round-trips, FTS lookup, replacement cleanup, fake-vector determinism/model-id sensitivity, and local-stub failure mode; `uv run pytest` reports 13 passing tests and ruff is clean.

## 2026-07-09 — Cursor — T4 index CLI and engine

Wired the first end-to-end indexing path: `RepoConfig` resolves explicit `--repo` paths, `RepoWalker` discovers `.py` files while honoring `.gitignore` and hardcoded skips (`.csearch`, `graphify-out`, caches), and `index_repository` chunks via T2, embeds via injectable `Embedder`, and stores through `IndexStore` with SHA-256 incremental skips and deletion of removed files. Added `csearch index` and `csearch status` typer commands (`cli/main.py`) with stderr-only logging and empty stdout on index; `LocalEmbedder` now loads `jinaai/jina-embeddings-v2-base-code` through sentence-transformers behind a `@pytest.mark.slow` test. Added `tests/fixture_repo` plus engine/CLI tests including idempotency (`0 chunks embedded` on re-run). Fast suite: 22 passed with `-m "not slow"`; ruff clean.

## 2026-07-09 — Cursor — T5 lexical leg

Added `core/index/lexical.py` as the sole owner of identifier splitting and BM25 query shaping. `split_identifier` handles camelCase, PascalCase acronyms (`HTTPResponse`, `XMLHttpRequest`), snake_case, kebab-case, and digit boundaries; `build_fts_document` writes split name/identifier tokens plus docstring and `#` comments into FTS5. Store FTS schema swapped the raw `text` column for `comments` so lexical search is not drowned by full source bodies. `search_bm25("checkout form")` ranks `checkCheckoutFields` on the new fixture without any embeddings. Fast suite: 29 passed with `-m "not slow"`; ruff clean.

## 2026-07-09 — Codex — T1–T5 review pass

Reviewed the codebase after Cursor’s T4/T5 work against AGENTS.md rather than treating the handoff at face value. The fast suite is good (`uv run pytest -m "not slow"`: 29 passed / 1 deselected) and ruff is clean, but the review found blockers that make a “project is up to plan” WIKI premature: CI still runs unfiltered `uv run pytest` even though the slow local-model test timed out after 3 minutes, `core/config.py` still falls back to `Path.cwd()`, the vector table is not sqlite-vec-backed, relay docs are ignored by `.gitignore`, and generated command/index artifacts are present. No `WIKI.md` was created; the next pass should fix or explicitly accept those emergency review tickets before T6.

## 2026-07-09 — Codex — Emergency fixes and WIKI

Resolved the T1–T5 review blockers before writing project documentation. The slow local-model test is now opt-in via `CSEARCH_RUN_SLOW=1`, CI explicitly blanks common API-key env vars, cwd/git-root detection moved from `core.config` to the CLI boundary, vector persistence now uses a sqlite-vec `vec0` virtual table with a nearest-neighbor regression test, relay docs are no longer ignored, and generated `out.txt` / `err.txt` / fixture `.csearch` artifacts were removed. CLI tests now index temp copies of `tests/fixture_repo` so test runs do not mutate fixtures. Added `WIKI.md` as a detailed beginner-friendly technical walkthrough of the architecture through T5; `uv run pytest`, `uv run pytest` with garbage API keys, and `uv run ruff check .` all pass, and the coding-assistant Graphify graph was refreshed.

## 2026-07-09 — Codex — T6 hybrid query

Implemented the first end-to-end query path without introducing any product Graphify dependency. `core/search/retrieve.py` now retrieves dense candidates by embedding the query and asking sqlite-vec for top-40 nearest chunks, while the lexical leg reuses the T5 BM25 helper for top-40 FTS hits; `core/search/fuse.py` owns RRF with `k=60`, relative score normalization, and the confidence-floor helper used for `no_confident_match`. The engine-level `query_repository` checks index existence and embedder model/dimension identity, fuses candidates, fetches stored chunks, and emits the frozen v1 schema with first-three-line snippets, simple placeholder explanations, `open` commands, and `related=[]` until the post-G1 graph tickets unblock. The CLI now exposes `csearch query TEXT [--repo PATH] [-n N] [--json] [--no-graph]`, preserving JSON-only stdout for `--json` and mapping missing indexes to exit 2 and embedder mismatches to exit 4. Added focused tests for RRF, schema output on the fixture target function, a vector-only vocabulary-gap query, JSON parseability, mismatch behavior, and no-index behavior; full pytest, ruff, garbage-key pytest, and Graphify refresh all passed.

## 2026-07-09 — Codex — T7 eval harness and G1 record

Built the first retrieval evaluation harness in `evals/run_eval.py` and wired it into CI. The harness loads JSON-compatible `.yaml` query suites without adding a YAML parser dependency, indexes temporary copies of eval repositories, and runs four comparable baselines: a ripgrep-style literal/token overlap baseline, lexical BM25, dense sqlite-vec retrieval, and the T6 hybrid RRF path. It computes recall@1, recall@5, and MRR overall and by tag, then regenerates `evals/REPORT.md` so quality numbers come from code rather than hand-edited prose. Added a small committed starter repo plus 12 labeled queries, including 5 `vocab_gap` tags; because this does not meet the full AGENTS.md §10 labeled-set bar of ≥30 queries across ≥2 repos with ≥10 `vocab_gap`, the G1 verdict is honestly recorded as **FAIL**, keeping product Graphify work blocked. Verification passed with the normal suite, ruff, the eval command itself, garbage API keys set, and the M1 core-boundary greps.

## 2026-07-09 — Codex — Dedicated ticket tracker

Created `TICKETS.md` as the dedicated active ticket tracker and moved the first 10 implementation tickets out of AGENTS.md so AGENTS can stay focused on invariants, architecture, gates, and agent rules. The new tracker marks T1–T7 as done, keeps T8–T10 as todo, and adds the mini-ticket T7.1 before T8 to fix the issues discovered while explaining the first eval report: lexical query prep is too strict, the report should distinguish G1 ineligibility from starter smoke failure/pass, and the fake ripgrep-style runner should be renamed or replaced. AGENTS.md §§15–16 now point agents to `TICKETS.md` for the active queue while leaving branch-dependent T11+ material in AGENTS.md. Ran a consistency check and refreshed the quick Graphify code graph.

## 2026-07-09 — Codex — T7.1 lexical/report cleanup

Applied the T7.1 fixes and regenerated the eval report. The lexical issue was exactly the suspected strict-AND failure: `prepare_fts_query()` required every natural-language query token to appear in a row, so one filler or paraphrased word could zero out the entire BM25 leg. It now removes common stopwords and builds an OR-style FTS expression, while preserving the original `"checkout form"` regression; on the starter eval, lexical moved from 0.000 recall@5 overall to 0.917. The eval harness now calls the old fake ripgrep-style runner `token_baseline` and documents that it is token overlap, not literal ripgrep. `evals/REPORT.md` now reports `G1 Verdict: INELIGIBLE` when dataset requirements are unmet, plus a separate starter smoke result; the smoke result remains FAIL because hybrid does not beat `token_baseline` on this tiny keyword-heavy set. Full pytest, ruff, regenerated eval, garbage-key pytest, and Graphify refresh all passed.

## 2026-07-09 — Codex — T1–T7.1 review and WIKI refresh

Performed a plan-alignment review after T7.1 rather than blindly assuming M1 was complete. The implementation checks are healthy: `uv run pytest` reports 37 passed / 1 skipped, `uv run ruff check .` is clean, and `uv run python evals\run_eval.py` regenerates `evals/REPORT.md`. A core-boundary grep found no `core/` imports from CLI or skill modules; the only `csearch.cli.main` imports are in tests, which is expected for CLI test coverage. The main gap is not an easy code patch: official G1 remains ineligible because the committed eval set has only 12 queries / 1 repo / 5 `vocab_gap` labels and the baseline is `token_baseline`, not literal ripgrep. Added T7.2 as a `BLOCKED` ticket to capture the eligible-dataset + literal-ripgrep work without blocking T8. Updated `WIKI.md` from its older T5-era explanation into a T7.1 tutorial covering the hybrid query pipeline, reciprocal rank fusion, eval harness metrics, the G1 ineligibility distinction, a function/class map, focused test commands, and an interview-ready explanation of the architecture.

## 2026-07-09 — Codex — Minimal v1 query output

Tightened the human-facing `csearch query` output after a manual Windows PowerShell run showed that `--json` correctly emits the full schema but is far too verbose for the v1 everyday UX. The design split is now explicit: default output is one span per line (`file_path:start_line-end_line`), while `--json` remains the complete frozen schema for agents, scripts, and future editor integrations. Implemented this in `src/csearch/cli/main.py` by removing rank/symbol/score/explanation from the pretty path only; no schema fields changed. Added `test_cli_query_pretty_stdout_is_minimal_file_spans` so the default output stays minimal. Also quieted noisy third-party transformer startup logs at the `LocalEmbedder` load boundary, leaving real csearch errors intact. Verified with `uv run pytest` (38 passed / 1 skipped), `uv run ruff check .`, `uv run python evals\run_eval.py`, and a real CLI smoke: `uv run csearch query "checkout form" --repo tests\fixture_repo -n 1` prints exactly `checkout.py:6-15`.

## 2026-07-28 — Codex — T8 TypeScript-family chunking

Added the architecture-approved `tree-sitter` and `tree-sitter-language-pack` runtime dependencies and extended the chunker registry so suffix dispatch has one owner. The new TypeScript-family walker parses `.ts`, `.tsx`, `.js`, and `.jsx`, extracts exported function declarations, arrow-function constants, classes, and qualified methods, includes export statements in exact source spans, collects AST identifiers, produces stable SHA-256 chunk hashes, and applies the same 1,500-token/overlap policy as Python. Repository indexing now walks every registered source suffix, and query result language is derived from the indexed path without changing the SQLite layout or frozen result schema.

Exact-span fixtures cover a generic React TSX component, a generic arrow component, a generic class method, and ordinary JavaScript functions/arrows/classes. A mixed fixture repository test proves a Python+TypeScript index can retrieve `calculateCartTotal` as `cart.ts:6-8` with `language="typescript"`. The only issue during verification was a test that counted `.csearch`—created during indexing—as a source entry; the implementation's five-file count was correct, and the assertion was changed to verify the five supported fixture sources. Final verification: Ruff clean, 45 tests passed with one intentional slow-model skip, and the generated eval report retained its prior metrics.

## 2026-07-29 — Codex — T9 deterministic explanations and doctor

Moved retrieval-provenance wording out of `engine.py` into the sole-owner `core/search/explain.py`, keeping explanations deterministic and query-time LLM-free. The templates understand identifier, documentation, lexical, semantic, and future graph provenance; current hybrid results produce a stable sentence from their lexical/vector sources. The direct terminal UX remains the user-approved minimal `file:start-end` format, with cyan applied only when the terminal supports color, while the frozen JSON schema continues to carry explanations and snippets.

Added `csearch doctor` at the CLI boundary because environment variables and cwd detection are explicitly forbidden in headless `core/`. It verifies Python 3.11+, loads sqlite-vec in an in-memory database through store-owned SQL, reports whether the default local model is cached, and treats a missing index/model download as actionable warnings rather than installation failures. API-key checks are emitted only when index metadata identifies an opted-in `api:` model, preserving the zero-key baseline. Focused T9 verification passed with 14 tests and Ruff.

## 2026-07-29 — Codex — T10 hardening implemented, performance gate still open

Implemented T10's correctness and operability work. `RepoWalker` now rejects `node_modules`, `dist`, `build`, coverage output, minified JavaScript, and common lockfiles before parsing. Query-time staleness checks use a deterministic even sample capped at 64 paths, put the detected count in the frozen `index_meta.stale_files` field, and log the re-index instruction to stderr so `--json` stdout remains parseable; `status` continues to hash every indexed file. Added a generated performance harness with 50k-line, 900-second cold-index, and 500-ms warm-p50 gates plus a weekly pinned FastAPI CI job.

Real performance validation found two non-obvious production issues. A 67,448-line Transformers 4.57.6 snapshot exceeded 15 minutes when files were embedded separately. Refactoring indexing to combine changed chunks exposed SentenceTransformers' default batch of 32 attempting an approximately 103 GB CPU attention allocation for the longest chunks. A fixed batch of two removed the OOM but remained too slow, so `LocalEmbedder` now uses adaptive memory-bounded batches: 16 for text up to 2,000 characters, 4 through 6,000, and 1 for longer text; vectors are restored to original input order, and tests lock down both batch selection and ordering.

The final deterministic benchmark contained 55,112 real Python lines across 300 Transformers model files and produced 2,132 chunks (1,622 short, 316 medium, 194 long). Adaptive batching stayed memory-safe but still did not finish cold indexing inside the 15-minute requirement/tool window, so no passing `performance.json` was fabricated and T10/M2 remain incomplete. A separately measured full warm query over a dimension/model-compatible index passed at 100.263 ms p50 (`278.791, 101.670, 100.263, 97.813, 99.548` ms). Added T10.1 with profiling, timeout-evidence, and behavior-preserving remediation steps; changing chunk size or the shipped model remains gated by retrieval evaluation and human sign-off.

## 2026-09-24 — Codex — T7.2 labeling scaffold and real-repo indexes

Inspected the eval loader and confirmed that labeled data is JSON-compatible YAML with one repository per suite. Each query requires `id`, natural-language `query`, one or more expected spans containing `file`, `start_line`, and `end_line`, plus optional `tags`; `vocab_gap` is expressed as a tag. Because the loader resolves `repo` relative to the suite file, the sibling Requests and Flask checkouts are referenced as `../../../requests` and `../../../flask` from `evals/labeled_queries/`.

Created empty Requests and Flask suite files in that separate directory rather than `evals/queries/`. This separation is intentional: the default directory is exercised in CI and must not require sibling repositories that are not part of the checkout. The labeled suites can be loaded explicitly with `uv run python evals/run_eval.py --queries-dir evals/labeled_queries` after human labels are added. T7.2 remains blocked on >=30 human-labeled queries, >=10 true `vocab_gap` cases, and implementation of the literal ripgrep baseline.

Indexed both real repositories with the shipped local model and existing indexer. Requests completed with 37 files and 869 chunks; Flask completed with 83 files and 1,728 chunks. The initial sandboxed `uv` invocation could not access the user-level uv cache, so the same command was rerun with approved cache access; uv recreated the project environment and indexing then completed successfully.

## 2026-11-25 — Claude Code — First eligible G1 run: FAIL

Built the eligible G1 dataset without contaminating it: a subagent instructed to use no tools wrote 52 natural-language questions about Flask and Requests from general knowledge only; Claude located each answer by reading source directly (csearch was never run before labeling) and the human approved all 52. `vocab_gap` (14 queries) was assigned mechanically: no non-stopword query word appears in the expected code. The harness's `token_baseline` stand-in was replaced by a literal ripgrep runner, an `--embedder local` flag was added, and G1 eligibility now also requires the real model (the CI embedder is a hash stand-in). Result with jina-v2-base-code: hybrid narrowly beats ripgrep overall (R@5 0.231 vs 0.192, MRR 0.167 vs 0.138), but every method, hybrid included, scores 0/14 on vocab_gap, so G1 fails. Diagnosis: dense retrieval returns only whole-class chunks (100% of its top-5), and in Requests most of those are test classes. Verdict not yet committed to REPORT.md pending human direction.

## 2026-11-25 — Claude Code — Overnight re-think: from search to duplicate guard

The human asked whether the 5-month-old plan is still the right one, and whether anyone would use the tool in an AI-first world. Fixed two serious product bugs along the way: the default embedder ran with random weights, and tree-sitter 0.26 segfaulted on real TSX. Research found that coding agents moved to grep (Claude Code; Cursor phasing out its semantic index), that agent-facing semantic search is crowded, and that AI-driven duplication is a growing, documented problem (GitClear; RepoReuse; an Anthropic feature request closed as not planned). Experiments with headless Claude Code on the human's own repos showed that Sonnet finds and reuses helpers 87–97% of the time, but deliberately re-creates known duplicates 72% of the time when real incidents are replayed. A precision-first PostToolUse near-copy warning cut that to 50%, a vague FYI warning did not (67%), and the precise warning fires in about 9% of ordinary runs. Haiku duplicated 12/12 without the guard and 11/12 with it (it ignores the warning). Recommendation and plan are in `docs/DIRECTION.md`; awaiting the human's decision.

## 2026-11-25 — Claude Code — Accuracy push, bigger-sample validation, Claude⇄Codex relay

The human asked for (1) a bigger-sample check of the duplicate-guard idea on public AI-built repos, (2) search
accuracy of at least 80% or the idea gets dropped, (3) a way for Codex and Claude to hand work to each other on usage
limits. Built `experiments/2026-11-accuracy/` (chunk → embed → rerank → evaluate, separate processes) with three
test sets: dev (52 blind Flask/Requests questions), Semble's public benchmark subset (304 questions, 15 repos), and a
held-out blind set (59 questions on umami/httpie/fastify/apptrack, written from docs only and labeled by a separate
agent that never saw engine output). Down-weighting test/example/generated files was the biggest single win (jina-v2
44%→65%, qwen3-0.6b 73% recall@5 on dev). Found and fixed a large TS/JS chunker coverage gap (assignment functions,
inline route handlers, wrapped handlers, types, leftover top-level code; JSDoc as docstring): TS coverage 29–48% →
91–97%, Semble-set BM25 JS 73%→90%, TS 53%→72%. Relay: `scripts/relay.py` + AGENTS.md "Relay protocol" + a local
StopFailure hook in `.claude/settings.local.json`; HANDOFF.md now has a Live section that both agents keep current.
Smoke-tested Codex headless reading the baton, and a dry run of the hand-over loop with a fake Codex.


## 2026-11-25 — Codex — Research takeover and reliable rerank checkpoints

Continued Claude's live accuracy study rather than the older ticket queue. Relay was idle. Preserved the running
held-out embedding worker and all prior uncommitted changes; stopped obsolete waiting shells, including loops
whose `pgrep -f` matched their own command text indefinitely. Found a research-integrity bug in the LLM reranker:
it ignored subprocess exit codes and converted missing/malformed JSON to an empty selection, then cached that
as an all-zero successful ranking. A usage-limit failure could silently look like a retrieval miss and would
never be retried. The script now rejects failures, validates five distinct candidate IDs, fingerprints the full
request and config for safe resume, and checkpoints each completed query with wall time and cost metadata via
atomic replacement. A separate held-out cache preserves the old development evidence. Tests cover failure
responses, candidate validation, interrupted progress, resuming, and config changes: eight pass. Full keyless
pytest: 69 passed / 1 opt-in slow test skipped; Ruff clean. Legacy dev cache has 52 nonempty selections. Cached
agent baseline reproduces 59/59 held-out hits even with exact paths instead of permissive suffix matching.

Added a generated comparison report with exact-path agent scoring, public/private aggregate splits, clear
function-vs-file definitions, fixed held-out settings, and local label/cache hashes plus repository commits.
Avoided another experiment performance bug: `dict.setdefault(key, Repo(...))` rebuilt the full BM25 index on
every question even when already cached; switched to explicit lazy construction without changing ranking.
A durable supervisor under `.work/confirmation/` waits for the inherited embedding job, then runs offline
evaluation, fingerprinted Haiku reranking, and report generation sequentially, stopping on failure. Full
garbage-key suite: 70 passed / 1 opt-in slow skipped; Ruff, diff checks, starter smoke, and Graphify update pass.
Independently recomputed prevalence headline counts/medians from its CSVs (53/56/38 repos, 1.15/5.09/1.98%
copy-paste) and harmful hand-label totals (16/50 and 10/30), matching the existing report.

Additional metric audit: the scratch evaluator's `ndcg10` double-counts overlapping accepted alternatives.
A single result spanning `a.py:1–100` with accepted spans `10–20` and `30–40` produces 1.2263 (>1), because each
label gets a rank-one gain. Did not alter metrics (AGENTS §12 requires approval). Final comparison uses existing
span/file recall, not nDCG; recorded the caveat for Claude. Semble's distinct-file labels do not trigger this
specific overlap case. No product code or approved labels were changed.

Hardened the same rerank failure path further before the held-out API run: ordered `pool.map` would wait for
all queued calls after one failure and discard successes arriving afterward. Switched to completion-order
collection, cancels pending calls on failure, and checkpoints any successful calls already in flight before
raising the error. The interruption test now deliberately completes a success after another query fails,
proving paid work survives that ordering too. Nine focused tests remain green.

## 2026-11-25 (evening) — Claude Code — Held-out confirmation, direction update, usage watch

Took the baton back from Codex. Its confirmation supervisor had failed at the first step (system python without
numpy), so the fixed-config steps were run by hand: held-out (59 blind questions) local qwen3-0.6b + path prior +
20-line windows = 78.0% top-5 / 49.2% top-1 / 89.8% file; plus Haiku top-30 rerank = 89.8% / 86.4% (3.9 s, $0.004
per query); Claude Code Sonnet asked directly = 100% / 100% (~7 s, ~$0.13). Combined with the prevalence study (AI
repos not more duplicated), `docs/DIRECTION.md` now opens with an evening update that supersedes the duplicate-guard
recommendation and lists three options for the human. Added a usage watch to the relay: the status line records
Claude's 5-hour usage, a PostToolUse hook tells Claude to checkpoint at 95%, and at 99% the relay starts Codex after
a 2-minute grace period (tests added). Whether the VS Code extension runs status-line commands is unverified.

## 2026-11-26 (evening) — Claude Code — Small models + index-time descriptions

Committed all prior research to the new branch `explore/accuracy-and-ab`. The human asked whether a smaller, fully
local csearch could be accurate. Tested Haiku-written per-function descriptions (6k held-out functions, 6 min,
$0.98): they lift small models 8–15 points top-1 to Qwen3's level (potion-code static 32→47%, granite-small 36→46%),
and Qwen3 to 58% top-1 / 81% top-5. No local setup approaches 80% top-1. With a Haiku pick from the top 30, a 47M
first stage reaches 83% / 90%, matching Qwen3's 86% / 90%. Details in `experiments/2026-11-accuracy/DESCRIPTIONS.md`.


## 2026-11-26 — Codex — Independent benchmark integrity pass (in progress)

Continued the newer 702-question research plan on `explore/accuracy-and-ab`, superseding older product-direction
waits. Relay idle; preserved the running small-Granite embedding worker. Read research PLAN/LOG and existing
results before coding. The immediate Done condition is a fair development-only comparison with reproducible
numbers, fixed query denominators, source-snapshot isolation, resumable model calls, and a current handoff.

Found two ways the new baseline could mislead. First, keyword candidates came from the correct pre-change commit,
but BM25's IDF and average document length were precomputed over every snapshot. Later/test code therefore changed
scores for earlier requests. The fix keeps the shared term-frequency cache and computes statistics from only
active snapshot keys. A regression appends large future documents and proves the earlier scores cannot change.
Second, missing model picks were silently skipped during scoring: three earlier files contained 220, 214, and 163
rows instead of 221. The evaluator now rejects incomplete caches and checks the picked candidate/source list
against current retrieval. Old numbers and scripts were copied to `.work/pre-codex-20261126/` before changes.

The model runner also allowed incomplete ID lists, retained stale answers when a refresh failed, and only wrote
progress every ten successes. It now requires exactly five distinct valid IDs, checks subprocess failure, writes
each success atomically, drops stale rows before retry, cancels queued work on failure, and preserves successful
in-flight calls. Source text has a character cap because a single minified line bypasses line-only limits.
Failure/resume tests verify completed calls survive and are not purchased again. Description content now invalidates
its BM25 cache, avoiding stale scores after more descriptions arrive. All changes are research-only; no product
retrieval behavior, dependency, schema, labels, or test split changed. Verification and final measured delta follow.


Finished the baseline correction pass (2026-11-26 19:09 EST). `experiments/2026-11-research/BASELINES.md` is generated from
full dev runs and includes evidence hashes plus a paired 45-question agent comparison. Keyword top-1/top-5 now
19.0%/42.5%; query-expanded keyword top-1/top-5 30.8%/63.8%.
The final-pick refresh exercised the real failure path: subscription limit until 9 PM Eastern, five failed calls,
216 queued calls cancelled, no stale result retained and no partial-denominator score published. Extracting the
CLI envelope's `result` now preserves the useful reset reason instead of logging its trailing metadata. Added a
regression; final keyless suite 84 passed / 1 existing opt-in skip, 11 focused regressions, Ruff clean and Graphify
updated. Frozen benchmark hash verified unchanged. Updated HANDOFF with exact resume/evaluation commands and the
only remaining worker (Granite PID 23477). No push, merge, product-default change, or new dependency.

## 2026-11-27 overnight (Claude Code): research milestone, test split scored

Overnight, autonomous, per the human's request. Branch `explore/accuracy-and-ab`, not pushed.

**PACE (free embers QOS only):**
- SweRank-Small and CodeRank embeddings: 2h23 on an L40S.
- ModernBERT reranker fine-tune: 24 min.

**Dev experiments:**
- One Haiku pick over the no-AI pool:
  - 50 × 20 lines: 52% / 73%.
  - 100 × 10: 54% / 79%.
  - Reasoning-first (`pick.py think=1`), 100 × 10: 57% / 81%.
- Negative results:
  - SweRank (gains only on SWE-bench).
  - CodeRank.
  - The trained ModernBERT reranker: 25% / 53% vs 28% / 52% with no reranking.

**Test split, scored once per frozen configuration** (agent and judge on 45 sampled questions):
- One call: 54% / 75%.
- Two calls: 59% / 81%, significantly better (p = 0.01).
- Agent: 89% / 96%.
- Judge-lenient top-1: agent 96%, pipelines 82–87%.
- Write-up: `experiments/2026-11-research/RESULTS.md`.

**Fixes:**
- *BM25 summation order was set-order dependent,* so rankings differed per process (PYTHONHASHSEED). It is now
  sorted. A regression test runs six hash seeds and fails without the fix. All pick caches were refreshed (1
  re-ask) and everything was rescored.
- *agent.py cached usage-limit errors as empty answers* (10 test rows, removed and rerun). It now raises on
  `is_error`; qx.py has the same guard.
- *judge.py* takes `split=`.

**Verification:** 13 research integrity tests pass. No product code, dependency, default or benchmark change. The
frozen benchmark hash is unchanged.
