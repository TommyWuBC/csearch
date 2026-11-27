# Handoff — csearch

## Live — Claude Code ⇄ Codex baton

Updated: 2026-11-27 ~03:30 EST by Claude Code, branch `explore/accuracy-and-ab` (committed, not pushed)
Status: WAITING_FOR_USER. The overnight research milestone is done; the summary is in
`experiments/2026-11-research/RESULTS.md`.

### Current state
Research per `experiments/2026-11-research/PLAN.md`: notebook in `LOG.md`, final tables in `RESULTS.md`.

Test (481), scored once per frozen configuration, acc@1 / acc@5:
- Local only (granite-small + keywords): 27% / 54%.
- One Haiku call (`pick=g0-100x10-think`, frozen on dev): 54% / 75%, $0.006, 5.2 s.
- Two Haiku calls (expansion + `pick=gh-50x20`): 59% / 81%, $0.006, 8.7 s. Significantly better than one call
  on test (p = 0.01).
- Agent (Sonnet, 45 sampled): 89% / 96%, $0.116, 12 s.
- Fair grading (blind judge, `judge.py`): agent 96%, pipelines 82–87%.
- Dev-only candidate for the next milestone: expansion + reasoning pick 100 × 10 (`pick=gh-100x10-think`),
  59% / 83% on dev. Do NOT score it on the current test split; that split already informed the choice. Use a new
  held-out set.

### Running jobs
None. The PACE jobs (16205966 embed, 16205967 train) finished. **Free `embers` QOS only; the human said not to use
the lab's paid accounts.**

### Next steps (the human decides)
- A new held-out set (commits after 2026-11-22, or new repos) to test the dev-only candidate.
- Or stop the research and write it up (blog / README benchmark table), and ship the winning pipeline as an
  opt-in `--pick` mode of the CLI. That needs sign-off: it would be csearch's first runtime use of an LLM.

## Historical handoffs (not current running-job instructions)

### Earlier (Claude, 2026-11-26 evening): description test DONE
Branch `explore/accuracy-and-ab` (new; all earlier work committed there, not pushed). Human asked whether a small
local CLI could be accurate; tested Haiku-written per-function descriptions (`experiments/2026-11-accuracy/DESCRIPTIONS.md`).
Held-out: descriptions lift small models 8–15 pts top-1 to Qwen3's level (potion-code 32→47% top-1, granite-small
36→44–46%); Qwen3 + descriptions 58% / 81%. Nothing local near 80% top-1. With a Haiku pick of the top 30:
granite-small 83/90, potion-code 80/85 (≈ Qwen3's 86/90), so the big model isn't needed when an AI picks.
Descriptions: $0.98 / 6 min for 6k functions. Next: the human decides.

### Earlier (Claude, 2026-11-26): A/B DONE — csearch fails the usage bar; WAITING_FOR_USER
`experiments/2026-11-ab/REPORT.md`: 80 graded runs. csearch saves ~3–7% usage (per-task ratio median 0.97 on clean
runs), same quality (78% vs 70% correct), used in 37/40 runs. The 8 plain-arm "no change" runs were an artifact (agent
mistyped the long scratch path → reads refused). Both of the human's criteria now fail: offline top-1 49% (< 90%),
and no meaningful token saving. cs_server stopped. Next: human decides (stop + write up findings, or a new idea).
Lesson for any future headless runs: use short run directories.

### Earlier (Claude, 2026-11-26 00:40): real-task A/B setup
Human approved the "read less" A/B and asked whether users must run Qwen3 locally (yes: ~1.2 GB auto-download;
needs a warm background process because model load takes seconds; CPU-only laptops untested).
- `experiments/2026-11-ab/`: `mine_tasks.py` → `.work/picked.json` (20 real past commits: flask 6, requests 6,
  cue 5, BuzzBoard 3). `cs_server.py` (warm Qwen3 fp16, impl-only, hash-cached vectors; must be running:
  `nohup uv run python experiments/2026-11-ab/cs_server.py > experiments/2026-11-ab/.work/server.log 2>&1 &`),
  `bin/cs` client, `ab_run.py` (Sonnet headless, both arms get the same read-only shell; cs arm adds `cs` + a note),
  `grade.py` (blind Sonnet judge vs the real commit diff, then prints the comparison).
- Running: `python3 experiments/2026-11-ab/ab_run.py reps=2 workers=4` (80 runs, log `.work/run.log`, results
  `.work/results/*.json`; rerun the same command to resume). Then `python3 experiments/2026-11-ab/grade.py`.
- Pass bar agreed with the human: ≥25% lower usage at equal success; the agent actually uses cs.

### Earlier (Claude, 23:50): indexing answer delivered
Summary in `experiments/2026-11-indexing/SUMMARY.md`. Qwen3 fp16 + implementation-only + no slices: umami 9.4k
chunks in 3.6 min (was ~35–45 min), held-out top-5 76% / top-1 44% at L512 (78/49 at full length → keep 1024).
granite models (22–62 s on umami) fall to Semble's level on held-out (58–61%): the accuracy edge is the Qwen3 model.
Still open with the human: whether to run the real-task "read less" A/B (see 22:45 entry).

### Earlier (Claude, 23:20): why indexing is slow
The human asked why csearch indexes so much slower than Semble. Findings (`experiments/2026-11-indexing/`:
`semble.md`, `others.md` from two Sonnet reader agents; `speed.py` benchmark):
- Semble = static lookup-table model (blink-code-16M, ~36 µs/chunk) + mtime-incremental + skip lists; ~1 s for umami.
  Every other tool runs 17–137M models at 256–512 tokens; nobody ships "instant tier now, transformer later".
- Our waste: tests/examples/generated are 31–92% of chunks (fastify 92%), plus slices (umami 13.8k). Not embedding
  them costs **zero** accuracy on dev and held-out (`skiplow=1`); slices add 0 on held-out top-5, +2 on dev.
- M5 throughput on 600 umami chunks: qwen3 fp32 b8 L1024 8.4/s (current) → fp16 14.1/s (identical vectors) →
  fp16 L512 15.7/s (cos 0.9985); granite-r2 68/s; granite-small-r2 210/s.
- Running (`b7u5ossip`): `FP16=1 MAXLEN=512 embed.py {granite-r2-small,granite-r2,qwen3-0.6b} docimpl dev heldout semble`
  (new template `docimpl` = only implementation chunks get vectors). Next: evaluate
  `model=<m> tpl=docimpl prior=1 skiplow=1` on dev / heldout / semble and report the speed-vs-accuracy table.

### Earlier (Claude, 22:45): two kill tests done
- **Semble head-to-head** (`semble_run.py` in `.work/semble-env`, semble 0.7.3; `score_external.py semble dev,heldout`):
  held-out top-5 59% (top-1 31%) vs csearch local 78% (49%); dev 31% vs 75%. Semble indexes in ~1 s vs csearch's
  minutes. **csearch has a real accuracy edge on plain-English questions.**
- **Own-log mining** (`experiments/2026-11-usage/usage_report.py`, aggregates only; 20 Claude sessions, 5 Codex):
  share of cost → searching 6–11%, reading files 18–24%; 63% of main-session cost is re-sending earlier context;
  60% of Claude cost occurs once a conversation is past 200k tokens (90% past 100k); top 3 sessions = 58%. Reads are
  84% of all tool-output volume; 31% of file reads were re-reads. Sample is mostly remote-cluster ML work + this research.
  → A search skill alone can save only a small slice; the cost driver is conversation length / whole-file reads.
- "Where did my usage go" analyzer: already exists (claude-usage-analyzer, ccwhy, tokstat, cc-token-usage, ccusage).
- Proposed to the human: one last decisive test — an in-session A/B where csearch returns exact functions so the agent
  reads less (does that cut total usage ≥25% at equal task success?). If it fails, stop csearch and write up findings.

### Earlier (Claude, 22:10): advisors done
All 3 advisors finished (`experiments/2026-11-brainstorm/advisor-{a,b,c}.md`; a=opus, b=sonnet, c=fable). Consensus:
the human-CLI vision fails the bar; top-1 ≥ 90% is the wrong bar for agent use (the agent reads candidates); first
test = Semble head-to-head on the 111 blind questions (csearch needs +5–10 pts), then an in-session A/B on 20–30 real
tasks. All three expect to stop; their alternative picks converge on *measuring agent tooling* (session token
analyzer / neutral benchmark / per-repo add-on tester). B adds a near-free first check: mine the human's own Claude
Code/Codex logs for the share of tokens spent finding code (stop if <10%). Proposed to the human: run the log mining
+ Semble head-to-head first (both local, ~2 days, no plan usage), and stop csearch if either fails.

### Earlier (Claude, 21:40)
- The human asked: are we being charged? (No: claude.ai subscription login, no API key, extra usage off; usage counts
  against plan limits. Codex uses a ChatGPT login.) They believe a moat exists only if (1) top-1 ≥ 90% and (2) as an
  agent skill csearch costs significantly fewer tokens than the agent searching itself. They asked for my view plus
  2–3 independent agents' opinions.
- Running: 3 independent advisors (opus / sonnet / fable) given only the neutral fact sheet
  `experiments/2026-11-brainstorm/BRIEF.md`; each writes `advisor-{a,b,c}.md` there. My own view, written before
  reading theirs: `claude-view.md`. Next: summarize all four for the human and wait for their choice. If Claude is
  cut off and the advisor files exist, Codex can do the summary.

### Earlier (Claude, 21:20)
- Codex's confirmation supervisor had failed at its first step (it ran `evaluate.py` with system python: no numpy).
  Claude ran the fixed-config steps manually; nothing was tuned on held-out. Logs: `.work/confirmation/{offline,rerank,report}.log`.
- **Held-out result (59 q):** local `model=qwen3-0.6b tpl=doc prior=1 win=1` → top-5 78.0%, top-1 49.2%, file 89.8%
  (umami 60 / httpie 93 / fastify 71 / apptrack 87). + Haiku top-30 rerank (`rr.llm-haiku-heldout`) → top-5 89.8%,
  top-1 86.4%; median 3.9 s, $0.0041/query. Agent (Sonnet) 100% / 100%. Report: `experiments/2026-11-accuracy/REPORT.md`.
- `docs/DIRECTION.md` now opens with an evening update and 3 options (publish findings / small honest release /
  evidence-first re-brainstorm). **Waiting on the human's choice.** Don't start building any of them.
- Relay: added a usage watch (`relay.py statusline` + `hook-usage`, wired in `.claude/settings.local.json`; tests in
  `tests/test_relay.py`). Whether the VS Code extension runs status-line commands is unverified: check that
  `.relay/usage.json` appears and updates during an interactive session.

### Goal and scope
The human asked us to continue independently and keep a resumable written record. Continue Claude's afternoon
research: (1) validate duplication prevalence on a larger public sample, (2) get search accuracy to ≥80%, ideally
≥90%, and (3) maintain the relay. The immediate deliverable is a held-out accuracy confirmation and a plain-language
report. Do not start a new product direction before the human decides. The morning `docs/DIRECTION.md` recommends
a duplicate guard, but the later prevalence evidence weakens that recommendation. The older ticket queue is not
the active research work. Official product G1 remains FAIL in `evals/REPORT_G1.md`.

### Done so far
- **Prevalence study complete:** `experiments/2026-11-prevalence/REPORT.md`. Included 53 AI-heavy, 56 pre-2022,
  and 38 recent untagged repos. Copy-paste medians 1.15% / 5.09% / 1.98%; hand sample harmful 16/50 vs 10/30.
  Codex independently recomputed these headline figures from CSVs. No evidence here that AI-heavy repos have
  more textual duplication. Semantic duplicates were not measured; observational groups differ substantially.
- **Dev accuracy reproduced from caches:** qwen3-0.6b + path prior + 20-line windows + Haiku index descriptions:
  top-five span recall 75%, top-one 60%. Haiku top-30 rerank: top-five 98.08%, top-one 90.38%, vocab_gap 92.86%.
  Fully local dev (without descriptions) is also 75% top-five, 57.69% top-one, vocab_gap 35.71%; descriptions improve rank-one/gap. Dev was used for tuning; these are not generalization claims. Shipped jina-v2 hybrid is ~48% in the official report.
- **Agent baseline checked:** cached Sonnet answers hit 59/59 held-out questions at rank one even with exact
  file-path checks, not the original permissive suffix check. Median ~7 seconds, mean ~$0.129/question API-price
  equivalent. All labels were made by a similar Claude model and await human review: do not claim agents have
  universally solved code search. Dev agent baseline covers only every second question (26), not all 52.
- **Held-out input validation:** all four doc embedding arrays now exist; repo commits match label pins, query
  and chunk counts match vector shapes, vectors are finite/unit-normalized, and all label spans are in bounds.
- **Rerank reliability fix:** `llm_rerank.py` previously treated failed model calls / malformed output as completed
  all-zero rankings. It now rejects failures and invalid candidate IDs, atomically checkpoints every successful
  query, records wall time/cost, and verifies request fingerprints on resume. On failure it cancels queued calls but still checkpoints successful in-flight calls. Optional cache-name isolates held-out
  runs. Legacy dev cache has 52 nonempty selections, but lacks provenance/timing metadata.
- **Generated report:** `experiments/2026-11-accuracy/report.py` generates `REPORT.md` and local
  `.work/final-comparison.json`, including label/cache hashes and source commits. Separates span/file accuracy,
  public/private subsets, costs, and limitations. No private code or individual answers in Markdown.
- **Eval performance fix:** `evaluate.ranked` now lazily initializes Repo; `setdefault(..., Repo(...))` rebuilt
  BM25 on every question even on cache hits. Ranking math unchanged.
- **Validation:** 9 new focused tests; full garbage-key pytest 70 passed / 1 opt-in slow model test skipped;
  Ruff and `git diff --check` clean. Starter smoke generated under `.work/confirmation/starter-smoke.md`.
  `graphify update .` completed after code edits. Full keyless suite before the last aggregate test: 69/1.

### Running jobs — check these before launching anything
- Relay supervisor: **not running** (`python3 scripts/relay.py status`). Obsolete waiter shells
  10949/11136/23251 and old queued evaluator 28224 were stopped; some matched their own `pgrep` forever.
- **Inherited embedding loop:** shell PID **9361**; current worker PID **44723**:
  `embed.py qwen3-0.6b win heldout`. Doc worker 9372 finished; umami doc finished at 17:19 EST.
  Window caches complete for apptrack, Fastify, and httpie; only umami remains. Produces `.work/cache/<repo>.qwen3-0.6b.win.npy` and `<repo>.win.json` (parent chunk IDs).
  Original log: `/private/tmp/claude-501/-Users-bwu-Repositories-csearch/a662cd93-9497-4ac9-b90b-d1a61a54ef6e/tasks/bsiq6gl59.output`.
  A copied checkpoint log is `.work/confirmation/embed-inherited.log`. Cached repos are skipped on resume.
- **Codex confirmation supervisor PID 43287:** `.work/confirmation/run.py`, launched detached. Waits for all
  doc+win arrays, then sequentially runs offline eval, Haiku rerank, and report generation. Stops on failure.
  **Authoritative status:** `experiments/2026-11-accuracy/.work/confirmation/state.json`.
  Logs in that directory: `supervisor.log`, `offline.log`, `rerank.log`, `report.log`; missing means not started.
  `ps -p 9361,44723,43287 -o pid,ppid,etime,time,state` checks exact PIDs without self-matching.

### Next step — fixed configuration, no tuning on held-out
1. Monitor the two jobs. If embedding died before all arrays exist, resume:
   `uv run python experiments/2026-11-accuracy/embed.py qwen3-0.6b win heldout`.
   Do not run a second embedder while the inherited worker is alive.
2. The confirmation supervisor runs these automatically; only run manually if it has stopped:
   ```sh
   uv run python experiments/2026-11-accuracy/evaluate.py heldout 'model=qwen3-0.6b tpl=doc prior=1 win=1' --by=umami,httpie,fastify,apptrack
   uv run python experiments/2026-11-accuracy/llm_rerank.py haiku 30 heldout 'model=qwen3-0.6b tpl=doc prior=1 win=1' llm-haiku-heldout
   uv run python experiments/2026-11-accuracy/report.py
   ```
   Held-out named cache: `rr.llm-haiku-heldout.json` + `.meta.json`. Completed valid queries resume automatically.
   If Claude is rate-limited, preserve the incomplete cache, report that limitation, and resume the same command
   after reset. Never score failure output or silently switch models. The report intentionally requires all rows.
3. Inspect generated report; summarize offline accuracy vs Haiku tier vs agent baseline. These held-out runs use
   code/docstrings and windows, not model-written descriptions. Do not change settings after seeing results.
4. Present the completed evidence and product choices to the human. Record `Status: WAITING_FOR_USER` when the
   remaining work is a product-direction decision; no automatic promotion of experimental models/features.

### Waiting on user
Choose a direction from `docs/DIRECTION.md` (evening update): 1) stop and publish the findings, 2) release csearch
small and honest (free/offline/private search), 3) evidence-first re-brainstorm. Also: OK to commit this work to
`explore/reuse-guard`?

## Study setup and prior findings worth preserving
Scripts: `experiments/2026-11-accuracy/`; per-script docstrings explain commands. Shared caches/repos/suites in
its gitignored `.work/`. Dataset sets:
- `dev`: 52 blind Flask/Requests questions, human-approved, allowed for tuning.
- `semble`: 304 code-aware AI-written, file-labeled questions on 15 repos; easier/different from blind span search.
- `heldout`: 59 blind questions on umami/httpie/fastify/apptrack; separately agent-labeled, not human-reviewed.
  Private apptrack results stay local. `LABEL_BRIEF.md` describes independent labeling.
Prior research: path downweighting tests/examples/docs/generated ×0.3 was the largest gain; BM25 blending mostly
hurt. qwen3-0.6b/granite-r2 reached 94–95% file-level Semble recall@5, nDCG~0.81. Small cross-encoders did not help;
Qwen3-Reranker-4B was stopped (>1 second/candidate, impractical). Independent Sonnet judge agreed with dev labels
(~77% vs strict 75%). The dev answer is usually in the top 30 (up to 98% with descriptions), so ordering is the
bottleneck. Prior Haiku rerank was 5.5–8.6s/query; the new held-out run records measured cost/time directly.

## Existing uncommitted work — preserve
Claude's TS/JS chunker expansion (`src/csearch/core/chunker/typescript.py`, tests, fixture) covers assignment
functions, wrapped handlers, object/class fields, default arrows, ≥5-line callbacks, interfaces/types/enums,
leftover top-level blocks, parse-error files, and leading comments. Prior recorded TS coverage 29–48%→91–97%;
Semble BM25 JS 73%→90%, TS 53%→72%. Codex did not modify this product diff; current tests pass.
Also uncommitted: relay (`scripts/relay.py`, tests, AGENTS protocol, local StopFailure hook), research dirs, ignore
rules, handoff/devlog. No commit, push, merge, or default-model change made during Codex takeover.

## Known research-metric caveat (not changed)
`evaluate.ndcg10` can exceed 1 when multiple accepted spans overlap the same returned chunk: one chunk covering
labels 10–20 and 30–40 scores 1.2263. It counts each target independently. Do not use its dev/held-out nDCG as a
normalized quality claim; the final report uses recall and omits nDCG. Semble's distinct file labels avoid this
specific case. Any metric correction needs explicit approval under AGENTS.md §12, and is unnecessary for the
current fixed recall comparison. Repro/check details recorded in DEVLOG.

## Gotchas / do not
- tree-sitter and torch together have segfaulted; chunk/embed/evaluate stay separate. tree-sitter pinned <0.26.
- `uv run --with model2vec` changes huggingface-hub incompatibly; use a separate environment for static models.
- Indexes predating `c9d6ce6` contain random-weight embeddings under the same model ID; force a clean rebuild.
- No raw/private experiment outputs in commits. Research runtime stays under gitignored `.work/`.
- Do not push/merge, rewrite AGENTS.md/README direction, change defaults, add runtime dependencies, or touch
  product graph code without required human decisions. `core/` remains headless. Generative reranking is research
  only, outside the product's query path. Public duplicate-study clones still live in Claude's scratch storage;
  preserve its CSVs/REPORT/PROGRESS even if those clones later disappear.
