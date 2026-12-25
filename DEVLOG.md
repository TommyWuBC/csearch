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


## 2026-11-27 — Codex — Independent assessment of the overnight search experiment

Read Claude's latest RESULTS/LOG/PLAN and the relevant retrieval, picker, agent, judge, and reranker implementation.
Recomputed the existing 481-question test caches without running any new configuration or model: headline numbers
and paired sign tests reproduce. The two-call picker misses first place on 144 questions whose gold function is
already in its 50-candidate pool; 92 first-place misses are in the correct file. Recommended a bounded pass on
measurement, inference overhead, richer excerpts, and inspecting finalists, followed by a new frozen holdout and
an end-to-end agent A/B. Full evidence, six proposed research tasks with difficulty/verification, and sources are
appended to experiments/2026-11-research/LOG.md; machine-computed checks are in its .work/review-20261127.json.

Flagged reporting/accounting limits without silently changing metrics or scores: overly narrow uncertainty,
strict versus lenient accuracy, unequal headline sample sizes, partial timing scope, retry cost/time discarded on
malformed model responses, and the undocumented training-cutoff assumption. Confirmed installed CLI supports a
custom system prompt; bare mode requires API/provider credentials, so it is not a subscription shortcut. No model
calls, training, product changes, new benchmark, push, or merge. Documentation-only pass; no test suite rerun.


## 2026-11-27 — Codex — Resume the frozen new-repository holdout study

Claude's day experiments had progressed beyond the stale HANDOFF: finalist reading improved dev accuracy and six
configurations were frozen for 303 new-repository questions. All embeddings/expansions were complete; quota stopped
the agent reference at 51/60 and the new pick runs had not started. Verified frozen hashes, repository separation,
and candidate readiness, preserved source snapshots, and completed the local baselines. Details and exact counts
are in the research LOG. No inference settings changed and no old test split was retuned.

Fixed partial-reference reporting and concurrent cache writing in agent.py, and silent question-set intersection
in compare.py. Added tests for safe interrupted resume and matching denominators. Added confirm_holdout.py with a
single-run lock, benchmark/source hashes, per-stage logs/status, stop-on-failure behavior, and a generated report
that refuses partial data and includes expansion/pick/finalist costs. Generator tests also verify finalist top-five
invariance and full-stage totals. Full keyless and garbage-key suites: 95 passed / 1 existing opt-in skip; Ruff,
diff check and Graphify update pass. Five new focused regressions; 22 research tests total.

Detached coordinator PID 48522 waits for 4:05 PM Eastern Nov 27, then resumes the exact frozen H0–H5 plan.
Authoritative state is experiments/2026-11-research/.work/hold-confirmation/state.json; complete output will be
experiments/2026-11-research/HOLDOUT.md. It stops on another quota/error; completed calls remain resumable. No paid
cluster jobs, product changes, default changes, commits, pushes, or merges. HANDOFF now points to the live state.


## 2026-11-27 — Codex — Frozen holdout completed and verified

Coordinator completed at 4:32 PM Eastern: all six stages, six complete 303-question configurations, and the full
60-question agent reference. It exited successfully; no jobs remain. Regenerated HOLDOUT.md byte-for-byte without
new model calls and verified all scheduled research source hashes. The primary frozen configuration comparison
cleared its observed +5-point goal (+9.2 points); stronger Sonnet finalist added 6.9 points. The report contains
same-question comparisons: accuracy gains hold, but recorded model latency does not beat the agent and full-task
cost savings are still unmeasured. This is not G1 or approval to ship an LLM query mode. Updated HANDOFF to DONE
and appended the generated tables and limitations to research LOG. No code changes or new tests in this status pass.


## 2026-11-27 — Claude Code — Codex's proposals tested; holdout confirmed; clean timing

The human asked to test Codex's review and push accuracy as far as possible. Dev-only work, then a new holdout.
- **Lean calls** (`lib.claude`): ~21.5k → ~1k fixed tokens per call; cost −13–35% per stage, time unchanged on
  real prompts, accuracy within noise. Also removes user plugins/hooks leaking into experiment calls.
- **Noise floor:** an identical Haiku pick rerun moved dev top-1 by 5 points (59 → 54); 25% of top answers
  change. Several earlier dev decisions were within this noise.
- **Finalist pass** (`finalists.py`): the model reads the full code of the top 5 and re-orders them. Dev +11 points on
  average; holdout +7.5 (Haiku) / +14.5 (Sonnet) over the same pick. Focused excerpts, voting and a 10-candidate
  Haiku finalist did not help. Hidden thinking cannot be turned off through the CLI.
- **Holdout** (303 questions, 8 new repos, predeclared; run to completion by Codex after my quota ran out, then
  re-verified): best pipeline 65.7% top-1, about 1/6 of the agent's model cost; agent leads on the same 60 questions
  (78% vs 62%). Clean timing: finalist pipelines take 14–16 s vs the agent's 12–13 s.
- Fixed retry cost accounting (all attempts count), made HyDE embedding append-only, added `compare.py`,
  `timing.py`, `clone_hold.sh`, the `hold` split, and tests (22 research tests; full suite 95 passed, 1 skipped).
  Split two lines in `confirm_holdout.py` for Ruff; its report regenerates byte-for-byte.
No product, default, schema or dependency change; nothing committed or pushed.


## 2026-11-28 — Claude Code — First-principles and literature review (no experiments)

The human asked to step back from trial and error and reason academically about code search. Wrote
`experiments/2026-11-theory/`:
- `REVIEW.md`: concept vs change localization; information and evidence sources; how each retrieval component works
  and its theoretical limit; our pipeline as a cascade; hardware physics for local speed and memory; whether the
  goals are achievable; a research agenda with stop rules.
- `SOURCES.md`: about 25 papers, each marked by verification level.
- `analysis.py`: reproduces our numbers from existing caches, with no model calls.

Web reading was done through fetch agents; two PDFs were extracted to text as data. No product, default,
dependency or benchmark change; nothing committed or pushed.


## 2026-11-28 — Codex — Independent feasibility and literature review

The human asked for a separate academic perspective alongside Claude, explicitly stepping back from method
sweeps. Read the existing experiment code/results and method/evaluation sections of 12 primary papers, including
CodeSearchNet, CoIR, SweRank, SweRank+, LocAgent, Agentless, HyDE, SPLADE v2, ColBERTv2, PLAID, Matryoshka, and
FrugalGPT. Saved `experiments/2026-11-theory-codex/REVIEW.md`; left Claude's theory files untouched and unopened.
The required shared handoff/devlog contained his short summary, disclosed in the review rather than claiming
full blinding.

Generated `EVIDENCE.md` from cached scored runs, with source hashes and assertions for question-set equality,
finalist membership, and pool-coverage invariance. The exact partition is 28 initial-pool misses, 58 shortlist
losses, 18 final ordering errors, and 199 successes. Perfect reordering of the same five cannot exceed 71.6%;
the fixed 100-pool reaches only 90.8%, requiring 99.3% conditional selection to achieve 90% top-1 on this sample.
These are finite-sample ceilings, not causal diagnoses or predictions of future accuracy.

The review corrects an overstrong interpretation of earlier optimism: unexhausted architectural options do not
prove the joint accuracy/latency/cost/memory target is attainable. It separates navigation from intervention
localization, formalizes evidence loss and the value of another observation, and accounts for cold-start memory,
index amortization, serial inference, conditional routing, and whole-task savings. Literature checks matter:
SweRank's 12.5-second result uses a 7B reranker on an 80 GB A100; PLAID's reported search latency excludes query
encoding. Neither establishes the desired laptop operating point. Existing shortlist losses also do not prove
that longer snippets alone fix them.

Recommendation: define the workload and resource contract, identify the evidence needed for unresolved choices,
then select one falsifiable mechanism. No new experiments, training, inference, code changes, defaults, schemas,
dependencies, or label changes. No pytest or Graphify update needed for documentation-only work; cached arithmetic,
local links, and diff formatting checked. HANDOFF updated for later synthesis; nothing committed or pushed.

## 2026-11-28 — Claude Code — Peer review of Codex's theory review
Owner asked for a peer review of Codex's independent review and a combined direction. Wrote
`experiments/2026-11-theory/PEER_REVIEW.md`. Codex's partition (28/58/18/199), matched-60 counts, arithmetic and
spot-checked citations replicate. Accepted Codex's critique that Claude's "selection is limited by evidence" was
confounded (list length 100 vs 5, thinking, prompt; dev excerpt tweaks were within noise) and corrected `REVIEW.md`
summary point 5 and section 4. Adopted: task contract, the no-LLM-in-query-path conflict, SPLADE-doc. Objections:
Codex omits the names-target split and agent cross-table, sets history aside unmeasured, and sizes vector payloads
rather than reranker reading cost. Proposed: owner sets a task contract → one no-model diagnostic pass (hidden
evidence, reachability, history AUC, unanswerable share) on dev + spent holdout → one mechanism → training only if
misses are decisions over visible code. Documentation only; no model calls, code, or commits.

## 2026-11-29 — Claude Code — Diagnostic pass, focused excerpts confirmed on a second holdout
Owner said to continue overnight on the peer review's recommended direction. No-model diagnostics
(`experiments/2026-11-theory/diagnose.py`, `dose.py`, hand labels in `LABELS.md`) showed the Haiku pick drops answers
whose request-matching text sits below its 10-line excerpt (a dose-response that the full-code finalist does not
share), file-level git history adds nothing over text, and pool misses are mostly unanswerable. Predicted and tested
one fix, focused excerpts (`pick.py focus=1`; idf made snapshot-only per Codex's note, with a test): on the spent
holdout, pick top-5 71.6 → 76.9% as predicted. Built `hold2` (8 unused repos, 300 questions, predeclared in LOG.md):
pick top-5 76.0 → 82.3% (p<0.001), top-1 51 → 64%; with the Sonnet finalist 70.7 → 74.0% (p=0.10). Write-ups:
`experiments/2026-11-theory/DIAGNOSIS.md`, RESULTS.md "Latest result". Tests 96 passed / 1 skipped; Ruff clean.
About $26 of model calls (API-price estimates). Nothing committed or pushed.

## 2026-11-29 day → 2026-11-30 (Claude Code): cheap agent beside the pipeline, confirmed on hold3

Owner: "keep pushing… see how far we can realistically push it". Branch `explore/accuracy-and-ab`, uncommitted.
- Free diagnostics (`experiments/2026-11-theory/remaining.py`, `pool.py`): the Sonnet agent's lead is answers
  outside the 100-candidate pool; a deeper pool adds 1–5 points (`run.py depth=` option; the earlier "no gain past
  100" was an RRF-top-100 artifact).
- Haiku as a Claude Code agent: ~$0.008/search, ties the focused two-call pipeline (hold 63.0 vs 60.1, hold2 64.0
  vs 64.0, hold3 57.5 vs 59.4).
- Seeded agents (pipeline five in the prompt) failed: Haiku 37/60 vs pipeline 42; Sonnet 48 vs 47 at the same cost.
- Union finalist (pick five + Haiku agent citations, Sonnet chooses): dev 69.3 → 75.9 / 74.0 → 78.3; **hold3
  (new 320-question split, predeclared) 71.2 → 74.7%, p = 0.043**; Sonnet agent's 60: 45 vs 45 at a third of the
  cost. Haiku finalist variant dropped (64.4%).
- Fixed after scoring: focused excerpts depended on PYTHONHASHSEED (test added). Code: `agent.py seed=/locate`,
  `finalists.py union=/reuse=`, `run.apply_pick(rows)`, hold3 support in build/lib/index/embed.
- Spend ≈ $52 API-price estimates; one usage limit and one network outage, resumed from cache.

## 2026-11-30 (Claude Code): running research record
Owner asked for the process to be written up as we go. Created `experiments/RESEARCH_RECORD.md`: methods, timeline,
per-phase details (11-25 product checks → hold3), integrity log, negative results, cost–accuracy frontier, threats to
validity, pending decisions, artifact index, and a running log to append to. HANDOFF now tells every agent to update it.
Also explained the "AI in search" decision (v1 rule: no generative LLM in the query path) to the owner.

## 2026-11-30 evening (Claude Code): routed-design feasibility, multi-agent readiness
- **Owner's ambition:** offline when confident with at least 90% right first, an agent otherwise also at least 90%,
  and about 20 s max.
- **Free analysis** (`experiments/2026-11-theory/route.py`, deadline simulation):
  - no offline confidence rule reaches 90% (best 53–82% on 3–9% of requests);
  - strict 90% on hard requests is unsupported (all methods ~75–78%);
  - a 16 s agent deadline keeps U within 1–2 points at a ~18 s median.
- **Readiness for Codex:** AGENTS.md points to `experiments/RESEARCH_RECORD.md`; HANDOFF Live is in the relay
  format; chain scripts moved into the repo; a note that experiment model calls use the owner's Claude login (shared
  limit).


## 2026-12-04 — Codex — Integrity audit and lookup continuation started
Owner requested an audit for possible sabotage, repair of verified issues, and continuation of Claude's work.
Read current handoff/log and primary research on sabotage evaluations; neither the news nor a code defect alone
establishes malicious intent. Baseline keyless tests: 98 passed, 1 skipped. Lookup O1 finished on Dec 1; Live was
stale. Reviewing Qwen reranker truncation and unnecessary all-position logits before accepting its negative result.
Input/label hashes saved under `.work/audit-2026-12-04/before.json`. No fresh-test scoring or label changes.


## 2026-12-04 — Codex — Verified defects repaired; corrected dev experiment running
Reranker now reserves its answer suffix, computes last-position logits only, disables unused KV cache, holds one
repo index at a time, and checkpoints fingerprinted scores. Tests prove suffix survival, small real-Qwen equivalence,
resume after interruption, and invalidation on changed inputs. Token inspection finds 0/4,400 dev pairs exceeded
1,536 tokens; truncation did not explain old accuracy. New output is version=2, with original O1 preserved.
A second verified defect: agent.locate selected short class fragments over their methods, unlike lookup's gold
resolver. Eight citations across six dev questions affected. Matched cached scoring: A3 strict 51.1% -> 54.5%,
pooled 76.1% unchanged; no new model calls or label edits. Old union-finalist results used the old mapping and
must not be relabeled as corrected without refreshing their prompts. Added a regression test.
Fixed local hook commands pointing at a nonexistent Linux Graphify path. Verified commands with an empty event.
Repository split audit: 177 questions, 88 dev / 89 test, zero repo overlap, no ltest runs or answer-cache entries.
Pooled labels require independent review (one sampled accepted wrapper contradicts the written rule); labels frozen.


## 2026-12-05 — Codex — Corrected O1 complete; integrity audit checkpoint
All 88 dev queries completed offline. Generated `audit-2026-12-04/comparison.{json,md}`: corrected O1 strict
21/88 top-1 (23.9%), 45/88 top-5 (51.1%), exactly the same top-1 and ordered top-5 as original O1. L3 remains
23/88 top-1 (26.1%). Corrected rerank-only median 9.5 s, p90 12.0 s; old LOG reports 48 s / 209 s, but this is a
historical comparison, not a controlled timing experiment. No accuracy gain; do not promote this reranker or infer
that every small model must fail. Audit and repairs in `experiments/2026-12-lookup/AUDIT.md`.
Validation: 102 passed / 1 explicit real-model skip, with keys unset and garbage keys; Ruff and diff check pass.
Frozen labels/benchmark unchanged; test split unused; Graphify AST update done. No jobs or relay remain running.
Owner renewed independent work on Dec 5. Next bounded step: independently inspect pooled judgments using full
source evidence before trusting the claimed ~85% acceptable-answer rate; preserve original labels and all results.


## 2026-12-05 — Codex — Predeclared independent pooled-label audit
Question: are the current pooled judgments reliable enough to support the claimed lookup accuracy? Sample the
24 smallest SHA-256 hashes of `2026-12-05|id|unit` from all 171 unique development judgments, without filtering by
old decision or configuration. Freeze the sample before reading candidate source. Review cards hide the old `ok`
value and system identity; use query, full maintainer answers, and snapshot source. Apply the existing LOG rule,
including its explicit class/method exception. Record accept / reject / uncertain with source-based reasons,
then reveal old decisions and count agreement. Earlier six inspected positive examples are a known blinding
limitation if sampled. This is a disagreement audit, not authoritative replacement labels or a new test-set score.
Prediction: broad agreement, with disputes around class-level answers, wrappers, and insufficient query context.
No new model configuration, provider calls, benchmark edits or `ltest` inspection. Preserve hashes and sample.


## 2026-12-05 — Codex — Independent labels reviewed; source inspection repaired
Frozen 24-case review: 19 agreements, 3 disagreements (2 previously rejected / 1 previously accepted), 2 uncertain.
`LABEL_AUDIT.md` records protocol, source citations and partial-blinding limits; `pooled_audit_2026-12-05.jsonl`
is independent audit evidence, not replacement benchmark labels. One rejected MLA class explains the cache at
line 423, over 100 lines below its start; the old 12-line preview omitted that evidence. Added read-only
`pool.py inspect` for complete snapshot source/all class fragments and full maintainer context; cards link to it.
103 tests pass, 1 explicit skip, with absent and garbage keys; live inspection shows the previously omitted line.
Next free diagnostic, before any new model configuration: count whether L3's top 50 contain strict gold, and how
much of those gold candidates survives O1's first-60-lines/3,000-character rendering. Prediction: clipping affects
some gold candidates; this can identify a mechanism to test, not establish that clipping causes accuracy errors.


## 2026-12-05 — Codex — O2 predeclaration: query-focused evidence, same local reranker
Free diagnostic (`audit-2026-12-05/evidence_coverage.json`): L3 top 50 has strict gold for 67/88 questions.
31 questions have only clipped gold candidates (6 top-1 successes); 36 have a full gold candidate (15 successes).
34/74 reachable gold candidates are clipped; 32 exceed 60 lines, 2 are character-only clipping. These groups differ
in difficulty: the association is not causal evidence. L3 recall at depth 5/10/20/50/100 is 42/54/62/67/72 of 88.

O2 changes only evidence rendering: reuse the existing deterministic query-IDF focused excerpt selector, retaining
path/signature, matching lines and neighbors in source order. Keep the 60 selected-line / 3,000-character caps,
Qwen3-Reranker-0.6B, instruction, L3 top 50, fp16 batch 8, and 1,536-token cap. Compute IDF from the query snapshot,
never gold labels. Separate `render=focus` artifact and checkpoint; preserve O1 version=2. `ldev` only, offline.
Prediction: >=3 additional top-1 successes over O1 (21/88), without >20% median rerank latency increase (9.5 s).
Report wins/losses and movement in the pre-existing clipping groups. If accuracy does not improve, stop this
rendering variant; do not tune its thresholds or spend ltest. No claim that success solves the 21 pool misses.


## 2026-12-05 — Codex — O2 complete; checkpoint for the next independent pass
Generated comparison: O1 strict 21/88 top-1, 45/88 top-5 -> focused O2 25/88,
48/88; paired +4/-0. Rerank-only median/p90 9.5/12.0 s -> 9.6/12.2 s.
Predeclared prediction met. All model/query/candidate identities match. Three gains are from previously clipped
gold groups; three are in TRL and one in Zustand. Two old answers were already pooled-acceptable; two unjudged.
Therefore this is four more exact-function hits, not proven four more useful answers. One trace exposes the actual
KL-estimator formula omitted before. Keep the option for reproduction, not product promotion (still ~10 s).
`EXCERPT_STUDY.md` has generated tables, win-by-win evidence and limitations. L3 is 23/88 top-1 without reranking.
Final checks: 104 passed / 1 explicit model-download skip, keys unset and garbage keys; Ruff/diff checks pass;
Graphify AST refreshed. Labels and lookup benchmark unchanged; ltest remains unused. No provider calls, downloads,
product/default/dependency changes, commits or publishing. All experiment jobs finished, relay idle.
Next: source-based autopsy of the 14 dev queries lacking a known acceptable L3 top-50 candidate; do not infer that
all are true pool misses. Adjudicate policy disagreements before changing labels or claiming held-out usefulness.


### 2026-12-05 — Codex — Post-review qualification: one disagreement is an identity ambiguity
Verified HTTPX BaseClient.base_url is two indexed methods (getter 267–272, setter 274–276) under the same
`file:symbol` result/judgment key. Old pool preview shows only the getter; my full-source audit saw the setter too.
Thus case 3's frozen accept vote versus old reject is not a proven bad label. Kept the frozen decision file and
qualified the report explicitly. The inspector now lists all indexed spans and warns about same-name definitions.
Filed a separate versioned-identity/annotation follow-up; no frozen labels or result metrics changed. This also
limits exact-location claims made from symbol-only research scoring. Final suite/lint rechecked after the change.


## 2026-12-05 — Claude — held-out lookup confirmation (`ltest`, predeclared, scored once)
Read Codex's audit (AUDIT/LABEL_AUDIT/EXCERPT_STUDY) first and folded it in: tightened pooled-judging procedure
before any ltest card (30-line previews, full source before rejecting a truncated unit, "uncertain" kept separate).
`pool.py`: ltest preview size, `judge <ok> <uncertain>`, counts + Wilson intervals in `score`, `paired` sign test.
New `chains/ltest_chain.sh`. Results (acc@1 strict / acceptable / upper): offline 17/22/29, cheap AI 42/61/78, Haiku
agent 39/62/79, best AI U 49/74/90; U vs cheap AI +15/−3. $3.70. Details: LOG.md, RESEARCH_RECORD. ltest is spent.
Tests: tests/test_research_integrity.py 31 passed; ruff clean. No product/default/schema/dependency changes.

## 2026-12-06/07 — Claude — fresh lookup set, context variant, offline local model
Fresh held-out set built with v1 rules on 150 new repos: 86 questions / 41 repos (`lfresh`) plus the full-question
variant (`lfreshc`). C1 on dev: title + question body as the query keeps the exact-function rate (58 vs 59%) but
raises acceptable first answers for the best AI to 93% (vs 87.5%, n.s.). Offline push with a local 9B model (MLX,
throwaway env, no product dependency): expansion alone hurts top 1; local pick 52% acceptable vs 47% plain offline
(n.s.), ~24 s per search. New: `fresh_review.py`, `context.py`, `lib.local_llm`, `qx.parse_expansion`,
`pool.py cards A+B`, `chains/fresh_chain.sh`. Final fresh-set predeclaration written (LOG 2026-12-07) before any
fresh run. No product/default/schema/dependency changes.

## 2026-12-07 — Claude — fresh-set confirmation scored
Ran the predeclared chain on `lfresh`/`lfreshc` (22 min, no failures, $7.44), one blind judging pass (295
candidates: 60 ok / 67 uncertain / 168 not), scored once. Best AI with the asker's full message: 83% acceptable
first answers (73–89), 62% exact; title-only 65%. Full message vs title +17/−2 (p = 0.0007). Details LOG/RESEARCH_RECORD.
Tests: research integrity 31 passed earlier today; no code changes since besides `pool.py cards A+B`.

## 2026-12-08 — Claude — full-message query written into the plan; D1 started
Owner gave sign-off ("I trust your judgement, go ahead"). AGENTS.md T17: the skill passes the user's whole request
(question + pasted errors/code, links removed, ~1,200 chars) to `csearch query`. Verified the shipped CLI on a
608-character pasted message (3 s, valid JSON, FTS5 syntax characters harmless) and added
`test_pasted_full_message_is_a_valid_query`. Started D1 (dev): offline first stage + Haiku pick / Sonnet finalist,
to see how much of the AI gain survives under rule I2. Full suite: 105 passed, 1 skipped, keys unset.
D1 done (dev): offline first stage + AI pick ties the best pipeline (92% vs 93% with the full question). Fixed a
`pool.cards` bug from yesterday's combined-pass change (single `~c` split listed nothing; fresh scoring unaffected).
D2 (dev, 69 questions): shipped jina model vs research granite-small + prior. Top-100 coverage close (88 vs 93%
with the full question); offline top-1 weaker (19 vs 29–30%). First embedding attempt overloaded the laptop;
`embed.py jina-code` now fp16, 2,048-token cap, small slices; `chains/d2_embed.sh` runs one repo per process.

## 2026-12-09 — Claude — D3: proposed default search setup (uncommitted, needs owner's yes)
Product working tree: default model granite-small-r2 (pinned, no remote code); research path prior on the fused
score; research keyword index (`lexical.words`, schema v3 single-column FTS rebuilt in place); `index --force`
deletes and rebuilds. `evals/run_eval.py` gained `--embedder jina` / `--no-prior`; `evals/REPORT_G1.md`
regenerated (hybrid r@5 0.481 → 0.635; G1 still FAIL on vocab_gap). Product-path eval of 44 dev questions
(`experiments/2026-12-lookup/product_eval.py`): acc@1 9 → 30% (title), 18 → 39% (full question). The gain is the
keyword index + prior; the model is accuracy-neutral, but faster and smaller. Full suite 109 passed, 1 skipped.
D2 finished on all 88 (vllm, airflow, sympy embedded throttled, free memory >= 67%): full-question cov@100 84 vs
89%, acc@1 20 vs 28% (n.s.); D2 rule unchanged. Scratch worktree of HEAD removed.

## 2026-12-21/23 — Claude — R90 accuracy/speed/cost program, held-out set 3
Experiments only, no product code changed. `finalists.py` gained `prompt=2` (H1) and `extra='<spec>:<n>'` (F3);
`lib.claude` takes `model@effort`; `mine.py --set=held`, `resolve.py bench held`, `context.py held`,
`fresh_review.py --set=held` build held-out set 3 (`lheld`/`lheldc`, 62 questions, 32 new repos). Confirmation
chain: `experiments/2026-11-research/chains/r90_held_chain.sh`. Results in LOG.md and RESEARCH_RECORD.md.

## 2026-12-24 — Codex independent product and experiment review

Reviewed the December commits and uncommitted work. No evidence of deliberate interference in the reviewed
changes. Both full offline runs passed 110 tests, and smoke and real reports reproduced byte for byte.
The gate still fails on vocabulary gaps. No product code, metrics, labels, predictions or reports changed.

- The handoff lacked a standalone Live status. The relay returned a historical DONE even while a separate
  confirmation job was running. Added the current IN_PROGRESS status and verified it through
  `python3 scripts/relay.py status`. The parser still scans history. Tests and code fix queued.
- A failed forced rebuild left zero chunks under a new model identity in a disposable repository. The old
  index is unlinked before embedding. Filed a replacement strategy that keeps the last working database.
- Recomputed completed development and fresh lookup results. Reproduced promotion of later citations, silent
  handling of missing predictions, zero lexical matches contributing ranks, and a broken historical keyword
  replay. Documented the effects, tests and fixes in TICKETS and the
  [peer review](experiments/2026-12-lookup/PEER_REVIEW_2026-12-24.md).
- The held-out run continued independently. Checked only its metadata, counts and existing aggregate logs.
  The read-only coverage check in the review correctly flagged incomplete Sonnet output before judging.
  No paid calls initiated by Codex. Isolated outputs in `experiments/2026-11-research/.work/review-2026-12-24/`.
- Additional real CLI check on an isolated fixture copy found an AGENTS §14 step 3 failure. Initial indexing
  embedded 13 chunks. The next run embedded zero. Three JSON queries all ranked the module at lines 1–5
  above the required function at lines 17–20. Each scored 1/61 + 1/62, with the earlier chunk ID winning.
  Both the tie rule and the deterministic test embedder predate this change. The slow test loads Granite
  without testing its ranking. Queued a real integration test and a general tie-rule evaluation. Raw timings
  are in `cli.json` and `engine.json` beside the verification logs.
- At 01:07 EET Claude's confirmation chain completed. The same read-only coverage check passed for all
  five outputs and all 62 frozen IDs. Benchmark and label hashes were unchanged. Blind judgment pending.
2026-12-24: confirmation scored on held-out set 3 (F2 77.4% / 8.6 s / $0.030 vs Sonnet grep 69.4% / 12 s / $0.061;
speed and cost met, accuracy not). Probes P1 and G3 on spent sets: no gain. `finalists.py` gained `graph=`.
2026-12-24: Opus finalist probe (O1) done on dev/fresh/held: no meaningful gain. R90 waits for the owner's call.
2026-12-24 (later): owner hands over the target ("adjust the goals ... autopilot"). R90b: accuracy = strict
success@5 (F2 90.5% on 148 unseen). Product: cached models load offline (cold query 2.6 s); deep `query` limits
search each leg as deep; new opt-in `csearch ask` (src/csearch/ask.py, tests/test_ask.py; AGENTS.md amended).
Research: F4 and F5 dropped (no success@5 gain worth the cost/latency); `qx.py mode=short`; pool.py ranks 2–5
(`topk`, `cards <split> N <config>`); set-4 mining (both windows) running. Product-path eval (`ask_eval.py`) running.
2026-12-24 (evening): K1 (`csearch ask` on 148 unseen questions) scored: success@5 84.5% vs F2 90.5%, 7.6 s median.
Cause: product vectors embedded bare code; research embeds `path :: name` + code. Product: `engine.embedding_text`
(+ meta `embedding_text`, old indexes rebuilt once, query warns), `IndexStore.document_frequencies`, `ask` keeps 100
distinct candidates from a 150-deep search and uses repo-wide idf; tests 116 green. Research: `ask_eval.py` RUN=k2
(+ stored candidate pools, `cov`), pool.py K2; set-4 pass q done (202 kept / 498); resolver running. K2 running.

## 2026-12-24 (night) — Claude
- F6 (pick over the top 200) judged: 136/148 success@5, acc@1 109; bar (138, 112) failed, not adopted. `run.py`
  checks deeper picks against `max(100, n)` candidates.
- Held-out set 4 built and frozen: 131 questions from 46 new repos (pass a 231 threads reviewed). `resolve.py
  --set4` restricts resolving to set-4 repos (old leftover threads were cloning PostHog for 30 min).
- Set-4 confirmation predeclared in LOG before any run; Claude-grep references (Sonnet, Haiku) started on it.
- K2 (product with header embeddings, 100 distinct candidates, repo-wide idf) still running on the spent sets.

## 2026-12-25 — Claude
- Set 4 judged blind and scored (LOG): `csearch ask` success@5 84.0% (Sonnet grep 84.7%, research F2 83.2%, Haiku
  grep 79.4%), median 7.8 s, ~$0.026 vs $0.119. 90% missed, not shown impossible (label share 3%).
- `pool.py`: agent configs (E1/E1h/A3) now expose their 2nd–5th cited units as `name#k`.
- `pick.py k=`: pick more than 5 (default prompt unchanged). P10 running on the spent sets.
- `mine.py --set=set5`: set-5 repo sample (500, seed 20261225, `set5_repos.txt`); mining running.

## 2026-12-25 (evening) — Claude
- `csearch ask` gained the lean search agent and vote (src/csearch/ask.py; tests 118 green); T279 passed on spent sets.
- Set 5 built (73 questions / 36 repos), K3 product run (cold processes, full snapshots) and E1 run, judged blind.
  K3 86.3% success@5 (E1 83.6%), 8.98 s median, $0.048 (E1 $0.109). Accuracy target missed; speed and cost met.
- `pool.py` CONFIGS: T, K3. `ask_eval.py` RUN=k3 (full snapshots, cost/timeout logging). `resolve.py`/`fresh_review.py`
  /`context.py`: set-5 flags.

## 2026-12-25 — Codex · independent cold CLI search

Forked `codex/instant-lookup` from da3c894 in a sibling worktree with its own uv environment.
The original checkout and Claude's running confirmation are separate. Enabled an hourly local check
for continuation after interruptions. It depends on computer availability and usage limits. The original
relay's recent log reported conflicting command options. I did not change Claude's relay.

The CLI repeatedly paid for loading Torch even when encoding one sentence. The fast path in embedder.py
verifies two pinned files, memory maps the weights, expands just the needed bfloat16 rows and matrices
and computes a single unpadded forward pass. The loaded reference still handles indexing, long questions,
unrecognized artifacts and unsupported environments. No CLI, schema, index, dependency or model changes.
A test covers the transition from 512 tokens to the standard path. New script
`experiments/2026-12-lookup/cold_query.py` compares entire fresh CLI responses to the loaded reference.
A separate generated baseline commit b09f1f1 records the accuracy of da3c894 before the speed work.

Verified 52/52 identical JSON responses. Fresh median 2.801 → 0.306 s, median peak RSS 748 → 221 MiB.
Both offline runs passed 122 tests with Granite. Ruff clean, graph refreshed, smoke and real reports
byte-identical pre/post. The existing module/function tie remains next. See experiments/RESEARCH_RECORD.md.

## 2026-12-25 — Codex · resolve a tied first jump

The pinned model and keyword search ranked two chunks (1, 2) and (2, 1). Their reciprocal-rank sums
were identical, so the older database row won. The fixture opened a module header instead of the
function. The new secondary key favors the stronger keyword rank for shared hits only. Scores and
single-leg tie order are unchanged. Reproduced the bug with reversed IDs and the real CLI before the
fix. The new first location is config.py:17–20. The other first-result tests still use the deterministic
embedder. See experiments/RESEARCH_RECORD.md for the candidate-level review.
Both official reports reproduced byte for byte. 127 tests passed with keys absent and again with dummy keys. Ruff and Graphify update succeeded.

## 2026-12-25 — Codex · auditing semantic matches in offline fusion

Two weak matches beat one excellent match with the current reciprocal-rank smoothing. A cap on the
keyword disadvantage improved the two labeled repos, but lost a historical full-message answer. Kept
the product unchanged. The new paired audit uses native retrieval depths, scores the same candidates
with three policies and restores older commits in disposable copies. It never calls Claude. Both
offline suites passed 130 tests each, including three new audit tests. Both harness outputs matched
the committed reports byte for byte. Ruff and Graphify update succeeded. The snapshot rebuild also
exposed repeated JavaScript text. See TICKETS.md for the reproducer and follow-up.

The extended run finished on 148 messages. Top-five counts were 77 shipped, 78 bounded, 75 balanced,
with 42 first hits each. No ranking switch. Verification and pool analysis in experiments/RESEARCH_RECORD.md.

## 2026-12-25 — Codex · keep adjacent JS and TS definitions separate

Line-based extraction made each definition contain its neighbors. All 36 functions on a probe line
matched a keyword present in only one, and even the top five missed the intended function. The chunker
now uses UTF-8 byte boundaries, retains indentation and trailing line comments, separates variables
sharing a declaration and indexes import statements without intervening code. Long lines split into
overlapping token windows with the original line numbers. Overlap now leaves space for new content.
A file hash revision invalidates JS, JSX, TS and TSX once, keeping unchanged Python files cached.
Regular reindexing reuses database pages. A forced rebuild compacts the file at full reindex cost.

The target now ranks first. The controlled bundle database fell from 241 MB to 4.1 MB with deterministic
vectors. Twelve historical JS/TS pairs kept their first relevant ranks within five. See the dated
research record for timing, controls and limitations. Seven new regression tests, 137 passed twice,
Ruff clean, Graphify refreshed, both official reports identical. An additional randomized local probe
passed 500 mixed Unicode/shared-line cases and 500 token-limit and line-coverage cases.

## 2026-12-25 — Codex · where retrieved answers lose rank

Replayed 148 frozen full-message and title pairs. The new evidence command checks pair identity,
rank continuity and agreement of the deep and shallow candidates before scoring. It distinguishes
different acceptable spans from agreement on the same chunk. Of 47 reachable top-five misses,
41 had syntax clues. The most actionable example was Whisper's load_model. Both methods ranked it
first. A filename penalty for __init__.py put it ninth. A diagnostic lifting that penalty on
non-module chunks gained four full-message hits across four repos but cost one first position.
No search change. See experiments/2026-12-lookup/FUSION_EVIDENCE.md and the research record.
Both offline suites passed 143 tests, including six new cases. Ruff and Graphify update passed.

## 2026-12-25 — Codex · independent check of entry-file ranking

The rule lifted Socket.IO's partial class from 18th to fifth and Kedro's enclosing class from
second to first. Next.js already had a class first, masking a method moving from 36th to fourth.
Keep existing ranking. See experiments/2026-12-lookup/ENTRY_CHECK.md for scope and paired results.

The initial Next.js run reached a 33.1G footprint on a 24 GiB Mac. Stopped it before scoring.
An allocator cap alone failed on a 1.06 GiB attention mask. A short Unicode input became 4,222
tokens and forced padding across 16 inputs. Width four with allocation limits finished the two
large snapshots. This workaround is confined to research. The product still needs a batching fix.
Both keyless and dummy-key suites passed 146 tests. Ruff, Graphify and report replay checks passed.

## 2026-12-25 — Codex · prevent oversized Granite attention masks

A short Next.js chunk of compiled JavaScript expanded from 1,575 characters to 4,222 tokens.
The old character thresholds grouped it with 15 other chunks. Padding one float mask took
1.06 GiB. The first full run peaked at 33.1G and was interrupted. An allocator cap alone
then failed in mask creation. The issue was reproducible without the repository using a
string of Unicode private-use characters.

The indexer now checks the model's actual token length when ASCII length plus two special
tokens cannot establish that the batch fits. Reducing the width by factors of four maintains
the usual buckets and limits multi-row masks to 64 MiB each. Long singletons retain the
model's existing truncation policy. Warm single queries bypass the preflight. A regression
caught that redundant call during review. No new dependencies, index migration or ranking change.

The controlled 96-input probe cut peak memory from 2,741 to 1,715 MiB with one dense string.
All paired vectors matched. Under identical subprocess GPU limits for the two new large runs,
Next.js finished in 19m42s, Vite in 37s. Each reproduced the prior width-four reference's
candidate ranks, and repeat indexing embedded nothing. See experiments/RESEARCH_RECORD.md
for settings, transfer limits and full measurements. Next.js still used 11.5 GiB peak.
Both offline suites passed 153 tests, including seven new cases. Ruff and Graphify passed.
The 12-query starter and 52-query Granite reports were identical before and after. G1 still fails.

## 2026-12-25 (night) — Claude
- Pushed K3 `csearch ask` to main (15407e5), merged Codex's `codex/instant-lookup` (a15a0e1; logs kept from both
  sides; 151 passed, 4 skipped), rewrote README.md around `query` and `ask` with the held-out results, and updated
  the GitHub description and topics.
- GitHub page redesign (51e55e2, pushed to main): new light/dark banner built from the real fixture answer
  (checkout.py:6-15), `.github/assets/social-preview.png` (1280x640, must be uploaded by hand in repo Settings),
  README tech-stack table and CI badge, WIKI status note. No LICENSE yet (owner's call).
