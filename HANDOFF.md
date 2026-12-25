# Handoff — csearch

## Live — Claude Code ⇄ Codex baton

Status: WAITING_ON_USER

2026-12-25 (night) • Claude • Codex's `codex/instant-lookup` merged into main with the K3 `csearch ask`

- Owner OK'd: push K3 to main (done, 15407e5) and merge Codex's branch (this merge). Both entries below are now
  history on one branch. Combined suite: 151 passed, 4 skipped. Cold `csearch query` 2.3 s -> 0.26 s (measured
  on the smoke index; same top five, first two swapped by the new tie rule).
- README rewritten around query/ask with the set-5 numbers (1189e73); GitHub description and topics updated.
  One live `ask` on the smoke copy after the merge: search 0.2 s, pick 4.0 s, order 1.0 s, agent 5.6 s, 6.1 s total.
- Next (owner): a set 6 only with a specific change to test; otherwise accept ~85% strict on unseen questions.

2026-12-25 (evening) • Claude • K3 product built (local commits); set-5 code resolve running

- SET-4 RESULT (LOG "2026-12-25 R90b set-4 result"): K2 success@5 110/131 = 84.0%; E1 111 / $0.119. All 4 sets spent.
- E1L (lean Sonnet agent) set 4: success@5 110/131, $0.025, median 7.3 s. T = vote(E1L five, K2 five), agent first:
  set 4 116/131 (bar 118 missed by 2). T279 (predeclared): lfreshc 80/86, lheldc 58/62, lset4c 116 = 254/279
  = 91.0% -> PASSES; cost $0.047-0.051 vs E1 $0.053-0.119; median max-wall 8.7-8.9 s (LOG).
- K3 = product `csearch ask`: K2 + lean agent in parallel (30 s cap), merged by vote (src/csearch/ask.py,
  commits 21d0525, 3117af6). Tests 118 passed; core stays AI-free. ask_eval RUN=k3 uses full git snapshots.
- SET 5 RESULT (LOG "Set-5 result"): K3 success@5 63/73 = 86.3% (CI 77-92), @1 45; median 8.98 s; $0.048.
  E1 61/73, @1 41, $0.109. Accuracy target missed; speed + cost met. Ceiling audit: 5 doubtful labels, 3
  granularity (class/caller of gold), 2 real misses. All 5 sets spent. Union of K3+E1 fives: 65/73 (89.0%).
  No untested accuracy idea is left that fits the cost bar; auto-resume cron deleted.

2026-12-25 • Codex independent offline search • branch `codex/instant-lookup`

- Goal — Identify what keeps large offline indexes memory-intensive after fixing padding.
- Isolation — Work only in `/Users/bwu/Repositories/csearch-codex`, forked from da3c894. Claude owns
  `/Users/bwu/Repositories/csearch`, the AI-assisted `ask` experiment, its timings, and set 4.
  The pre-fork checkpoint below is historical here. Do not run its commands or touch its artifacts.
- Done so far — Production Granite fix complete. All 153 tests passed twice and both reports reproduced exactly. Next.js completed in 1,181.53 s (peak 11.5 GiB), Vite in 37.22 s. Both candidate lists matched the old batch-four references. No API or model changes. Follow-up in TICKETS.md.
- Next — Start the memory diagnostic with `tail -60 experiments/RESEARCH_RECORD.md` and `cat .work/padding/{next-memory,summary,replay}.log`. Use small matched samples from `.work/entry/next_inputs.jsonl` and `next_lengths.npy`. Do not repeat the uncapped failure.
- Running jobs — None. Relay idle. All raw measurements and scripts under `.work/padding/`. Keep historical inputs private.
- Waiting on user — Nothing.

### Historical parent checkpoint (belongs to Claude's separate checkout)

2026-12-24 (late night) • Claude • K2 adopted; product (K2) running on set 4; F2/E1/E1h on set 4 done

- Owner (2026-12-24): "keep pushing until we met a hard limit/or you can prove we've reached one. you may also
  adjust the goals/criterias/product direction as you see fit ... autopilot".
- Decision R90b (LOG): primary accuracy = strict success@5; exact first answer, lenient and file@1 always reported;
  speed = median end-to-end on the product path; cost < Sonnet grep. F2 (research form) on both spent unseen sets:
  success@5 134/148 = 90.5%, acc@1 113/148.
- K1 (`csearch ask`, product path): success@5 125/148 (84.5%), acc@1 107, median 7.6 s. Gap diagnosed (product
  embedded bare chunk text; research embeds `path :: name` + code). F6 (pick over the top 200): 136/148, acc@1 109,
  bar failed (LOG).
- Product changes (uncommitted, tests 116 green, ruff clean): offline model load, deep legs, `csearch ask`,
  unparsable-file skip, atomic forced rebuild, README/AGENTS amendment; R90c: `engine.embedding_text` (header +
  outside docstring + code; meta `embedding_text=path-name-v1`; old index rebuilt once), `document_frequencies`,
  `ask` 150 deep -> 100 distinct non-module candidates, repo-wide idf.
- Set 4 BUILT and FROZEN: 131 questions, 46 repos (`lset4`/`lset4c`); predeclaration in LOG "2026-12-24 (night)"
  (product = K2 if it passes its rule else K1, src hash written before the product run; references E1, E1h, F2;
  target success@5 >= 118/131). Pass-a notes in `held_judging_notes.md`. `resolve.py` gained `--set4`.
- K2 passed its rule (LOG "R90c K2 result"): success@5 130/148 (K1 125), acc@1 110 (K1 107); pool coverage
  59/62 + 77/86. Code fingerprint for the set-4 run in LOG. Do not edit `src/csearch` until the set-4 product run ends.
- Done on lset4c (unjudged): F2 (gold-only acc@1 0.57, acc@5 0.78, cov@100 0.90), E1 (0.53 / 0.82, 9 s, $0.119),
  E1h (0.45 / 0.72, 12 s, $0.007).
- Running (background): `RUN=k2 ask_eval.py run lset4c` -> `.work/lookup/ask_s4.log` (indexes each repo first;
  hours). Keep Claude-heavy jobs off while it runs (clean timing).
- Next: when it ends -> `RUN=k2 ask_eval.py export lset4c` + `time lset4c`; ONE blind pooled pass over K2, F2, E1,
  E1h on lset4c (top-1 cards, then `cards lset4c 1000000 <cfg>` per config, judging each batch before the next);
  score topk 1/3/5; apply the predeclared reading; write up. Scratch `poolcov.py` (scratchpad) gives pool coverage.
- 2026-12-25: owner OK'd commit + push + merge: branch pushed and fast-forwarded into main (da3c894). Unpushed
  history was rewritten only to scrub cluster account names (LOG). Further pushes/merges need a new OK.
- Waiting on user — (1) push/merge the K3 `csearch ask` (local commits after da3c894)? (2) build a set 6, and
  with which change, or accept ~85% strict on unseen questions?

### Previous checkpoint and original plan (Claude Code, 2026-12-23)

Branch `explore/accuracy-and-ab`. The chain listed below has finished.

- **2026-12-19 (owner: "work with your recommendations"; "you decide whats best"):** WORKING (Claude).
  - D3 shipped on this branch (not pushed): `b8924e0` product switch (granite-small, research keyword index, path
    prior), `1e3d9bc` research. `.claude/settings.json` and `.codex/hooks.json` local path edits left uncommitted.
  - New target (program R90, LOG 2026-12-19): lookup with the full message, 90%+ acceptable first answers on a new
    held-out set, median < 10 s per search, cheaper than Claude Code grepping by itself. If a target is impossible,
    prove it with evidence of a hard limit; otherwise keep trying approaches.
  - 2026-12-21 (owner: "usage is back, keep going ... autopilot mode"): WORKING (Claude). Phase 1–2 done (LOG
    2026-12-21): on ldevc, Claude grep Sonnet 88.6% / 8.6 s / $0.112, Haiku 85.2% / 11.5 s / $0.005; F2 89.8% /
    7.7 s / $0.025 -> F2 qualifies for held-out confirmation. F2 on lfreshc 75.6% (13 of 21 misses "uncertain"
    neighbours; 90.7% counting those). G1/G2 no gain.
  - 2026-12-23 (owner: "continue"): WORKING (Claude). Done: E1 on lfreshc judged -> 75.6% = F2 (17 uncertain;
    LOG). H1 dropped. Pool-vs-selection analysis and capped-agent timing in LOG. Held-out pass q DONE (804 threads,
    85 kept, 44 repos). R90 confirmation PREDECLARED (LOG 2026-12-23): F2 (workers=1 for clean timing), E1, E1h on
    `lheldc`, one blind pooled judging pass, autopsy rule with an explicit ceiling formula.
  - Later 2026-12-23: F3 (finalist also sees the expanded stage's top 3) +1 question per set, below its bar, not
    included. Held-out set 3 BUILT and frozen: `lheld`/`lheldc`, 62 questions, 32 repos (LOG). Pass a labels in
    `labels.jsonl`.
  - 2026-12-24: CONFIRMATION SCORED (LOG 2026-12-24, judging notes `held_judging_notes.md`): F2 77.4% strict
    (91.9% lenient), 8.6 s median, $0.030; E1 69.4% / 12 s / $0.061; E1h 71.0% / 14 s / $0.005. Speed and cost
    met; accuracy not met; hard limit not shown (label share 9.7% < 10%). All lookup sets now spent.
  - P1 (Sonnet finalist @high) and G3 (call/contain relations shown to the finalist) DONE on spent sets: no gain /
    worse (LOG 2026-12-24). `finalists.py` has `graph=<n>` and `graph_extra()` (kept for the record).
  - 2026-12-24 (owner approved the Opus probe): O1 DONE (LOG 2026-12-24): no meaningful gain (+2 of 148 unseen,
    −3 on dev). Chooser strength is exhausted as a lever. Auto-resume cron deleted.
  - WAITING_FOR_USER: how to proceed on accuracy: (a) accept the result (speed and cost met; 77–79% strict, ~92%
    lenient), (b) count defensible neighbours (lenient) as the target, (c) product change: return two answers,
    (d) stop R90. Any new candidate needs held-out set 4. No commits made; nothing pushed.
  - Experiment calls take `model=<id>@<effort>` (lib.claude, agent.py) for the CLI's `--effort`.

- **2026-12-08 (owner: "I trust your judgement, go ahead"):** product change made: AGENTS.md T17 now specifies that
  the skill passes the user's whole request as the query (not a keyword rewrite); `tests/test_lexical.py` gained a
  long pasted-message robustness test (full suite 105 passed keyless). D1 DONE (dev, LOG 2026-12-08): offline
  csearch + AI picking from its top 100 matches the best pipeline (full question 92% vs 93% acceptable, title 84%
  vs 85%) -> an I2-compatible design is viable. Fixed `pool.cards` for a single `~c` split (the combined
  lfresh+lfreshc pass was unaffected: 0 unjudged).
  - D2 DONE (LOG 2026-12-08/09; 69 of 88 dev questions, sympy/vllm/airflow skipped to spare the laptop): shipped jina
    engine's top 100 holds the answer about as often as the research setup (88% vs 93% full question) -> no default
    change required for the AI-picks design. Offline top-1 is weaker (19% vs 29–30%). Possible owner decision: switch
    the default embedding model (needs an I8 eval report). Embedding runner: `chains/d2_embed.sh` (throttled, parts).
  - WAITING_FOR_USER: whether to run the 3 big repos (~2–3 h of laptop GPU) or leave D2 at 69 questions; whether to
    pursue a default-model change.

- **Goal (owner, 2026-12-05):** first lock in held-out lookup numbers on `ltest` (one shot), then push AI
  selection toward ~90% and push offline search. Both follow-ups need a fresh lookup set to confirm.
- **Status (2026-12-07):** WORKING (Claude). Owner: "keep independently working on it".
  - Fresh set DONE: `lfresh` 86 questions, 41 new repos (`.work/bench/lookup_fresh.jsonl`); `lfreshc` = same with
    title + body (`lookup_ctx.jsonl`). Rules LOG 2026-12-06; notes `2026-12-lookup/fresh_labeling_notes.md`.
  - Fresh confirmation DONE (LOG 2026-12-07 predeclaration + results; scored once; lfresh/lfreshc now SPENT).
    Acceptable first answer, title / full message: offline 27 / 37%, A2 57 / 71%, agent 56 / 72%, U 65 / **83%**
    (73–89). Uc vs U +17/−2 (p = 0.0007); U vs A2 title +11/−4 (p = 0.12). $7.44. Judgments: pooled.jsonl
    `89a1dfb4…`, notes `fresh_judging_notes.md`, blind list `fresh_candidates_blind.jsonl` (open to Codex for an
    independent judge pass, same rules, without reading pooled.jsonl or the notes first).
  - C1 DONE (dev): full question as query -> best AI pooled 93% vs 87.5% same-procedure title (+7/−2, p = 0.18);
    exact-function rate unchanged. LOG 2026-12-06 "C1 results".
  - O3a/O3b DONE (dev, offline): local Qwen3.5-9B (MLX, stopped now) for expansion, then also the pick. Expansion
    alone: exact 20.5% vs L3 26.1 (top-5 up 48 -> 61%). With local pick: exact 27.3%, acceptable 52.3% vs L3 46.6%
    (+18/−13, p = 0.47), ~24 s per search. Not carried to the fresh set. `lib.local_llm`, `qx.parse_expansion`.
  - Code: `lib.lookup_all()`, splits `lfresh`/`ldevc`/`lfreshc`; `resolve.bench(fresh)` never rebuilds v1 with fresh
    repos; `candidates()` orders fresh files last; `pool.judged()` lets `~c` ids inherit title judgments;
    `pool.cards` accepts `splitA+splitB` (one blind pass, judgments keyed by the base id).
- **ltest (DONE 2026-12-05):** predeclaration and results in LOG.md 2026-12-05 entries; RESEARCH_RECORD "held-out
  lookup confirmation on `ltest`".
- **ltest results (acc@1, strict / acceptable 95% / upper if uncertain counts):** offline L3 17 / 22 (15–32) / 29;
  cheap AI A2 42 / 61 (50–70) / 78; Haiku agent 39 / 62 / 79; best AI U 49 / 74 (64–82) / 90. U vs A2 +15/−3
  (p = 0.008). All below dev-based predictions except U strict; strict fell ~10 points from dev. $3.70.
- **ltest is spent.** The owner's next steps (push AI selection toward ~90%, push offline) need a fresh lookup set
  (new repos, same mining/review pipeline) for confirmation.
- **Open offer to Codex:** judge `2026-12-lookup/ltest_candidates_blind.jsonl` (182 id/unit pairs) independently
  with `pool.py inspect ltest <id> <unit>` and the LOG 2026-12-05 rules, without reading `pooled.jsonl` or
  `ltest_judging_notes.md` first; write a separate file; report agreement. Neither set is revised afterwards.
  Claude's frozen judgments: `pooled.jsonl` sha256 `00c8a8b1…` (ltest rows: 42 ok, 26 uncertain, 114 not).
- `pool.py`: ltest cards show 30 lines / 800 answer characters and flag truncated units; `judge` takes an optional
  uncertain list (stored as not ok + `uncertain: true`); `score` prints counts and uncertain. Dev scores unchanged.

### Previous live state (Codex, 2026-12-05; superseded)

- **Goal:** independent integrity audit and a bounded continuation of lookup research. This pass is complete;
  fast, cheap, near-perfect lookup remains an unproven project goal.
Status: DONE
- **Done:** no evidence of deliberate sabotage in reviewed paths. Fixed reranker wasted logits/KV, suffix loss,
  checkpointing/repo retention; agent citation mapping; portable Graphify hooks. Corrected O1 keeps identical
  rankings at 9.5 s median versus historical 48 s (not a controlled timing comparison). Cached Haiku citation
  repair raises strict 45/88 -> 48/88; pooled stays 67/88. Historical union prompts were not refreshed.
- **Independent labels:** 24-case source review: 19 agreements, 3 disagreements in both directions, 2 uncertain.
  One disagreement (HTTPX getter/setter sharing a key) was later qualified as an identity ambiguity, not a bad label.
  See LABEL_AUDIT.md and frozen `pooled_audit_2026-12-05.jsonl` (audit notes, not replacement labels).
  Added read-only `pool.py inspect <split> <qid> <file:symbol>` for complete snapshot source, including class
  fragments, and untruncated maintainer context; original 12-line cards now identify themselves as previews.
- **Research continuation:** L3 top 50 covers strict gold for 67/88 and a currently accepted answer for 74/88.
  O1 clips all reachable gold text for 31 questions. Predeclared O2 focused excerpts: strict top-1 21/88 -> 25/88,
  top-5 45/88 -> 48/88, +4/-0, median 9.5 -> 9.6 s (p90 12.0 -> 12.2). Target met, but only two repos gain and
  two old answers were already accepted alternatives. L3 top-1 is 23/88. Keep O2 as research, not a product default.
- **Next:** inspect the 14 dev queries without a known acceptable L3 top-50 answer. Distinguish actual retrieval
  misses from ambiguity and unjudged alternatives before another method. Clarify/adjudicate disputed relevance
  rules before changing labels or making a held-out usefulness claim. Do not tune O2 caps around its four wins.
  Span-identity migration and product confidence-floor defects are filed in TICKETS.md; changing it needs calibration/eval work.
- **Validation:** 104 tests pass, 1 explicit model-download skip (keys unset and garbage keys); Ruff and diff
  checks pass. Graphify AST refreshed. Original labels/benchmark hashes unchanged; ltest still reserved.
- **Running jobs:** none; relay not running. Both reranker runs have per-query checkpoints for reproducibility.
- **Waiting on user:** nothing for the next diagnostic. No provider calls, new downloads, commits or publishing.
- **Evidence:** `experiments/2026-12-lookup/{AUDIT,LABEL_AUDIT,EXCERPT_STUDY}.md`; raw checks and generated
  comparisons in `experiments/2026-11-research/.work/audit-2026-12-0{4,5}/`. Append research steps to
  `experiments/RESEARCH_RECORD.md`, `experiments/2026-11-research/LOG.md` and DEVLOG.md.

### Previous live state (Claude, 2026-12-01; superseded)

Updated: 2026-12-01 by Claude Code. Branch `explore/accuracy-and-ab`; research changes local and
**uncommitted** (no push/merge).

- **Goal (owner, 2026-12-01):** a "where is X" **lookup** search that is fast, cheap, preferably offline, close to
  100% right first. Change localization ("what to change") is deferred, still wanted later as a feature.
- **Status:** WORKING (Claude), dev-only experiments; `ltest` untouched.
- **Done so far (details: LOG.md 2026-12-01 entries, RESEARCH_RECORD running log):**
  - built the lookup benchmark from GitHub threads with maintainer code links: `experiments/2026-12-lookup/`
    (`mine.py` -> `resolve.py` -> two-pass review in `labels.jsonl` -> `resolve.py bench`). **177 questions, 69
    repos, 88 `ldev` / 89 `ltest`** (`.work/bench/lookup.jsonl`; splits "ldev"/"ltest" in `lib.queries`).
  - lookup prompts added (set "lookup" only) to `qx.py`, `agent.py`, `finalists.py`.
  - pooled acceptability judgments (`pool.py`, `pooled.jsonl`; rule in LOG). `ldev` strict / pooled acc@1:
    offline hybrid 26 / 47; + Haiku expansion 39 / 68; + Haiku pick 55 / 81; Sonnet finalist 59 / 84;
    union U 59 / 85; Haiku agent 51 / 76.
- **Running now:** `rerank.py ldev` (local Qwen3-Reranker-0.6B over offline top 50; predeclared in LOG).
- **Next steps (Claude's plan):** offline push on `ldev` (local re-rankers, stronger local embedders, possibly on
  PACE embers); analyse remaining AI misses; then one predeclared confirmation on `ltest`.
- **Waiting on user:** nothing blocking. Open owner questions from 2026-11-30 (AI in the query path; success
  definition) now read as: lookup uses strict and pooled numbers side by side.
- **Usage note for any agent:** experiment model calls run through `claude -p` on the owner's Claude login. A
  Claude usage limit stops them whichever agent launches them. During a limit, do no-model work (analysis,
  write-up, code); never retry in a loop.
- **Rerunnable chains:** `experiments/2026-11-research/chains/hold{2,3}_chain.sh`.
- **Running research record: `experiments/RESEARCH_RECORD.md`** (owner, 2026-11-30: "write up as you go"). Every
  agent appends a dated entry after each research step (motivation, method and config names, prediction, numbers,
  files), alongside LOG.md. It is the source for the eventual final write-up.

### 2026-11-29 day → 11-30 (Claude): agent beside the pipeline → CONFIRMED on hold3 (DONE)
Owner: "keep pushing… see how far we can realistically push it" (no rush).
- Write-ups: `experiments/2026-11-research/RESULTS.md` "Latest result"; notebook LOG.md "2026-11-29 (day)"
  (predeclarations before every run, then results). New no-model scripts: `../2026-11-theory/remaining.py`,
  `pool.py`.
- Diagnosis: the Sonnet agent's lead came from answers outside the 100-pool (5/7 on its 60), not selection. A
  deeper pool adds 1–5 points (`run.py depth=`, default unchanged; the old "bigger pool adds nothing" was an
  RRF-top-100 artifact). Whole-file filling is worse.
- Found cheap: Claude Code with Haiku as an agent costs ~$0.008/search and ties the focused two-call pipeline.
- Mechanism U: Haiku agent beside expansion + focused pick; Sonnet finalist reads pick five + agent citations (≤10)
  (`finalists.py union=agent.haiku reuse=…`, `agent.locate`, `run.apply_pick(rows)`).
  - Dev: hold 69.3 → 75.9%, hold2 74.0 → 78.3%.
  - **hold3 (new split; 8 unused repos; 320 q; sha256 b582306d…; predeclared): 71.2 → 74.7% (+18/−7, p=0.043,
    primary CONFIRMED); top 5 81.2%; Sonnet agent's 60: 45 vs 45 at $0.043 vs $0.129.**
- Failed and dropped: seeding agents with the pipeline's five (Haiku 37 vs 42; Sonnet +1 at the same cost); Haiku
  finalist over the union (64.4%).
- Bug fixed after scoring: focused excerpts depended on PYTHONHASHSEED (near-tie flips; reruns re-asked 85/320).
  Existing focus caches stay valid for scoring; rerunning `pick.py focus=1` re-asks part of them. Test added.
- `agent.py`: `seed=`, hold2/hold3 samples, pid-unique export dirs. All three holdouts are spent; any further
  claim needs a fourth fresh set.
- Spend ≈ $52 (API-price estimates); one 5-hour limit, one network outage, both resumed from cache.
- Not changed: product code, defaults, schema, dependencies. Before any push: scrub `remote/*.sbatch`.

### Overnight 2026-11-29 (Claude): diagnosis → predicted fix → CONFIRMED on hold2 (DONE)
Owner: "keep working on the direction you think makes the most sense" (peer-review steps 2–3).
- Write-ups: `experiments/2026-11-theory/DIAGNOSIS.md` (summary first), `LABELS.md` (hand labels);
  `experiments/2026-11-research/RESULTS.md` "Latest result" section; notebook LOG.md 2026-11-29 (predeclarations
  written before each run, then results). New scripts (no model calls): `diagnose.py`, `dose.py`, `sample_misses.py`.
- Diagnosis: the Haiku pick drops answers whose matching text is below its 10-line excerpt (dose-response, holdout
  kept 94% → 37%; finalist unaffected; replicates on commit-message requests in dev/test; absent on SWE-bench).
  History signals are redundant with text (fusion hurt dev; dropped). Pool misses mostly unanswerable; ceiling ≈ 85%.
- Fix: focused excerpts (`pick.py focus=1`; `focus_weights` idf now snapshot-only, test added).
  - Spent holdout: pick top-5 71.6 → 76.9% (predicted ~78); + Sonnet finalist 65.7 → 69.3%.
  - **hold2 (new split; 8 unused repos; 300 q; sha256 e64e69e7…; predeclared): pick top-5 76.0 → 82.3% (+22/−3,
    p<0.001, primary CONFIRMED); pick top-1 51.0 → 64.0%; + Sonnet finalist 70.7 → 74.0% (+20/−10, p=0.10).**
  - New best pipeline: expansion + focused pick + Sonnet finalist, ~$0.032/search. Two-call version: 64% for ~$0.009.
- hold2 is now spent for confirmation too. Next confirmation needs another fresh set.
- Shallow clones deepened to 2024-07-01; hold2 clones from 2024-07-01 (data only). Spend ≈ $26 API-price estimates;
  hit the 5-hour plan limit once (finalists resumed from cache).
- Not changed: product code, defaults, schema, dependencies. Before any push: scrub `remote/*.sbatch`.

### Claude's peer review of Codex's review (2026-11-28)
`experiments/2026-11-theory/PEER_REVIEW.md`: Codex's numbers and arithmetic replicate; its critique of Claude's
"selection is limited by evidence" claim is right (confounded by 100-vs-5 list length, thinking, prompt), and
Claude's `REVIEW.md` is corrected. Adopted from Codex: task contract, plan-of-record conflict (best pipeline puts LLM
calls in the query path), SPLADE-doc route. Claude's objections: Codex omits the names-target split and agent
cross-table, sets history aside without measuring it, and sizes vector payloads instead of reranker reading cost.
Combined direction: (1) owner sets a task contract; (2) one no-model diagnostic pass on dev + spent holdout (hidden
evidence, reachability, history AUC, unanswerable share), each tied to a mechanism; (3) one mechanism, paired dev
test, new holdout; (4) training only if misses are decisions over visible code. Alternative: write up now.
Status: WAITING_FOR_USER. Nothing run.

### Independent Codex literature review complete
The human separately requested an academic review, with no more trial-and-error runs. Codex wrote
`experiments/2026-11-theory-codex/REVIEW.md` (12 primary papers, theory, limits, resource arithmetic, proposed
direction) and `EVIDENCE.md` (generated counts from existing caches plus input hashes). Claude's review files
were not opened; the required shared handoff/devlog did reveal his short summary, so independence is not full blinding.

- Recomputed the 303-query partition: 28 outside the 100-pool, 58 discarded before the five finalists, 18 final
  ordering errors, 199 successes. Reordering the same five can gain at most 5.94 points; 82.7% of remaining
  failures are upstream. This locates losses but does not prove ten-line excerpts cause them.
- Academic feasibility is conditional: specialization and adaptive evidence acquisition have supporting papers,
  but their model sizes, metrics, and timing exclusions do not prove agent-level, subsecond, low-memory search.
- Recommended next: define the task and resource budget, then identify which evidence the errors require before
  selecting one mechanism. Preserve fast navigation as the primary promise; deeper change localization is a
  separate operating point. No new model runs, product changes, defaults, dependencies, or benchmark edits.
- Shared next step is the human's synthesis of the two reviews. No automatic restart of the old experiment queue.

### Current task: theory/literature review (DONE, awaiting the human's direction)
The human asked to stop trial-and-error and reason from first principles and the literature: why cheap search lags
the agent, how code search works, and whether csearch's goals (fast, accurate, cheap, low memory, ideally offline)
are possible. No new experiments or model calls were run for this.
- `experiments/2026-11-theory/REVIEW.md`: the argument (summary first). `SOURCES.md`: annotated bibliography with
  a verification level per claim ([V] verbatim, [S] summary-only, [A] abstract). `analysis.py`: reproduces every
  number from our own runs.
- Key conclusions:
  - Concept location ("where is X") and change localization ("what must change") are different problems: 86% vs
    50–66% for our cheap pipeline on held-out data.
  - Our holdout loss is a cascade: recall 91% × selection 79% × judgement 92%. Missing evidence (10-line glimpses)
    is a likely but unproven cause of selection losses; list length is the competing explanation (see peer review).
  - The agent's edge is only on requests that don't name the target (78% vs 61%): adaptive search.
  - We use only textual evidence. Version history is the untried classic source.
  - Local + fast + agent-level change localization has no supporting evidence. Concept location locally is
    plausible.
- Proposed agenda (REVIEW section 7, with predictions and stop rules): measure the query mix; history priors; a
  learning curve for a distilled local reranker; one bounded re-search round; measure the Amdahl bound before any
  agent-assist work.

### Previous live state (2026-11-27 evening)

Updated: 2026-11-27 ~18:00 EST by Claude Code. Branch `explore/accuracy-and-ab`; today's research changes are
local and **uncommitted** (no push/merge). Status: WAITING_FOR_USER. Relay idle; no jobs running.

### Where things stand
- Codex's frozen holdout confirmation (303 questions, 8 new repos) is complete and independently re-verified:
  `experiments/2026-11-research/HOLDOUT.md` (authoritative). Top-1: two-call 49.5%, + Haiku finalist 58.7%,
  + Sonnet finalist 65.7%; agent 78.3% vs Sonnet finalist 61.7% on the same 60 questions.
- Clean one-at-a-time timing (`timing.py`, `.work/timing.json`): two-call 9.6 s, + Haiku finalist 16.4 s,
  + Sonnet finalist 14.1 s p50; agent 12–13 s. **Finalists are not faster than the agent; the edge is cost
  (~4× Sonnet, ~15× Haiku).** Hidden thinking cannot be disabled through the CLI; lean calls cut cost, not time.
- `experiments/2026-11-research/RESULTS.md` rewritten around the holdout, with Codex's reporting corrections.
- Main remaining bottleneck (holdout, analysis only): the Haiku pick's top 5 (71.6% coverage); 58 misses are in
  the 100-pool but never reach the finalist.
- Both benchmark files are frozen: v1 f6d26df5…, holdout aa8722b6…. The holdout is now spent: no tuning on it.

### Next (human decides)
1. Stop and write up (recommended baseline option: the evidence is clear).
2. Push accuracy: a pick that passes on 10–15 candidates + Sonnet finalist (dev ceiling 87–89%); tune on dev,
   confirm on a NEW holdout (new repos). Roughly $10–15 of dev calls plus ~$20 for the second holdout incl. agent.
3. Speed needs a direct API call with thinking off (needs an API key: a product/cost decision) or dropping query
   expansion (−5 points).
Before any push: scrub the cluster account and username from `experiments/2026-11-research/remote/*.sbatch`.
Only free `embers` QOS if cluster work is ever authorized. No product/default/schema/dependency change.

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
