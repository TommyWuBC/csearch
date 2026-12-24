# AGENTS.md — csearch: operational source of truth for coding-agent sessions

This file governs every Claude Code / Codex session on this repo. `CLAUDE.md` is the accepted
architecture baseline and stays authoritative for *why*; this file is authoritative for *what
and how*. Where they conflict, AGENTS.md wins. Two amendments to CLAUDE.md are in force:

- **A1 (keys):** "zero API key" is amended to **zero-key baseline, optional quality ceiling**.
  Core search must always work with no API keys. API embedders and index-time LLM summaries
  are supported opt-ins, kept alive so the eval harness can promote them if local embeddings
  measure short.
- **A2 (Graphify gate):** Two separate things share the name "Graphify" in this repo —
keep them apart.

- **Graphify the coding assistant** (`.claude/skills/graphify`, `.codex/skills/graphify`,
  `.cursor/rules/graphify.mdc`) is a dev-tool that helps agents navigate this
  repo while building it. Using it is always fine, unrelated to any gate, and not
  what this rule restricts.
- **The product's Graphify adapter** (§3.3–§3.4 of CLAUDE.md: consuming Graphify's
  edges/confidence tags/communities as part of csearch's own search pipeline) is
  what's gated. **No work on that adapter until Gate G1 passes** (hybrid beats
  ripgrep on the labeled eval set — exact criteria in §10).

The coding-assistant skill will create `graphify-out/graph.json` in this repo as a
normal side effect of agents using it to navigate the codebase — that file existing
is not authorization to start the adapter. The engine must be fully functional
with no product-facing dependency on that file, forever, regardless of whether it
happens to be sitting in the repo for dev-tool reasons.

## Relay protocol (Claude Code ⇄ Codex) — applies to every session

Claude Code and Codex take turns on this repo: when one hits its usage limit the other continues,
sometimes headless with nobody watching (`scripts/relay.py`). On this machine Claude Code's status line
watches the 5-hour usage: at 95% Claude is told to checkpoint and wrap up, at 99% the relay starts Codex after a
2-minute grace period, and a StopFailure hook covers an actual limit hit. Any session can be cut off at any
moment, so the work must always be resumable from files.

1. **Start:** read `HANDOFF.md` first; its **Live** section is the baton. Run
   `python3 scripts/relay.py status`. If a relay run is active and you are an interactive session,
   tell the human and run `python3 scripts/relay.py stop` before editing anything.
2. **Checkpoint continuously:** after every meaningful step (a result, a decision, a file changed,
   a job started or finished), update Live: Goal, `Status:` (`IN_PROGRESS` / `WAITING_FOR_USER` /
   `DONE`), Done so far, Next step (exact commands), Running jobs (command, PID, output path, how to
   check), Waiting on user. Overwrite Live; history goes to `DEVLOG.md`. For research work, also append a
   dated entry to `experiments/RESEARCH_RECORD.md` (the process record the final write-up is rebuilt from).
3. **No state only in your head:** long jobs write their outputs under the repo (gitignored
   `.work/` folders), never in a session-private temp dir. A delegated sub-task gets its brief saved
   to a file and checkpoints its progress to a file, so the other agent can finish it.
4. **Headless takeover:** don't wait for the human. Decisions only the human can make go under
   "Waiting on user" with `Status: WAITING_FOR_USER`, then stop. Never push or merge.
5. **The human is a PM, not a coder:** explain results in plain language, no ticket numbers.

---

## 1. Mission (context for every session)

csearch is natural-language Ctrl+F for your own codebase: `csearch query "where do we
validate the checkout form"` returns ranked `file:line` spans with a one-line reason per
match and related locations — even when the query's words never appear in the code. Local-
first hybrid retrieval (FTS5 BM25 + code embeddings, RRF-fused), optionally enhanced by a
Graphify-derived structural graph. Solo student project, 12 weeks, agents write the code,
evals decide the arguments. Ships as a PyPI CLI wrapped by an agent skill; a VS Code
extension consumes the same JSON later.

## 2. Non-negotiable engineering invariants

- **I1 — Zero-key baseline.** Every command must succeed in an environment with all API env
  vars unset. CI runs the test suite with `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`,
  `VOYAGE_API_KEY` explicitly unset. Opt-in quality ceiling (A1): `--embedder api:<name>` and
  `csearch enrich` may require keys, must fail with a clear message when absent, and must
  never become defaults without an eval report showing the local default losing, plus human
  sign-off.
- **I2 — No generative LLM in the query path (v1).** Query-time embedding uses whatever
  embedder built the index — local by default; an API embedder only if the index was built
  with one (explicit opt-in, surfaced by `status`/`doctor`). Generative rerank/synthesis is
  post-v1 and flag-gated. **Amendment (owner grant, 2026-12-24, LOG "R90b"):** the opt-in
  `csearch ask` command (`src/csearch/ask.py`, outside `core/`) may call Claude through the
  user's `claude` CLI to pick and order `query`'s candidates, and must fall back to plain results
  when Claude is unavailable. `index` and `query` stay free of generative calls.
- **I3 — Gate G1 before any graph work (A2).** No code, imports, or tickets touching
  `core/graph/` until `evals/REPORT.md` shows G1 passed (§10). Everything graph-dependent
  (`related` via edges, graph boost) degrades to a no-op when absent.
- **I4 — `core/` is headless.** `src/csearch/core/` never imports `cli/` or `skill/`, never
  prints, never reads env for behavior (config is passed in), never assumes cwd. Reject any
  diff that violates this.
- **I5 — stdout is data.** JSON or pretty results only. All logs, warnings, progress →
  stderr. `csearch query ... --json 2>/dev/null | python -m json.tool` must always parse.
- **I6 — Schema is versioned and frozen per version.** Output types live only in
  `core/schema.py`, mirrored by golden fixture `tests/fixtures/result_v1.json`. Additive
  change = new optional field + fixture update. Breaking change = `schema_version` bump +
  fixture + CHANGELOG entry + human sign-off. Never rename or repurpose a field.
- **I7 — Model identity is index identity.** Embedding model id + dims recorded in `meta` at
  index time; `query` hard-fails (exit 4) on mismatch with a message telling the user to
  re-index or switch embedder.
- **I8 — Eval-first.** No change intended to affect retrieval quality merges without a
  before/after `evals/REPORT.md` delta in the PR description. Numbers come from the harness,
  never typed by hand.
- **I9 — Incremental and idempotent indexing.** Re-running `index` on an unchanged repo
  embeds zero chunks. Per-file content hashes are the mechanism.
- **I10 — One ticket, one session, one reviewable diff.** Target < ~400 changed lines. If a
  ticket balloons, land the green subset and file a follow-up ticket instead of pushing on.

## 3. Scope boundaries — v1

**In:** Python, TypeScript/TSX, JavaScript · `index`, `query`, `status`, `doctor`,
`skill install` (+ reserved `enrich`) · hybrid retrieval + explanations + snippets + open
commands · gated graph enhancement (post-G1): `related`, graph boost · eval harness with
published numbers · incremental indexing · PyPI release · SKILL.md packaging.

**Out (do not build, do not scaffold "for later"):** git-history search · watch mode /
daemon · VS Code extension code · generative LLM rerank (except opt-in `ask`, I2) or answer synthesis · multi-repo /
global index · non-code files (docs/PDF — Graphify's turf) · plugin systems · any server or
external DB · languages beyond the three · GUI.

If a ticket seems to require an out-of-scope item, stop and ask (§12).

## 4. Architecture boundaries

```
core/    THE ENGINE. Pure library: paths + strings in, schema objects out. Headless (I4).
cli/     Thin typer app. Owns argv, stdout/stderr, exit codes, pretty-printing. No logic.
skill/   SKILL.md template + installer. Instructs agents to call the CLI with --json and
         render results; the skill never embeds retrieval logic and never formats prose
         on the engine's behalf.
(future) VS Code extension: separate repo/phase. Consumes `csearch query --json` over a
         spawned process. Its contract with this repo is exactly: the §6 schema, the §5
         command surface, exit codes, and sub-second warm queries. Nothing in this repo
         may reference the extension.
```

Dependency direction: `cli/ → core/`, `skill/ → (nothing at runtime)`. Never the reverse.

## 5. CLI command surface (the exact contract)

```
csearch index   [--repo PATH] [--force] [--embedder local|api:NAME]
csearch query   TEXT [--repo PATH] [-n N (default 5)] [--json] [--no-graph]
csearch status  [--repo PATH] [--json]     # counts, model id, staleness, graph presence
csearch doctor  [--json]                   # env/install checks, actionable fixes
csearch enrich  --from-file FILE [--repo PATH]   # reserved; no-op until V2 eval demands it
csearch skill install [--target claude|codex|all]
```

Rules: `--repo` defaults to auto-detected git root of cwd but is always overridable — no
other cwd dependence. Flags are append-only; renaming/removing a command or flag requires
human sign-off. Exit codes: `0` success · `1` usage/config error · `2` no index found ·
`3` internal error · `4` embedder/index mismatch (I7). `query` with `no_confident_match`
still exits 0 (it is a valid answer).

## 6. Result schema contract

`schema_version: "1.0"`, defined solely in `core/schema.py`, shaped exactly as CLAUDE.md §2:
`index_meta` (repo_root, indexed_at, embedding_model, graph_source, stale_files), `results[]`
with `rank, file_path, start_line, end_line, kind, symbol, language, score, matched_via[],
explanation, snippet, open{vscode,generic}, related[]{relation, file_path, line, symbol,
edge_confidence}`, and top-level `no_confident_match`. Versioning rules are I6. `related` is
`[]` (not null) pre-G1 or when no graph is present. `score` is normalized fused relevance —
relative, not calibrated probability; never present it otherwise.

## 7. File/module ownership rules

Exactly one module is allowed to know each secret:

| Knowledge | Sole owner |
|---|---|
| Output shape | `core/schema.py` |
| graph.json format (post-G1) | `core/graph/graphify_adapter.py` behind `provider.py` interface |
| Embedding models / API calls | `core/index/embedder.py` (LocalEmbedder, ApiEmbedder, FakeEmbedder) |
| SQL / table layout / migrations | `core/index/store.py` |
| Tree-sitter node types per language | `core/chunker/<language>.py` |
| Identifier splitting + FTS population | `core/index/lexical.py` |
| Fusion math + graph boost | `core/search/fuse.py` |
| matched_via → English sentence | `core/search/explain.py` |
| stdout, colors, exit codes | `cli/` |
| Eval thresholds + metrics | `evals/run_eval.py` (+ gate criteria in this file, §10) |

A diff that spreads one of these across two modules is wrong even if it works.

## 8. Logging / stdout / stderr rules

- stdout: result JSON (`--json`) or human pretty output. Nothing else, ever — no progress
  bars, no "Loading model…", no deprecation warnings (suppress or route them).
- stderr: structured-ish logs via `logging` with `-v/-vv` verbosity on the CLI; default WARN.
- `core/` uses `logging.getLogger(__name__)` only; handler configuration lives in `cli/`.
- Tests assert stdout purity: run each command, parse stdout, fail on any non-conforming byte.

## 9. Pipeline summary (implement to this, argue in CLAUDE.md)

**Index:** walk repo (respect .gitignore + generated-code filters) → tree-sitter chunks per
function/method/class + one module chunk, ~1,500-token cap with overlap → store chunk rows +
FTS5 (name + split identifiers + docstring + comments) + sqlite-vec vector per chunk (local
embedder default) → per-file hash for incrementality. Post-G1 only: ingest
`graphify-out/graph.json` → edges + communities joined by (file, symbol, line containment).

**Query:** embed query with the index's embedder → top-40 cosine · top-40 FTS5 BM25 →
RRF(k=60) → (post-G1, if graph present, unless `--no-graph`) small additive boost for
candidates sharing a community/1-hop link with other top candidates → top-N → attach
`related` from 1-hop edges (post-G1) → template explanation from `matched_via` → schema JSON.
Floor on fused score sets `no_confident_match`. Everything in one `csearch.db` SQLite file.

## 10. Eval-first development rule + Gate G1

The harness (`evals/run_eval.py`, query YAMLs in `evals/queries/`) is built **before** the
retrieval code is finished (ticket T7) and is the arbiter of every quality argument.

**Labeled set requirements:** ≥30 natural-language queries across ≥2 real repos, ground-truth
file + line-range per query, ≥10 tagged `vocab_gap` (query's key terms absent from target
code). Metrics: recall@1, recall@5, MRR — overall and per-tag — for ripgrep baseline,
lexical-only, dense-only, hybrid.

**Gate G1 (unblocks all Graphify work, per A2) — all three must hold on the labeled set:**
1. hybrid recall@5 ≥ ripgrep recall@5 overall;
2. hybrid recall@5 ≥ ripgrep recall@5 + 0.15 (absolute) on `vocab_gap` queries;
3. hybrid MRR > ripgrep MRR overall.

If G1 fails: iterate chunking / identifier splitting / embedding model (V5 bake-off), then —
still failing — run the A1 quality ceiling: API embedder trial, then `--enrich` summary trial
(index-time LLM, keys required, opt-in). If the ceiling passes G1 but local doesn't, record
it in `evals/REPORT.md` and stop for a human decision on defaults (I1). Starting Graphify
work as a workaround for failing G1 is forbidden — the graph does not fix retrieval recall.

## 11. Milestones and Definition of Done

**M1 — Premise proven (T1–T7).** DoD: Python-only end-to-end `index`+`query` on a real repo;
schema golden test green; eval harness runs in CI on the starter set; G1 evaluated and the
result — pass or fail — committed in `evals/REPORT.md`; all invariant tests (I1 keyless run,
I5 stdout purity, I7 mismatch, I9 idempotency) green. Acceptance tests: §14.

**M2 — Usable tool (T8–T10).** DoD: TS/TSX/JS chunking with fixture tests; pretty output,
snippets, explanations, `doctor`; indexes a 50k-LOC repo cold in < 15 min on a laptop CPU;
warm query < 500 ms p50 on that index; ignore rules verified on a repo containing
node_modules and generated code.

**M3 — two-branch milestone (§17).** If G1 passed → M3-A, graph enhancement. If G1 failed →
M3-B, retrieval remediation ladder; its DoD is in §17. M3-A DoD: adapter parses pinned Graphify version;
join fidelity ≥ 85% of Graphify code nodes on eval repos (measured, in REPORT.md); `related`
populated with edge provenance; boost A/B result recorded and the losing configuration
removed or defaulted off; `--no-graph` and graph-absent paths tested.

**M4 — Skill release v1.** DoD: `skill install` writes a working SKILL.md; one recorded
agent session using the skill successfully on an unseen repo; PyPI package installs via
`uv tool install csearch` on a clean machine; README contains the benchmark table generated
from REPORT.md and a demo GIF.

**M5 — Extension spike (only if M4 shipped).** DoD: separate spike repo; panel renders
`--json` results; click jumps to `file:start_line`. Readiness preconditions: schema stable
since M1, `doctor` covers missing-engine case, warm query still sub-second.

## 12. Rules for coding agents

**Stop and ask a human (do not improvise) when a change would:** bump or break the schema
(I6) · add a runtime dependency or any new top-level module · touch `core/graph/` before G1
is recorded as passed · alter eval queries, metrics, or the G1 thresholds · rename/remove
CLI commands, flags, or exit codes · change the default embedder or make any keyed path a
default (A1/I1) · require network access outside the declared embedder · implement anything
in the §3 "Out" list · exceed one session / ~400 lines (I10 — land the green part first).

**Improvise freely on:** internal refactors within a single module · adding tests ·
error-message and log wording · docstrings · performance work that changes no behavior.

**Session protocol:** (for implementation tasks) read this file + the ticket → restate the ticket's Done condition in the PR description → implement → run `uv run pytest` and, for retrieval-affecting changes, the eval harness (I8) → diff must include tests for new behavior. Never mark a ticket done
with skipped/failing tests; never fabricate numbers; if a fixture must change, explain why
in the PR. At the start of each pass, before coding anything, read HANDOFF.md. At the end of 
each pass, remember to update both HANDOFF.md and DEVLOG.md. If there was any issues ecountered/bug fixes, record the issue and the fix (if one was applied and was successful) in greater details (as it might be used in technical interviews).

(for architectural review or planning tasks) read this file + previous tickets + DEVLOG. Then carefully
check codebase if everything is implemented correctly, if nothing that is marked done is actually incomplete or bugged/doesn't work - if there is FLAG it and create emergency fix tickets with detailed fix instructions. If everything looks good, then using the instructions/vision described in this file (AGENTS.md), plan the next block of 5-6 tickets - for each ticket estimate the difficulty of the task (simple/medium/hard), then also plan a series of tests the user can try on (with instructions) after all tickets from the next block is implemented.

## 13. Anti-patterns (auto-reject list)

- Adding Neo4j/FAISS/Qdrant/Chroma or any service/daemon — one SQLite file, period.
- Generative LLM calls in the query path; making `api:` embedders or enrichment a default.
- Graphify imports, adapters, or "just scaffolding" before G1. (A2)
- `print()` in `core/`; progress bars on stdout; cwd-relative path logic.
- Speculative abstraction: plugin registries, multi-repo config, extension hooks in this repo.
- Tuning to MTEB or vibes instead of `evals/REPORT.md`.
- Silent schema drift, field renames, or "temporary" extra fields without version discipline.
- Building `--enrich` before the V2 vocab-gap eval demands it.
- A fourth language grammar.
- Prose answer synthesis inside the engine or skill — presenting results is the agent's job.
- Hand-edited eval reports.

## 14. Acceptance tests — Milestone M1

Run on a clean checkout, all API env vars unset (I1). Every step must pass:

1. `uv sync && uv run pytest` — green, including the schema golden test against
   `tests/fixtures/result_v1.json`.
2. `uv run csearch index --repo tests/fixture_repo` — exit 0; stderr shows counts; stdout
   empty. Re-run immediately: exit 0 and "0 chunks embedded" (I9).
3. `uv run csearch query "parse configuration from environment" --repo tests/fixture_repo
   --json 2>/dev/null | python -m json.tool` — parses; validates against `schema.py`
   (`schema_version == "1.0"`); `results[0]` carries real `start_line`/`end_line` spanning
   the target function (I5, I6).
4. Vocabulary-gap unit test: with `FakeEmbedder` rigged so only the vector leg can find it,
   a query sharing zero tokens with the target function returns it in the top 5.
5. `csearch query` against an index whose `meta` records a different model id — exit 4 with
   an actionable message (I7).
6. `csearch query --repo /tmp/empty-dir` — exit 2, not a traceback.
7. `uv run python evals/run_eval.py` — writes `evals/REPORT.md` containing recall@1/@5 and
   MRR for ripgrep / lexical / dense / hybrid, overall and per-tag, on the starter set.
8. G1 evaluated against §10 and the verdict (pass/fail + numbers) committed in REPORT.md.
   M1 is complete even if G1 *fails* — an honest fail is a valid M1 outcome; it redirects
   work to the §10 remediation ladder instead of unblocking graph tickets.
9. Grep the codebase: no `print(` under `src/csearch/core/`; no imports of `cli` or `skill`
   from `core` (enforced by a lint test).
10. Full suite passes with `ANTHROPIC_API_KEY=x OPENAI_API_KEY=x VOYAGE_API_KEY=x` **set**
    as garbage values too — proving the local path never silently reaches for a key.

## 15. Active implementation tickets

The active ticket queue lives in `TICKETS.md`. That file owns T1–T10 status, the inserted
T7.1 cleanup ticket, expected files, invariants at risk, and Done conditions. Agents should
pick the top unblocked `TODO` ticket from `TICKETS.md` unless the user explicitly directs
otherwise.

T11+ remain defined in §17–§19 below because those tickets are milestone/branch dependent.
The M3 set is conditional on the G1 verdict: exactly one branch unblocks. Nothing in §17 may
start before T7 commits the G1 verdict. A2 still applies.

## 16. Ticket queue discipline

Tickets live in `TICKETS.md` in this format: goal, Done condition, files expected to
change, invariants most at risk, and status. Agents pick the top unblocked ticket only.
Finishing early ≠ starting the next ticket in the same session; smaller diffs review better.

## 17. M3 ticket set — conditional on the G1 verdict

Branch selection is mechanical: T7 commits the G1 verdict to `evals/REPORT.md`; that commit
unblocks exactly one branch. An agent that cannot find the verdict must stop and ask (§12),
not infer it. If Branch B later produces a G1 pass, Branch B halts immediately (no
gold-plating past the gate) and Branch A unblocks with its full ticket set.

### Branch A — G1 PASSED → graph enhancement

**T11A — GraphProvider interface + NullProvider.** `core/graph/provider.py`: protocol with
`edges(chunk_id)`, `communities()`, `metadata()`; `NullProvider` returning empty everywhere.
Wire `engine.query` through the provider so `related=[]` / no boost is the *default
codepath*, not an error path; `--no-graph` forces NullProvider.
*Done:* all pre-M3 tests pass unchanged with NullProvider; interface documented as frozen
(changing it = stop-and-ask).

**T12A — Graphify adapter, parse only.** Pin the Graphify version in README + CI.
`graphify_adapter.py` parses a committed fixture `graph.json` (generated once from the
pinned version) into typed nodes/edges with `EXTRACTED/INFERRED/AMBIGUOUS` confidence and
community ids. Code-node types only; doc/media nodes dropped with a counted stderr log.
Unknown/renamed fields → exit 3 with a message naming the pinned version (schema-drift
tripwire). No join logic in this ticket.
*Done:* fixture parses to expected typed objects; drift test (mutated fixture) fails loudly.

**T13A — Chunk↔node join + fidelity gate G2.** Join rule per CLAUDE.md §3.3: same file →
node line within chunk span → prefer exact label==name → smallest enclosing span tiebreak.
`csearch status` reports join %. Run against the eval repos with real Graphify output;
commit the fidelity number to REPORT.md. **G2: ≥85% clean joins unblocks T14A/T15A**; below
that, fix the join rule (allowed: qualified-name matching, span padding) and re-measure —
do not build `related` on a leaky join.
*Done:* fidelity measured and committed; ambiguous joins logged, never guessed silently.

**T14A — `related` population.** 1-hop `called_by` / `calls` / `imports` from the edges
table, `edge_confidence` passthrough, capped at 5 per result ordered by confidence then
same-community first. Graph-absent and `--no-graph` paths return `[]` (schema rule §6).
*Done:* schema-valid `related` on the fixture repo; snapshot test of pretty output showing
related lines; NullProvider path still green.

**T15A — Graph boost + A/B.** Additive boost (config-owned constant in `fuse.py`) for
candidates sharing a community or 1-hop edge with other fused top-20 candidates. Run the
harness boost-on vs boost-off; commit both rows to REPORT.md; default to the winner and
delete or default-off the loser (M3-A DoD). An honest "boost adds nothing" is an acceptable
outcome — `related` alone justifies the branch.
*Done:* A/B table committed; decision recorded in this file's changelog line.

**T16A — Graph lifecycle.** Staleness: compare graph.json mtime/hash against index;
`status`/`doctor` say exactly what to run (`graphify update`) when stale; re-ingest upserts
by node id and re-joins only affected files.
*Done:* modify a file → regenerate graph.json → re-ingest updates edges without a full
rebuild; stale-graph warning proven by test.

### Branch B — G1 FAILED → remediation ladder (execute in order, stop on pass)

Order mirrors §10 and is mandatory: diagnose → cheap structural fixes → local model swap →
keyed ceiling (A1) → decision. Each ticket ends with an eval re-run; the moment any re-run
passes G1, commit the verdict, halt the ladder, and unblock Branch A.

**T11B — Miss autopsy.** `evals/autopsy.py`: for every failed query, classify the miss —
`chunking` (ground-truth span not covered by any chunk, or span drift), `lexical` (FTS leg
missed), `dense` (vector leg missed), `fusion` (a leg ranked it top-40 but RRF buried it),
`labeling` (ground truth looks wrong — flag for human). Output a per-cause table appended to
REPORT.md.
*Done:* 100% of failed queries carry exactly one primary cause label; top cause identified.
This ticket treats nothing; it decides which of T12B/T13B matters.

**T12B — Structural fixes (chunking + lexical).** Driven strictly by T11B's top causes.
Allowed levers: comment extraction into FTS, docstring/name column weighting, identifier
split edge cases (digits, acronyms, kebab-case), module-chunk contents, chunk overlap size,
RRF k / per-leg top-k. Forbidden: new dependencies, new retrieval legs.
*Done:* eval delta committed per lever (one commit per lever so the diff→delta mapping is
auditable); G1 re-run verdict recorded.

**T13B — Local embedding bake-off (V5).** Swap-in runs of 2–3 local candidates (e.g.
jina-code-v2 default vs Qwen3-Embedding-0.6B vs one open code-specialist) on the same
harness; record recall/MRR + index throughput (chunks/sec) + query latency per model.
Changing the shipped default = human sign-off (§12), presented with this table.
*Done:* bake-off table in REPORT.md; recommendation written; G1 re-run with best local.
*Outcome (2026-12-19, owner sign-off):* default switched from jina-code-v2 to granite-small-r2, together with
the research keyword index and the path prior; evidence in `experiments/2026-11-research/LOG.md` (D2, D3) and
`evals/REPORT_G1.md` (hybrid r@5 0.481 -> 0.635; G1 still FAIL on vocab_gap by one query).

**T14B — Keyed ceiling, part 1: API embedder (A1).** Implement `ApiEmbedder` behind
`--embedder api:NAME` (index + query symmetric, I7 enforced); run the harness with one
strong API code model. Keys read from env, absent-key failure message tested; CI keyless
suite stays green (I1).
*Done:* ceiling row in REPORT.md; explicit note whether the gap vs best-local is material;
no default change.

**T15B — Keyed ceiling, part 2: `--enrich` prototype.** Index-time one-line summary cards
per chunk; stored as an FTS column and included in the embedded text; both supply paths from
CLAUDE.md §5 (agent-generated via `enrich --from-file`, and env-key direct). Evaluate on the
`vocab_gap` tag specifically — that subset is what this feature exists for.
*Done:* enrich-on vs enrich-off delta committed; feature remains opt-in and undocumented in
README until a human promotes it.

**T16B — Gate decision memo.** Re-run G1 with the best configuration the ladder produced.
Pass → verdict committed, Branch A unblocked, memo notes which rungs mattered. Fail →
stop-and-ask with a one-page memo laying out the human's options: (a) adjust G1 thresholds
with justification, (b) reposition the product (e.g. lexical-first with semantic assist),
(c) accept keyed-by-default (I1 amendment), or (d) pivot. Agents do not pick among these.
*Done:* memo committed; project direction is a human decision on record.

## 18. M4 ticket set — skill release v1 (requires M2 done + M3 branch resolved)

**T17 — SKILL.md + installer.** Skill template: trigger phrasing ("where/how/does the
codebase…"), exact invocation (`csearch query "<question>" --json --repo <root>`), where
`<question>` is the user's whole request — the question plus any error text, stack trace or code they
pasted, links removed, up to ~1,200 characters — never a shortened keyword rewrite (owner sign-off
2026-12-08; evidence: held-out lookup set, best pipeline 65% -> 83% acceptable, offline research
config (granite-small + path prior, the shipped default since 2026-12-19) 27% -> 37%,
`experiments/2026-11-research/LOG.md` 2026-12-07; long-message robustness test in `tests/test_lexical.py`), rendering
rules (show `file_path:start_line`, explanation, related; offer `open.vscode`; never
paraphrase code the user can jump to), error playbook (exit 2 → run `csearch index`; exit
4 → re-index instructions). `skill install --target claude|codex|all` writes to the right
directories, idempotent.
*Done:* installer round-trip test; template lint (no drift from §5/§6 — assert flags and
field names appear verbatim).

**T18 — Dogfood + agent-ergonomics fixes (V6).** Run a real agent session with the skill on
a repo the agent hasn't seen; commit the transcript to `docs/dogfood/`. Fix what it fumbles:
SKILL.md wording, error messages agents misread, missing `--repo` hints. Second recorded
session must succeed without human course-correction.
*Done:* passing transcript committed; every fumble either fixed or filed.

**T19 — Packaging + clean-machine install.** PyPI metadata, entry point, versioning
(0.x while pre-G1-graph, 1.0 at release); CI job on a fresh container: `uv tool install`
from TestPyPI, then run M1 acceptance tests 2–3 and 6. First-run model download UX: size
warning + progress on stderr, resumable, `doctor` reports cache state.
*Done:* clean-container job green; time-to-first-query on a fresh machine recorded.

**T20 — README + generated benchmarks.** Script renders the README benchmark table *from*
`evals/REPORT.md` (I8 — hand-edited numbers are an auto-reject); quickstart (install → index
→ query in 3 commands); demo GIF storyboard checklist (vocab-gap query, related jump,
no-key callout); the Appendix positioning line from CLAUDE.md.
*Done:* README table provably generated (CI check: regenerate and diff-must-be-empty).

**T21 — v1.0 release.** CHANGELOG, git tag, PyPI publish, schema declared frozen at 1.0
(post-release changes follow I6 strictly), GitHub release with the benchmark table.
*Done:* `uv tool install csearch` from real PyPI passes the M1 acceptance run on a machine
that has never seen this repo.

## 19. M5 ticket set — VS Code extension spike (separate repo; only if T21 shipped)

**T22 — Spike scaffold + process contract.** New repo `csearch-vscode`. Extension activates
on command, spawns `csearch query <input> --json --repo ${workspaceFolder}`, validates
`schema_version` (mismatch → notification, not crash), maps exit codes: 2 → "index this repo
first" action button, 4 → re-index guidance, engine-missing → `doctor`-style install help.
No engine code changes allowed from this repo — gaps get filed as tickets upstream.
*Done:* palette command returns parsed results in an output channel on a real repo.

**T23 — Results panel + jump-to-code.** TreeView (or minimal webview): rank, symbol,
one-line explanation; click → `showTextDocument` + reveal `start_line..end_line` selection;
`related` as expandable children with their own jumps; graceful `related: []` rendering.
*Done:* the demo moment works — type a concept, click, cursor lands on the function.

**T24 — Spike verdict memo.** Measure in-editor warm latency vs the sub-second readiness
condition (§11 M5); document schema fields the UI wanted but lacked (filed upstream, per
I6 — the spike never forks the schema); missing-engine UX assessment; go/no-go
recommendation for a full extension phase with estimated ticket list.
*Done:* memo committed in the spike repo and linked from this repo's README.

## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

When the user types `/graphify`, use the installed graphify skill or instructions before doing anything else.

Rules:
- For codebase questions, first run `graphify query "<question>"` when graphify-out/graph.json exists. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- Dirty graphify-out/ files are expected after hooks or incremental updates; dirty graph files are not a reason to skip graphify. Only skip graphify if the task is about stale or incorrect graph output, or the user explicitly says not to use it.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).
