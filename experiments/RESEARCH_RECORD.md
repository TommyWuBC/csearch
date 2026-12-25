# Research record: how far does cheap code search go? (Nov 2026)

**What this file is.** A running, detailed record of the research process: what was done, in what order, why,
what came out, and what went wrong. It exists so a final write-up can be reconstructed later without relying on
chat history. It is not the write-up.

**Rules for keeping it.**
- Append a dated entry after every step that matters: a decision, a run, a result, a failure, a correction.
- Each entry states the motivation, the method (with the exact config names), any prediction made beforehand, the
  numbers, and the files involved.
- Numbers here are copied from the authoritative sources:
  - `2026-11-research/LOG.md`: the raw notebook, with predeclarations;
  - `2026-11-research/RESULTS.md`: the current results;
  - `2026-11-research/HOLDOUT.md`: the first holdout's generated report;
  - `2026-11-theory/*.md`: the reviews and the diagnosis.
  If anything here disagrees with them, they win; fix this file.
- Authors are Claude Code ("Claude") and Codex, relaying through `HANDOFF.md`. The owner directs.

Status at the last update (2026-11-30): the best cheap pipeline ties the Sonnet agent on a fresh-repo sample at about
1/3 of its cost. All three holdouts are spent. Waiting for the owner's direction.

---

## 1. The question, the task, and the yardstick

- **Research question** (`2026-11-research/PLAN.md`, started 2026-11-26): given a natural-language change request,
  how often can a cheap search point to the function that has to change, compared with a coding agent searching by
  itself, and at what cost and latency?
- **Task definition: change localization.** The answer is the function(s) a real change edited. This is narrower
  than "where is X" navigation (concept location), which earlier work found much easier.
  - On the old code-derived questions, the agent scored ~100% and local search ~50%.
  - On real change requests, the agent scores ~75–89% and local search ~20–27%.
- **The reference** is Claude Code (Sonnet), headless, with read-only Read/Grep/Glob tools, in a plain export of the
  snapshot (`agent.py`). Same prompt idea: "find the function(s) that would need to change"; up to 5 `path:line`
  citations.
- **Product context.** The plan of record (`CLAUDE.md`, `AGENTS.md`) forbids generative LLM calls in the query path
  (v1: local, keyless, under 500 ms). The research pipelines break that rule. Whether to change it is an open
  owner decision (section 9).

## 2. How the evidence is built (methods)

**Benchmark construction** (`2026-11-research/build.py`; details in LOG 2026-11-26):
- **Sources.**
  - SWE-bench Verified issues (Python, ≤30 per repo, requests/flask dropped as previously tuned on).
  - SWE-PolyBench 500 JS/TS issues (≤30 per repo).
  - "Fresh" human commit subjects from large active repos.
- **Snapshot.** Each question is searched at the commit before the change; the fix is never visible.
- **Ground truth.** The innermost non-module chunk (product tree-sitter chunker) around each edited line or insertion
  point. Test and doc files are excluded.
  - Commit sets: 1–3 gold functions.
  - Issue sets: up to 5.
- **Commit filters.** Drop docs/test/CI/chore/refactor/typo/dependency/release commits, more than 3 source files or
  200 changed lines, and empty gold. Subjects are cleaned of tracker numbers, `type(scope):` prefixes and Django's
  `Fixed #N --`.
- **Hit rule** ("strict grading"): same file and same symbol name in the top k.
  - Pipelines are scored by (file, name).
  - Agents are scored by whether a cited line falls inside a gold function's span.
- **Metrics.**
  - acc@1 ("right first") and acc@5 ("in top 5");
  - all@5;
  - file@1 and file@5;
  - cov@k (gold anywhere in the top k of the candidate pool);
  - cost and latency per search.

**Data hygiene.**
- **Repos are data only.** Bare partial clones (blobs over 1 MB skipped), read through git plumbing, never checked
  out or run. Python reading downloaded data runs with `-I`.
- **Splits.**
  - Benchmark v1: dev (1/3) and test (2/3), by a stable hash. One early keywords-only look at all splits of the
    fresh set is disclosed.
  - Three later holdouts, each built from 8 repos never used for any decision.
- **Predeclaration protocol** (used for every holdout and every mechanism test since 2026-11-27): before any score,
  LOG.md records
  - the exact configurations;
  - the primary endpoint;
  - the predicted range;
  - the contradiction criterion;
  - the estimated spend.
  Each configuration is scored once and every number is reported, failures included. Resuming after a usage limit
  or outage (cached answers kept, failed calls never cached) is not a rerun.
- **Spent sets** (no further tuning or confirmation): v1 test, holdout (`aa8722b6…`), hold2 (`e64e69e7…`) and hold3
  (`b582306d…`). Spent holdouts may be used as development data.

**Statistics.**
- Paired two-sided exact sign tests on the same questions (`compare.py`), and 95% Wilson intervals.
- Both assume independent questions. Questions share repos, so intervals are optimistic (Codex's note).

**Cost and time.**
- **Cost** is the `claude -p` CLI's `total_cost_usd`: an estimate at API prices. The runs actually used the owner's
  subscription.
- **Lean calls** (`lean=1`: short system prompt, no user settings or plugins) cut the fixed overhead from ~21k to
  ~1k tokens.
- **Times.** Clean, one-at-a-time timing exists only for dev (`timing.py`). Many other times were recorded under
  6–13 concurrent calls and are rough.
- **Hidden thinking.** Haiku and Sonnet use adaptive extended thinking that the CLI cannot switch off. It is the
  main latency term.

**Compute.**
- The Mac (M5, MPS) for embeddings.
- The GT PACE cluster, free `embers` QOS only, for SweRank embeddings and reranker training.
- No paid lab accounts.

## 3. Timeline at a glance

| Date | Phase | Headline |
|---|---|---|
| 11-25/26 | Pre-research product checks | Old 59-question set: local 49%, + Haiku 86%, agent 100%. A real-task A/B: csearch saves only 3–7% of an agent's cost (bar: 25%). The owner switched to research mode. |
| 11-26 | Benchmark v1 | 702 real questions (dev 221 / test 481). Keywords alone: 20% / 42%. |
| 11-26 | Codex integrity pass | BM25 statistics leaked across snapshots; incomplete pick caches were silently scored. Both fixed. |
| 11-26 late | First LLM stages | Local granite-small + keywords 28% / 52%; + Haiku query expansion + HyDE 40% / 68%; + Haiku pick 53–57% / 80%. |
| 11-27 night | Test split, frozen | One call 54% / 75%; two calls 59% / 81% (dev picked the wrong one); agent 89% / 96% on 45. |
| 11-27 | Codex review | R1–R6 queue: measurement, lean calls, better excerpts, finalist pass, fresh holdout, real-task value. |
| 11-27 day | Claude tests R2–R5 | Noise floor ±5 points per dev run. Finalist pass +7 points. First holdout built and predeclared. |
| 11-27 | Holdout 1 (Codex ran it) | Haiku finalist 58.7%; Sonnet finalist 65.7%; agent 78.3% on its 60. |
| 11-27/28 | Theory reviews | Claude REVIEW, Codex REVIEW; peer reviews both ways. |
| 11-29 night | Diagnosis → focused excerpts | Dose-response shows hidden evidence. Hold2 confirms: pick top 5 76.0 → 82.3%; best pipeline 70.7 → 74.0%. |
| 11-29/30 | Agent beside the pipeline | Hold3 confirms: 71.2 → 74.7%. Ties the Sonnet agent on its 60 (45 vs 45) at $0.043 vs $0.129. |

## 4. Phase details

### 4.0 Before the research question (2026-11-25/26): product checks that set it up
- **Accuracy confirmation** (`2026-11-accuracy/REPORT.md`) on the old, Claude-written 59-question set:
  - local 49.2% top-1;
  - local + Haiku 86.4%;
  - agent 100%.
  These questions turned out to be easy (code-derived). Kept as a sanity check only.
- **Real-task A/B** (`2026-11-ab/REPORT.md`).
  - *Design:* 20 replayed commits, 80 Sonnet runs, with and without a warm `cs` search tool.
  - *Result:* csearch cut cost by about 3–7% at equal quality. The bar was 25%, so it **failed**.
  - *Why:* Claude Code already reads files in sections, and grep finds the place in a step or two.
- **Other studies** (context, not this research):
  - duplication prevalence in AI-heavy repos (`2026-11-prevalence/`): not worse than human repos;
  - code reuse experiments (`2026-11-reuse/`);
  - usage accounting (`2026-11-usage/`);
  - indexing speed (`2026-11-indexing/`);
  - advisor brainstorm (`2026-11-brainstorm/`).
- **Decision (owner, 2026-11-26):** research mode. Study how far cheap code search can go, with independent
  decisions allowed.

### 4.1 Benchmark v1 (2026-11-26, Claude)
- 702 questions:
  - fresh 308: human commits Aug–Nov 2026, 8 repos (django, pandas, pydantic, scikit-learn, svelte, vite, n8n,
    excalidraw);
  - swe 220: 10 repos;
  - poly 174: 8 JS/TS repos.
  - 23 repos cloned, 5.2 GB.
- The benchmark hash `f6d26df5…` is pinned in `BASELINES.md`.
- Among fresh questions, 19% name the target function (`names_target`, computed from the gold name).
  - Keywords score 47% on those and 17% on the rest.
- Index sizes: vscode 188k unique implementation texts, n8n 153k, material-ui 110k. Embedding all ~750k texts with
  granite-small takes ~2.6 h on the Mac; Qwen3 would take ~15 h, so it was deferred.

### 4.2 Baselines and first-stage retrieval (2026-11-26 night → 11-27)
- Dev, keywords (BM25 + path prior): 20% / 42%.
- **Negative results:**
  - Tiny static embedder (potion-code): 10% alone; fused with keywords it is still below keywords.
  - Call-graph expansion (insert callers/callees): acc@5 fell from 42% to 34–36%.
- **Agent reference** on 45 sampled dev questions: 78% / 87%, $0.087, 12.5 s median.
  - The earlier "agent = 100%" came from easy questions.
- **Codex integrity pass** (LOG 19:03): BM25 pooled IDF across snapshots; `run.py` skipped questions with missing
  picks (220, 214 and 163 of 221 rows). Both fixed.
  - Picks now carry a candidate fingerprint checked at scoring.
  - Corrected keywords 19.0% / 42.5%.
- **granite-small (47M, local):** alone 20% / 43%; with keywords via RRF (w=1), 28% / 52%, cov@100 89%. This is the
  best fully local setup.
- **Query expansion (`qx.py`, Haiku guesses identifiers and a snippet):** 36% / 63%. With the snippet embedded
  (HyDE), 40% / 68%, cov@100 94%. The fresh set gains too (23 → 34% top-1).
- **Negative: index-time AI descriptions** on real requests gave no gain (they had helped "where is X" by 8–15
  points). They cost about $38 for n8n alone. Dropped.
- **Other local models:**
  - SweRankEmbed-Small (137M, run on PACE after owner approval of remote code): better alone, no gain once fused.
    Its gain was confined to SWE-bench.
  - CodeRankEmbed: worse. Dropped.
- **Negative: trained local rerankers** on 2,864 commit requests from 16 non-benchmark repos:
  - MiniLM (Mac): 17% / 36% against no-rerank 28% / 52%.
  - ModernBERT (PACE, 24 min): 25% / 53%.
  - Conclusion: at this data size the "code to change" judgement needs an LLM.

### 4.3 LLM selection stages on dev, and the test split (2026-11-26 late → 11-27)
- **Haiku pick** (5 of the pool's top 30 × 40 lines): 53% / 75%. A Sonnet pick reaches 64% but costs as much as the
  agent.
- **Pool shape:** 50 × 20 lines gives 56% / 80%; 100 × 10 gives 57% / 80%; one call without expansion over
  100 × 10, 54% / 79%.
- **Reasoning first** (`think=1`): 57% / 81%.
- **Lenient judge** (`judge.py`, blind Sonnet judge vs the real diff, 45 questions): agent 78% exact → 96%
  "reasonable start"; pipeline 58% → 82%.
  - Exact grading understates everyone by about 20 points.
  - Kept secondary (Codex: a different criterion).
- **Test split, frozen** (LOG "TEST:" entries):
  - one call 54% / 75%;
  - two calls (expansion + pick 50 × 20) 59% / 81%, p = 0.013 vs one call;
  - agent on 45: 89% / 96%.
  - **Lesson:** dev (221) could not resolve 5 points. The dev-chosen one-call pipeline lost on test.
- **Bug** (Claude): BM25 summed float32 terms in set order, so rankings varied by hash seed (about 1 question in
  481). Fixed with sorted order and a test. The fingerprint check is what caught it.
- **Usage limit:** the agent script had cached limit errors as "found nothing"; those entries were removed and
  guarded against.

### 4.4 Codex review (2026-11-27)
Independent audit of the numbers (reproduced) and a research queue:
- R1: measurement;
- R2: lean CLI;
- R3: query-relevant excerpts;
- R4: finalist pass;
- R5: fresh holdout;
- R6: real-task value.

Reporting corrections were adopted: Wilson intervals, judge as secondary, cost as estimates, task scope, the hash
location, and the dev-peek disclosure.

### 4.5 Claude tests R2–R5 on dev; holdout 1 predeclared (2026-11-27 day)
- **Lean calls:** fixed overhead 21.5k → 1k tokens. Real pick cost −13%; latency unchanged.
- **Noise floor** (the key methodological finding): an identical rerun of the best dev pick scored 54.3% against
  59.3%, agreeing on only 165 of 221 top answers.
  - A single dev run swings about 5 points by sampling.
  - Voting over runs did not help.
- **Focused excerpts (R3)** on dev: 59.7% vs 56.1%, p = 0.19, within noise.
  - *Later explained (11-29):* dev is one-third SWE-bench, where the mechanism is absent.
- **Finalist pass (R4):** after the pick, one more call reads the full code (≤150 lines, ≤8k chars) of the top 5 and
  re-orders them.
  - Haiku: 59.3 → 66.5%. A no-reasoning variant gave 70.1%.
  - Four finalist runs land at 66–70% whatever the base draw, so the finalist absorbs the pick's noise.
  - Sonnet finalist: 75.1%, 91% of the re-order ceiling.
- **Holdout 1 built:** 303 questions from ansible, sqlalchemy, wagtail, streamlit, playwright, nuxt, vitest and react
  (mermaid dropped: merge commits only).
- **Predeclared H0–H5:**
  - H0: keywords;
  - H1: local;
  - H2: two-call pick of 50;
  - H3: two-call pick of 100 with reasoning;
  - H4 (primary): + Haiku finalist;
  - H5: + Sonnet finalist;
  - plus the agent on 60 by hash.

### 4.6 Holdout 1 confirmation (2026-11-27, run by Codex's locked coordinator `confirm_holdout.py`)
| H | Right first | Top 5 | Cost |
|---|---|---|---|
| H0 keywords | 23.8% | 48.5% | $0 |
| H1 local | 27.4% | 54.1% | $0 |
| H2 pick 50 | 49.5% | 71.6% | $0.0053 |
| H3 pick 100 | 51.2% | 71.6% | $0.0063 |
| H4 + Haiku finalist | 58.7% | 71.6% | $0.0075 |
| H5 + Sonnet finalist | 65.7% | 71.6% | $0.0255 |
- Primary: H4 vs H2 +9.2 points (+47/−19, p = 0.0008). H5 vs H4 +6.9 (+25/−4).
- On the agent's 60: agent 78.3%, H5 61.7%.
- New repos are harder than dev for every method.
- **Clean timing** (Claude, `timing.py`, dev, one call at a time): two-call 9.6 s p50; + Sonnet finalist 14.1 s;
  agent 12–13 s.
  - The pipelines are not faster than the agent; their advantage is cost.
- **Loss cascade** (H5, holdout): 199 right; 18 at ranks 2–5; 58 in the pool but dropped by the pick; 28 outside the
  100-pool.

### 4.7 Theory and literature reviews (2026-11-27/28)
- **Owner:** stop trial and error; reason from first principles and the literature.
- **Claude, `2026-11-theory/REVIEW.md`** (with `SOURCES.md`, a verification level per claim, and `analysis.py`):
  - concept location and change localization are different problems;
  - the loss cascade is recall 91% × selection 79% × judgement 92%;
  - the agent's edge is on requests that don't name the target;
  - history is an untried evidence source.
- **Codex, `2026-11-theory-codex/REVIEW.md` + `EVIDENCE.md`:** independent review. Navigation-first product
  hypothesis; task and resource contract first.
- **Claude, `2026-11-theory/PEER_REVIEW.md`:** Codex's numbers replicate. Claude's "selection is limited by
  evidence" claim was confounded (list length 100 vs 5, prompt, reasoning) and was corrected.
  - Combined plan: task contract → no-model diagnostics → one predicted mechanism → new holdout.
- **Codex, `2026-11-theory-codex/PEER_REVIEW.md`:**
  - It disputes any numerical ceiling: an agent's score is achieved performance, not a bound. The pool ceiling is
    275/303 = 90.8%.
  - It disputes that adaptivity is necessary.
  - It recommends a casebook audit, then one mechanism with a stated counterfactual.

### 4.8 Diagnosis → focused excerpts → hold2 (2026-11-29 night, Claude)
Write-up: `2026-11-theory/DIAGNOSIS.md`; labels in `LABELS.md`; scripts `diagnose.py`, `dose.py` and
`sample_misses.py` make no model calls.
- **Dose-response.** "Hidden share" is the idf-weighted share of the request's words present in the gold function's
  full text but not in the pick's 10-line excerpt.
  - On holdout 1 the pick keeps the answer 94% of the time at share 0, falling to 37% at share 0.9–1.
  - The finalist shows no slope on the same questions. That is a within-stage control, answering Codex's confound.
  - It replicates on commit-message requests in dev and test, and is absent on SWE-bench.
- **History** (BugLocator-style similar past commits, recency, frequency; strictly before the snapshot): AUC 0.69–0.77
  for the right file, but fusing it lowered dev accuracy at every weight. Dropped per the stop rule.
- **Nearby code:** pick-dropped answers are mostly in a finalist's file. Pool misses are rarely nearby.
- **Hand labels** (21 misses, one labeller): A more of the same function 7, B another search needed 2, C judgement 3,
  D not answerable from the request 9.
  - Extrapolated: about 15% of questions are unanswerable, so a strict ceiling near 85%.
  - Rough; Codex disputes ceilings of this kind.
  - Benchmark note: 93 of 303 stripped scopes named part of the answer.
- **Predeclared test on the spent holdout 1** (`pick.py focus=1`: signature + best-matching lines, same 10-line
  budget; `focus_weights` idf fixed to snapshot-only, per Codex):
  - pick top 5 71.6 → 76.9% (predicted ~78);
  - hidden-share ≥ 0.6 kept 34 → 52 (predicted 52);
  - + Sonnet finalist 65.7 → 69.3%.
- **Hold2** (300 questions; airflow, zulip, saleor, mitmproxy, tldraw, babel, outline, directus; predeclared before
  the build):
  - **pick top 5 76.0 → 82.3% (+22/−3, p < 0.001; primary CONFIRMED)**;
  - pick top 1 51 → 64%;
  - + Sonnet finalist 70.7 → 74.0% (+20/−10, p = 0.10, inside the predicted +2..+6, as expected not significant).
- Spend about $26. One 5-hour limit, resumed.

### 4.9 Agent beside the pipeline → hold3 (2026-11-29 day → 11-30, Claude)
Owner: "keep pushing… see how far we can realistically push it". LOG section "2026-11-29 (day)".

**Free diagnostics** (`2026-11-theory/remaining.py`, `pool.py`; focused pick + Sonnet finalist on hold and hold2):
- Outcomes: hold pool 28 / select 42 / order 23 / ok 210; hold2 33 / 20 / 25 / 222.
- Right file first is about 81% on both, against 69–74% for the function.
- **A correction to my own claim earlier the same day.** I had said "larger pools add nothing"; that was an artifact.
  RRF scored only each leg's top 100, so ranks past 100 were arbitrary.
  - With a new `run.py depth=` option, coverage at 200 is 92.1% (hold) and 93.7% (hold2), against 90.8% and 89.0%
    at 100.
  - Filling the pool with whole files is worse.
- **Agent cross-table** (the agent's 60 hold questions): the Sonnet agent's +5 net came from pool misses (5 of 7
  right first), not selection or ordering. Most of those answers are outside the top 500 at any depth: it finds them
  by searching.
- Pick #1 = finalist #1 is only a weak confidence signal (76–81% vs 53–57%).

**Predeclared agent tests** (the agent's 60 hold questions):
- **A2, Haiku agent seeded with the pipeline's five:** 37 right (predicted 43–48; FAILED). It lost 7 of the
  pipeline's 42 right answers.
- **A1, Haiku agent unseeded:** 36 right at **$0.0088**, median 15 s. A cheap agent ties the two-call pipeline.
- **A3, Sonnet agent seeded:** 48 vs 47 unseeded, at the same cost (cost prediction FAILED). Dropped.

**Union mechanism U.** Run the Haiku agent alongside expansion + focused pick. The Sonnet finalist reads the pick's
five plus the agent's other citations, mapped to their innermost unit (≤10, about 6 on average), and ranks its best 5.
- *Code:* `finalists.py union= reuse=`, `agent.locate`, `run.apply_pick(rows)`.
- *Free check:* union coverage 53/60 vs 47.
- *Predeclared dev test* (spent hold and hold2; Haiku agent run on all 603):
  - union coverage 86.5% vs 76.9% (hold);
  - **right first 69.3 → 75.9% (+24/−4) and 74.0 → 78.3% (+15/−2)**, both inside predictions;
  - agent's 60: 45 vs the Sonnet agent's 47;
  - Haiku agent alone: 63.0% and 64.0%.
- *UH (Haiku finalist instead):* 64.4%. Dropped: the strong reader is what converts coverage.

**Hold3** (320 questions: mypy, mlflow, prefect, langchain, puppeteer, bokeh, Ghost, payload). Repo list predeclared
before cloning; storybook (merge commits only) and optuna (1 question) were replaced by the predeclared substitutes in
order. Contents never read.

| Method | Right first | Top 5 | Cost/search |
|---|---|---|---|
| Keywords | 18.8% | 39.4% | $0 |
| Local hybrid | 20.6% | 45.0% | $0 |
| Haiku agent | 57.5% | 66.9% | $0.008 |
| Expansion + focused pick | 59.4% | 76.3% | $0.009 |
| + Sonnet finalist (FF) | 71.2% | 76.3% | $0.031 |
| **U: + Haiku agent, Sonnet over both** | **74.7%** | **81.2%** | **$0.043** |

- **Primary U vs FF: +3.4 (+18/−7, p = 0.043), CONFIRMED** (predicted +3..+8, at the bottom).
- Sonnet agent's 60: **45 vs 45**, at $0.043 vs $0.129.
- Cheap agent vs cheap pipeline: tie (p = 0.58).
- Across the agent samples (hold 60 + hold3 60): U 90, Sonnet agent 92.
- Latency: the union waits for the Haiku agent (median 14 s, p95 38 s) plus a 3 s finalist. Slower than the Sonnet
  agent's median.
- Incidents:
  - a 5-hour usage limit (dev) and a network outage (hold3), both resumed from cache;
  - the focused excerpt depended on the hash seed (section 5).
- Spend about $52.

## 5. Measurement integrity log (bugs and corrections, in order)
1. **BM25 statistics pooled across snapshots** (Codex, 11-26). Fixed: snapshot-only statistics, with a regression
   test.
2. **Incomplete pick caches silently scored** (Codex, 11-26). Fixed: refused; candidate fingerprints checked at
   scoring.
3. **BM25 float sums in set order**, varying by hash seed (Claude, 11-27). Fixed: sorted order, with a test across
   6 seeds.
4. **Agent cached usage-limit errors as "found nothing"** (11-27). Fixed: refused and rerun.
5. **Pick retry cost dropped the failed attempt** (Codex R1). Fixed.
6. **`compare.py` silently intersected question sets** (Codex). Fixed: requires identical sets.
7. **`focus_weights` idf over the union of snapshots** (Codex noted 11-27; fixed 11-29, with a test).
8. **Claim "bigger pools add nothing"** was an RRF top-100 artifact (Claude, 11-29). Corrected in LOG; added the
   `depth=` option.
9. **Focused excerpt sums in set order**, varying by hash seed (Claude, 11-30). Found when the hold3 chain resumed
   and re-asked 85 of 320 picks.
   - Harmless for validity: attempt 1 was never scored, and scoring checks candidates, not prompts.
   - Fixed after scoring, with a test across 8 seeds. Existing focus caches come from one seed each.
10. **Operational:**
    - the A/B path-typing artifact (11-26);
    - agent export dirs collided across parallel runs (11-29, now pid-unique);
    - zsh did not word-split repo lists (use bash);
    - the CLI's stdin timed out once under heavy load.

## 6. Negative and null results (kept for the write-up)
- Tiny static embedder; call-graph expansion; index-time descriptions on real requests.
- SweRank and CodeRank as first-stage upgrades.
- Trained local rerankers (MiniLM, ModernBERT).
- Voting over pick runs.
- A Haiku finalist choosing 5 of 10.
- History priors.
- Whole-file pool filling.
- Seeding agents with the pipeline's shortlist (both models).
- A Haiku finalist over the union.
- The dev-chosen one-call pipeline, which lost on test.

## 7. The cost–accuracy frontier so far (right first; fresh-repo holdouts)
| Pipeline | Calls | Hold 1 | Hold 2 | Hold 3 | Cost/search |
|---|---|---|---|---|---|
| Keywords | 0 | 23.8% | 20.0% | 18.8% | $0 |
| Local hybrid | 0 | 27.4% | 25.0% | 20.6% | $0 |
| Haiku agent | agent | 63.0% | 64.0% | 57.5% | ~$0.008 |
| Expansion + focused pick | 2 Haiku | 60.1% | 64.0% | 59.4% | ~$0.009 |
| + Sonnet finalist | + Sonnet | 69.3% | 74.0% | 71.2% | ~$0.031 |
| + Haiku agent, Sonnet over both | + agent | 75.9%* | 78.3%* | 74.7% | ~$0.043 |
| Sonnet agent (60-question samples) | agent | 78.3% | — | 75.0% | ~$0.13–0.14 |

*Development numbers. Hold 1 and hold 2 were spent by then. Hold 3 is the clean confirmation.

## 8. Threats to validity and open questions
- **Grading asymmetry:** agents are scored by cited lines, pipelines by function name.
- **Agent comparisons use 60 questions per set.**
- **Set-to-set spread** is several points: the previous best scores 69.3 / 74.0 / 71.2% on the three holdouts.
- **Commit messages vs real users:** stripped scopes made requests harder; real users may name the component.
  Requests are commit subjects, not user questions.
- **Training data:** recent dates make memorization unlikely but do not prove absence.
- **Costs** are CLI estimates at API prices.
- **Timings** were often recorded under concurrency.
- **The ~85% ceiling** rests on 21 single-labeller labels and is disputed (Codex). The pool ceiling is about 91–95%
  depending on depth.
- **Real-task value** is unproven: the A/B showed 3–7%. Better localization has not been shown to cut whole-task cost.
- **Decision:** the best pipelines need AI calls in the query path, against the v1 rule.

## 9. Pending owner decisions
- **Which task the product targets** (raised by the owner 2026-12-01): "where is X" lookup (the original pitch;
  only an easy 59-question set measures it), change localization (everything since 2026-11-26), or both. See the
  running log, 2026-12-01.
- **Success definition for the 90% target:** exact function (strict, as benchmarked), or "a reasonable place to
  start" (lenient, judged). Feasibility depends on it (running log, 2026-11-30 evening).
- **The AI-in-search question:**
  - keep v1 local-only (instant, free, weak at change localization);
  - allow AI search (~$0.04, ~20 s with a deadline, agent-level accuracy on samples);
  - two tiers or progressive (instant local preview, replaced by the AI answer).
- **Next research step:**
  - lenient re-grading of U (cheap);
  - a fourth fresh set for a deadline / progressive pipeline;
  - a real-task A/B with the new pipeline;
  - write up.

## 10. Where things are
- **Notebook:** `2026-11-research/LOG.md`. **Results:** `2026-11-research/RESULTS.md`, `HOLDOUT.md`,
  `BASELINES.md`. **Plan:** `PLAN.md`.
- **Pipeline code** (`2026-11-research/`):
  - `build.py`: benchmarks and holdouts;
  - `index.py` and `embed.py`: units and vectors;
  - `qx.py`: expansion;
  - `run.py`: ranking and scoring;
  - `pick.py`: the Haiku pick and focus;
  - `finalists.py`: finalist and union;
  - `agent.py`: agents, seeding, locate;
  - `compare.py`: paired tests;
  - `timing.py`;
  - `confirm_holdout.py`.
- **Theory and diagnostics** (`2026-11-theory/`): `REVIEW.md`, `SOURCES.md`, `PEER_REVIEW.md`, `DIAGNOSIS.md`,
  `LABELS.md`, `analysis.py`, `diagnose.py`, `dose.py`, `sample_misses.py`, `remaining.py`, `pool.py`. Codex's
  reviews are in `2026-11-theory-codex/`.
- **Caches and runs:** `2026-11-research/.work/` (local only, not committed): `cache/pick.*.json`,
  `cache/agent.*.json`, `runs/*.json`, `diag/`, logs.
- **Integrity tests:** `tests/test_research_integrity.py`.
- **Relay:** `HANDOFF.md` (live status) and `DEVLOG.md` (session log).

---

## Running log (append below; newest last)

### 2026-11-30: record created
- Created this file at the owner's request ("write up as you go… record the processes in details so we can
  reconstruct a final writeup in the end"). Sections 1–10 were reconstructed from LOG.md, RESULTS.md, HOLDOUT.md,
  the theory and review files, and the A/B and accuracy reports.
- From now on, each step gets an entry here as well as in LOG.md.

### 2026-11-30 (evening): feasibility of the owner's routed design (no model calls)
- **Owner's ambition:**
  - easy / high-confidence requests go to offline search, which must then be right first at least 90% of the time;
  - hard ones go to an agent (when online), also at least 90%;
  - latency capped at about 20 s.
  The owner asked which parts are infeasible.
- **Method:**
  - `2026-11-theory/route.py` scores offline confidence rules that use only what offline search sees: agreement of
    the keyword and embedding legs on #1; the request containing #1's name or a code identifier equal to it; the
    file name in the request.
  - It runs on dev, test, hold, hold2 and hold3 and reports coverage, precision and the Wilson lower bound.
  - A deadline simulation for U uses recorded wall times: if the Haiku agent is not done by D seconds (or by the end
    of the pick path), the finalist reads the pick's five only.
- **Offline result:**
  - no rule reaches 90% anywhere;
  - the best slices are 53–82% precision on 3–9% of requests (lower bounds 32–52%);
  - with top-5 success, 75–100% on tiny slices;
  - local top-1 overall is 21–28%.
  - Interpretation: for *change* requests, lexical certainty ("the request names this function") does not certify
    where the edit goes.
- **Latency result:**
  - an agent deadline of 16 s keeps 73.9 / 76.7 / 74.1% right first (no deadline: 75.9 / 78.3 / 74.7%);
  - median total about 18–19 s; p95 20–26 s (hold, hold2);
  - the Haiku agent's own p95 is 38–81 s, so the deadline is what bounds the tail;
  - all of these times were recorded under concurrency.
- **Verdicts given to the owner:**
  - offline ≥ 90% as a routing guarantee: not achievable with current signals;
  - strict ≥ 90% on hard requests: unsupported, since every method tops out at ~75–78%, the agent included;
  - 20 s: achievable with a deadline (~1–2 points);
  - 90% plausible under lenient grading (judge: agent 96%, older pipelines 82–87%), not yet measured for U.
- **Multi-agent readiness:**
  - AGENTS.md now points every agent to this record;
  - HANDOFF Live is restructured to the relay fields;
  - the chain scripts are moved into `2026-11-research/chains/`;
  - noted that experiment model calls share the owner's Claude usage limit whichever agent runs them.

### 2026-12-01: the owner questions the task framing (no runs)
- **Owner's question:** "I thought we're working on finding the function itself, not what to change? Is the latter
  more valuable?"
- **Facts given:**
  - Since 2026-11-26 every benchmark measures change localization (request → function the real change edited);
    PLAN.md states it, but the shift away from the "where is X" product pitch was never flagged to the owner in plain
    terms. Reason for it: the only lookup set was 59 questions Claude wrote by reading the code (easy, reused,
    biased), while commits and SWE-bench give hundreds of independent answers on fresh repos.
  - Lookup numbers (old set only): local 49%, + Haiku 86%, agent 100%. Change numbers: local 21–28%, best
    pipeline ~75%, agent ~75–78%.
- **View given:** lookup is the everyday human need and the easier target for 90%; change localization is where
  agents still miss and where the earlier A/B found little value from lookup (3–7%), so it is the harder, more
  differentiated research problem. No honest lookup benchmark exists yet, so 90% offline for lookup is unmeasured.
- **Open decision** added to section 9.

### 2026-12-01: lookup benchmark construction (in progress; no model calls)
- **Owner decision:** build an honest "where is X" set from public GitHub threads with maintainer-linked answers,
  double-check every answer, Claude may label; target a fast, cheap, preferably offline pipeline close to 100% on
  lookup. Change localization deferred (still wanted as a csearch feature).
- **Why this source:** the only previous lookup set was 59 questions Claude wrote from the code (easy, reused). Real
  askers' questions with a maintainer pointing at the code give independent wording and an expert answer.
- **Mining** (`2026-12-lookup/mine.py`, GitHub API): ~80 large Python/JS/TS repos; threads from 2024-06-01 whose
  comments contain a link into the repo's own source. 8,480 such threads. ~95% are bug reports or feature requests
  (they belong to the change task), so a question filter (question-shaped title, question/usage label, or Q&A
  discussion) runs before comments are read: 695 candidates with a maintainer-ish link (OWNER/MEMBER/COLLABORATOR/
  CONTRIBUTOR, not the asker, not a bot) to a line of a .py/.js/.ts file. Search failed (HTTP 422) for react,
  docusaurus, prisma: skipped.
- **Resolution** (`resolve.py`): permalink commit, or the branch's last first-parent commit before the comment; line
  -> innermost non-module chunk of the product chunker. Bug found and fixed before any scoring: with split
  oversized pieces, "smallest span" could pick a class piece over the method piece; now functions/methods win, then
  span (LOG 2026-12-01 integrity note; the same rule in `build.py gold_units` is an open item for the spent change
  sets).
- **Two-pass review by Claude** (rules fixed in LOG before reading any answer):
  - pass q, question only: keep lookup questions (where/how existing code does X, what this code does, why it
    behaves so); drop bug reports, feature requests, how-to/config questions, questions about other projects. Query
    = title verbatim, or a short rewrite from the asker's own words when the title does not stand alone (flagged
    `rewritten`). About 1 in 6 candidates kept.
  - pass a, answer + code: a link is gold only if its code does what the question asks; workarounds, examples,
    tangents, places-to-change, links spanning several methods, and non-indexed files (Cython) are dropped. About 85%
    of kept questions keep at least one gold unit.
- **Build rules** (`resolve.py bench`): snapshot = first gold link's commit; other gold links count only if the same
  unit exists there; issue-template tags ("[Usage]:") stripped from verbatim titles; split by repo hash, 40% `ldev`
  / 60% `ltest`; at most 15 questions per repo (trl alone has 30+ kept), chosen by stable hash.
- **Threat noted:** the reviewer is Claude and later pipelines use Claude models; reviewing only rejects mismatched
  links (it never writes gold), which limits but does not remove the bias.

### 2026-12-01: lookup set v1 and first baselines (dev only)
- **Expansion before scoring:** the first build (78 questions, 20 in dev) was too small, so mining was widened before
  any score: 86 more repos and threads back to 2023-01 (older snapshots fetched at depth 1). 1,831 candidates, 242
  kept in pass q, verified gold for ~200, cap 15/repo -> **177 questions, 69 repos, 88 `ldev` / 89 `ltest`**
  (balanced repo-level split; 160 verbatim titles, 17 rewritten). Non-English titles dropped; duplicates kept once.
- **Offline baselines (`ldev`, acc@1 / acc@5):** keywords 20 / 43; small-model embeddings 22 / 41; hybrid 26 / 48
  (cov@100 82%, file@1 50%). Below the predicted 30–45%. Only 18% of questions contain the gold function's name.
  Real lookup questions are about as hard for local search as change requests.
- **One Haiku call (expansion + HyDE + hybrid, A1):** 39 / 73, cov@100 90%. Lookup prompts were added for expansion
  and the agent (set "lookup" only); pick/finalist prompts unchanged.

### 2026-12-01: lookup AI pipelines and pooled judgments (dev only)
- **Strict acc@1 on `ldev` (88):** offline hybrid 26; + Haiku expansion 39; + Haiku pick 55; Sonnet finalist 59
  (lookup-worded); union U 59; Haiku agent 51 ($0.007, 10 s median). acc@5 ~83–86% for the AI pipelines.
- **Predeclaration error, corrected:** the finalist prompt is change-worded ("which would have to be edited"); on one
  question the model answered that nothing needs editing and returned no ranking. Lookup-worded finalist added; both
  wordings reported (U: 59 either way).
- **Pooled judgments:** strict misses were often equally good answers (the function that actually adds the slash,
  the speaker-selection method itself, sync/async twins). Rule fixed in LOG before judging; 136 top-1s judged blind.
  Pooled acc@1: offline hybrid 47 (40 without class-level acceptances), one Haiku call 68 (60), + pick 81 (78),
  Sonnet finalist 84 (82), union 85 (83–84), Haiku agent 76 (73).
- **Where this leaves the owner's targets:** with AI in the loop, ~80–85% of real lookup questions get an acceptable
  first result (still short of "close to 100%"); offline is ~40–47%. Nothing scored on `ltest` yet.

### 2026-12-01: offline re-ranker (negative) and what the best AI pipeline still misses (dev only)
- **Local LLM re-ranker** (Qwen3-Reranker-0.6B over the offline top 50, predeclared): 24% strict vs 26% without,
  48 s median per search on the M5. Dropped; matches the earlier finding that small re-rankers cannot make the
  judgement.
- **U's 13 pooled misses on `ldev`:** 6 were answered acceptably by another configuration (selection error; an oracle
  over configurations reaches ~92%); 7 by none, mostly questions whose title omits the context the body gives
  (which model, integration or engine version), so a title-only search cannot be sure. Reading: with AI, ~85% now
  and ~90% is the realistic ceiling on title-only queries; offline is ~40–47%.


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

### 2026-12-05: held-out lookup confirmation on `ltest` (predeclared, scored once)
- **Context:** Codex audited the lookup work first (2026-12-04/05): fixed a reranker efficiency bug, an agent
  citation-mapping bug and repo hooks; re-judged 24 pooled labels (19 agree, 3 disagree, 2 uncertain); flagged that
  12-line previews hid evidence and that the "~90% ceiling" claim was too strong. Owner then chose to lock in
  held-out numbers before further work.
- **Method:** frozen dev configurations on 89 unseen questions from 42 repos; judging procedure tightened before
  any card existed (30-line previews, full source before rejecting a truncated unit, "uncertain" kept separate and
  counted as wrong). Configs, predictions and rules: LOG.md 2026-12-05 predeclaration.
- **Results (acc@1, strict / acceptable with 95% range / upper bound if uncertain counts):** offline hybrid
  17 / 22 (15–32) / 29; one Haiku call 26 / 47 / 54; cheap AI (expansion + Haiku pick, ~$0.009, ~11 s) 42 / 61
  (50–70) / 78; Haiku agent 39 / 62 / 79; best AI (U, ~$0.04, ~14 s median) 49 / 74 (64–82) / 90. U beats cheap AI
  +15/−3 (p = 0.008); cheap AI beats offline +37/−3.
- **What it means:** below every dev-based prediction except U strict. Judge-free strict numbers dropped ~10 points
  from dev, so the test half is harder or dev was favourable. Ambiguous titles are a large share: whether "the same
  mechanism on the other side" counts moves AI results by ~16 points. With AI, about three in four real questions
  get an acceptable first answer (up to nine in ten under the generous reading); offline about one in four or five.
  Near-100% first answers are not supported by this evidence on title-only questions.
- **Files:** `2026-12-lookup/{pooled.jsonl,ltest_judging_notes.md,ltest_candidates_blind.jsonl}`,
  `chains/ltest_chain.sh`, `pool.py score|paired ltest`. Spend $3.70. `ltest` is spent; option 2/3 work needs a
  fresh lookup set for confirmation.

### 2026-12-06: the asker's full question as the query (C1, dev only)
- **Why:** on ltest, 14 of the best pipeline's 89 answers were the right mechanism on the wrong side of an ambiguous
  title. An agent calling csearch has the user's whole message, so test title + question body (links removed).
- **Result (dev, 88 questions):** exact-function acc@1 unchanged (best AI 58% vs 59%; predicted 64–76%: missed).
  Acceptable first answers rose for the AI pipelines: best AI 93% vs 85% as recorded, or vs 87.5% after re-judging the
  title-only rejections with the same stricter procedure (+7/−2, p = 0.18). Offline hybrid did not gain (43% vs 47%).
- **Meaning:** context helps the search land in the right component, not on the maintainer's exact function. It is a
  promising operating point for agent use (~93% on dev), unconfirmed. To be tested on the fresh set in both variants.
- **Also:** fresh-set mining started (150 new repos; rules in LOG 2026-12-06). Files: `context.py`,
  `chains/ldevc_chain.sh`, `ldevc_judging_notes.md`, `pooled_ldev_rejudge_2026-12-06.jsonl`.

### 2026-12-06/07: fully offline AI with a local open model (O3a/O3b, dev only)
- **Why:** option 3 (push offline). Replace Haiku with Qwen3.5-9B (4-bit, MLX, on the laptop) in the two AI roles:
  question expansion, then picking the best answer from the top 30.
- **Result (dev, 88 questions):** expansion alone made the first answer worse (exact 20.5% vs 26.1% for the plain
  offline hybrid) but the top-5 much better (61% vs 48%). Adding the local pick: exact 27.3%, acceptable 52.3% vs
  46.6% (+18/−13, p = 0.47). About 24 s per search (16 s expansion, 8 s pick).
- **Meaning:** a 9B model on a 24 GB laptop is a decent candidate generator but a poor judge of the best answer.
  Fully offline stays near half acceptable; Haiku-based pipelines are at ~80% on the same questions. Not worth
  confirming on the fresh set unless a better local recipe appears.

### 2026-12-07: old change-request labels and split class pieces (closing an open item)
- At most 37 of 1,625 change questions (2.3%) could have a class recorded where the edited method was meant; earlier
  change-set numbers move by at most ~2 points. No labels changed. Script `2026-12-lookup/split_bound.py`.

### 2026-12-07: fresh held-out confirmation (86 questions, 41 new repos, predeclared, scored once)
- **What ran:** the same five pipelines as on ltest, each twice: with the question title only, and with the asker's
  full message (title + body, links removed). One blind judging pass over all 295 distinct answers.
- **Title only:** acceptable first answer: offline 27%, cheap AI (A2) 57%, Haiku agent 56%, best AI (U) 65%.
  Exact maintainer function 16 / 44 / 43 / 50%. Matches ltest (U 74%), not dev (85%). The best AI's lead over the
  cheap AI (+8 points) is not significant here (p = 0.12); it was on ltest.
- **Full message:** offline 37%, cheap AI 71%, agent 72%, best AI **83% (73–89)**; exact function 23 / 56 / 56 /
  62%. Full message vs title for the best AI: +17 / −2 questions (p = 0.0007). Every pipeline gains, offline too.
  Upper bound if "uncertain" answers count: 93%.
- **Meaning:** what the search is given matters more than which model picks. With the user's whole message (which
  an agent calling csearch has), the best pipeline gives an acceptable first answer about 5 times in 6 on unseen
  repos, at ~$0.04 and ~10–15 s per search. Title-only questions cap near two in three. Offline improves too but
  stays near one in three.
- **Caveats:** one judge (Claude, blinded); the "uncertain" rule moves numbers by up to 20 points; 40% of the fresh
  questions were lightly rewritten into the asker's question; one repo (ultralytics) has 15 of 86 questions.
- **Files:** LOG 2026-12-07 entries; `2026-12-lookup/{fresh_judging_notes.md,fresh_candidates_blind.jsonl}`;
  `chains/fresh_chain.sh`. Spend $7.44. The fresh set is spent.

### 2026-12-08: product follow-through and D1 (offline search, AI only picks; dev only)
- **Product:** with the owner's sign-off, the plan of record (AGENTS.md T17) now says the agent skill passes the
  user's whole request to csearch, not a shortened query. The shipped CLI handles a long pasted message with code
  and odd characters (test added).
- **D1 (running):** the project rule forbids AI calls inside csearch's search step. D1 measures how much of the AI
  gain remains if csearch stays fully offline and an AI (standing in for the calling agent) only picks from its
  top 100. Predeclared in LOG 2026-12-08, dev sets only, so the numbers will be exploratory.
- **D1 result (dev, 88 questions per variant; exploratory):** with the full question, csearch fully offline plus an
  AI that only picks from its top 100 gives 92% acceptable first answers vs 93% for the best pipeline that also uses
  AI inside the search step (+2/−3, p = 1); exact function 58% vs 58%. Title only: 84% vs 85%. Cost is the same
  (~$0.044 per search); the gain is that it fits the project rule (no AI inside csearch). Open: the shipped engine
  uses a different embedding model (jina) and no path prior; how well its top 100 covers the answer is unmeasured.

### 2026-12-08/09: D2, the shipped offline engine (dev, 69 questions; laptop-throttled)
- **Why:** every research run used granite-small + a file-path weighting; csearch ships the jina model without it.
- **Result:** the right answer is in the shipped engine's top 100 almost as often (88% vs 93% with the full
  question; 84% vs 84% with the title), so an AI picking from csearch's results is not held back much. But as a
  plain offline search, the shipped model puts the right function first less often: 19% vs 29–30% (title: 7 wins,
  0 losses for the research setup).
- **Process note:** the first embedding run used the shipped settings as-is (full precision, 8k-token window, all
  questions) and overloaded the owner's laptop; rerun in small throttled parts. The three largest repos were skipped.

### 2026-12-09: D3, switching csearch's default search setup (dev, 44 questions + the G1 suite)
- **What changed (working tree, uncommitted, needs the owner's yes):**
  - The research keyword index: every code word with its counts, plus path and name, compound words split, light
    stemming. Old indexes upgrade in place.
  - The file-path weighting: tests, docs and examples ranked lower.
  - Default embedding model: granite-small instead of jina.
- **Diagnosis first:** through csearch's own code, the new model alone scored far below the research setup (6/44
  first answers right vs 13/44). The gap was csearch's keyword index (no word counts, no path, no stemming), not
  the fusion.
- **Result, old product vs proposed (product code, 44 questions):** first answer right 9% → 30% (title) and
  18% → 39% (full question), both +11/−2, p = 0.022. Answer in the top 5: 25% → 45% and 32% → 57%.
  - csearch's own eval suite (52 queries): top 1 17% → 38%; top 5 48% → 64%.
  - The predeclared rule says switch.
- **What does the work:** the keyword index and the path weighting.
  - With both in place, the model is a wash: 13 vs 12 and 17 vs 15 first answers; top 5 20 vs 23 and 25 vs 25.
  - The suite's G1 gate passes with the old model and fails with granite, by one of 14 'vocabulary gap' queries.
  - Granite's case is cost: it indexes about 3x faster, answers queries 2–3x faster (36 vs 101 ms median),
    downloads 94 vs 310 MB and needs no remote code.
- **D2 finished on all 88 questions:** the shipped model's top 100 still holds the answer almost as often (84% vs
  89% with the full question; 82% vs 82% by title). Its first answer is right 20% of the time vs 26–28%. That gap
  is not significant on 88, and on the three big repos the old model did slightly better.
- **Open:** the owner's decision.

### 2026-12-19: owner sign-off on D3; program R90 starts
- **Product:** the owner accepted the recommendation; D3's product change is committed on the branch (`b8924e0`),
  the research work separately (`1e3d9bc`). Not pushed.
- **New target (owner):** 90%+ accuracy, under 10 s, cheaper than "Claude grep", or a factual proof that one of them
  is impossible. Definitions fixed in LOG 2026-12-19 before any run:
  - The task is lookup with the asker's whole message.
  - Accuracy means acceptable first answers on a new held-out set.
  - Speed is the median wall time per search, one search at a time.
  - Cost is compared with Claude Code answering by itself with Read/Grep/Glob.
- **Phase 1–2 (dev, running):**
  - Claude-grep references: Sonnet 5.5 agent (E1) and Haiku 5.5 agent (E1h).
  - Two fast pipelines with no agent: offline top 100 → Haiku pick → Sonnet finalist, at default effort (F1) and
    at low effort (F2).
  - Predictions and the decision rule are in LOG.
- **Model versions:** the CLI aliases now resolve to Haiku 5.5 and Sonnet 5.5. Earlier runs did not record versions,
  so R90 runs everything fresh under full model ids.

### 2026-12-21/23: R90 phases 1–3 (dev and the spent fresh set), held-out set 3 built
- **Dev (ldevc, 88 questions):**

  | | Acceptable first answer | Median time | Cost per search |
  |---|---|---|---|
  | Claude grep, Sonnet 5.5 (E1) | 88.6% | 8.6 s | $0.112 |
  | Claude grep, Haiku 5.5 (E1h) | 85.2% | 11.5 s | $0.005 |
  | F2: offline top 100 → Haiku pick → Sonnet finalist, low effort | 89.8% | 7.7 s | $0.025 |

  F2 met the predeclared rule for confirmation. Variants that changed nothing: the finalist reasoning first or
  seeing 8 candidates (G1/G2), a stricter "what counts as the answer" prompt (H1), adding the expanded search's
  top 3 to the finalist (F3, +1 question per set, below its bar).
- **Spent fresh set (lfreshc, 86, used as development data):** F2 75.6%, E1 75.6% (paired +6/−6). Most misses are
  judged "uncertain" neighbours (the asker's named function, a caller); counting those, F2 is 90.7% and E1 95.3%.
  The pick's five hold an acceptable answer on 77 of 86; the finalist turns 65 of those into a right first answer,
  so choosing between close neighbours is the bottleneck, not finding them. A time-capped agent finishes within
  7 s on only 2–20% of questions, so an agent cannot join the under-10-s path.
- **Held-out set 3 (`lheld`/`lheldc`):** rules fixed before mining (240 new repos, LOG 2026-12-21); 804 threads
  reviewed, 85 kept as questions, 62 survived the code check (32 repos). Frozen before any system ran. The
  predeclared confirmation (F2, E1, E1h; one blind pooled judging pass) is running.

### 2026-12-24 — Codex peer review started
Verified the held-out chain is active independently of the relay. Restored the Live status after the relay read
an old DONE entry. Review uses metadata on the live split and existing evidence from completed sets. No new
held-out scoring or judgments are part of this review.

Codex verified 62 distinct held-out questions from 32 repositories, with no repository or thread overlap against
the prior benchmark files. Both historic label files retain their committed prefixes. The completed full-message
development and fresh results replay from saved outputs. A later citation can receive first-result credit after
an unmappable citation. A forced rebuild failure also loses the previous index in a disposable test repository.
Keyless and invalid-key suites with the real model each passed 110 tests. CI lint and smoke report match.

The isolated 52-query local run reproduced `evals/REPORT_G1.md` byte for byte, including the failure on
vocabulary gaps. On the completed development and fresh splits, treating an unmapped first citation as
a miss would remove one Sonnet success on each set. This checks sensitivity only. The frozen results stand.
The research fusion code awarded rank credit to zero lexical matches in a three-row synthetic probe. Neither
completed full-message split used zero-score lexical padding at depth 100 (minimum positive matches 137 and
145 respectively). Logged corrective work in TICKETS. Held-out F2 stages finished, reference runs still active.

Review complete. [Evidence, conclusions and a read-only check for the judge](2026-12-lookup/PEER_REVIEW_2026-12-24.md).
Both F2 stages and the Haiku reference finished. The check caught missing Sonnet answers while its run
was still active. Leave the one blind pass to the designated judge. Preserve the predeclared comparison,
report the timing assumption separately from end-to-end latency and avoid treating ambiguity as a proven
accuracy ceiling. The product and research candidate lists differ. Compare coverage on spent data first.

Timing diagnostic on a clean, 13-chunk fixture, cached Granite, shared laptop, lower process priority.
Three fresh CLI queries had a 2.59 s median. A separate engine process took 2.31 s for its first query
and 14.4 ms median for the next ten. The 0.5 s assumption needs validation in the actual launch mode.
The same check found a tied module ahead of the target function in the real CLI. The unit tests inject
a predictable embedder for this case. No production changes made during review.

At 01:07 EET the chain logged HELD_CHAIN_DONE. The read-only check passed for the three ranking files
and both reference caches. All 62 question IDs were present and review-start hashes still matched.
Blind acceptability judgments remained pending at that checkpoint.

### 2026-12-24: R90 confirmation on held-out set 3 (62 questions, predeclared, scored once)

| | Acceptable first answer | Median time | Cost per search |
|---|---|---|---|
| F2 fast pipeline (no agent) | **77.4%** (95% CI 66–86%; 91.9% counting defensible neighbours) | **8.6 s** | **$0.030** |
| Claude grep, Sonnet 5.5 | 69.4% (91.9%) | 12 s | $0.061 |
| Claude grep, Haiku 5.5 | 71.0% (88.7%) | 14 s | $0.005 |

- **Speed and cost targets met**: under 10 s, half the cost of Sonnet grep, and more accurate than both grep
  agents (not significant on 62: +9/−4 vs Sonnet).
- **Accuracy target not met**: 77% strict. The best of the three systems per question would reach only 85.5%.
- **No hard limit shown yet** (predeclared rule): 6 of 14 misses are question/label ambiguity (9.7%, below the
  10% bar; implied ceiling 95%); 5 are selection errors with the right code in the five candidates; 3 are search
  misses. A perfect chooser over the pick's five would reach about 92%.
- **Dev numbers overstated accuracy** (89.8% dev vs 75.6% and 77.4% on the two unseen sets). All sets are spent.
- **After the confirmation (spent sets, development data):** the same Sonnet chooser at high effort (P1) and a
  chooser told how its candidates call or contain each other (G3) do not help (113 vs 113 of 148; G3 −7 over three
  sets). The search side has little left to give: call-graph neighbours of the top candidates would reach an
  acceptable answer for 1 of 44 misses.
- **Opus as the chooser (owner-approved probe):** 79.0% vs 77.4% on held-out set 3, 76.7% vs 75.6% on the fresh
  set, 86.4% vs 89.8% on dev. Not a real gain. When two choosers disagree, each is right about half the time.
  Every system built so far, picked perfectly per question, would reach 90–92%; no actual chooser comes close.
  Conclusion: a stronger model does not close the gap; the remaining misses sit between the maintainer's spot and
  an equally plausible neighbour.

### 2026-12-24 (later): R90b — the target restated as "the right code is among the five results"

Owner: "keep pushing until we met a hard limit/or you can prove we've reached one. you may also adjust the
goals/criterias/product direction as you see fit". Decision (LOG "R90b"): csearch returns five ranked locations, so
the primary accuracy measure is **strict success@5** (an acceptable location among the five), the measure the
original plan named (recall@5). Exact first answer, lenient first answer and right-file are always reported too.

| F2 on both unseen sets (148 questions, judged blind) | Fresh (86) | Held-out 3 (62) | Pooled |
|---|---|---|---|
| Right code among the five (success@5) | 89.5% | 91.9% | **90.5%** (134) |
| Among the first three | 83.7% | 88.7% | 85.8% |
| Exact first answer | 75.6% | 77.4% | 76.4% |
| Right file first | 82.6% | 87.1% | |

- **Why exact first answer at 90% is out of reach for this design:** the chooser only sees its five candidates,
  which hold an acceptable answer on 134 of 148 questions. 90% exact needs 133 of those 134 right. Every chooser
  tried (Sonnet low, Sonnet high, Opus) gets 113–115. This is a limit of the tested design and models, not a proof
  about all systems.
- **F4** (expansion's top five added for the final chooser): success@5 134 = F2. Dropped.
- **F5** (the AI picker reads the expanded search's top 100 instead of the plain one): success@5 136 (+2; bar +4),
  exact 114 (+1), and the expansion would push the product path to ~10–12 s. Dropped. The best of F2 and F5 per
  question would reach 140 (94.6%): the room left is in choosing, not finding.
- **Plain search, deeper:** the right code is in the top 100 for 133 of 148, top 200 for 140, top 400 for 145 (label
  ranks).
- **Product speed fix:** a cached model no longer checks Hugging Face on every query; a cold `csearch query` takes
  2.6 s instead of 4.4–6.3 s with identical results.
- **`csearch ask` (new, opt-in, outside the core):** csearch's own top 100 → Haiku picks five → Sonnet orders them;
  falls back to plain results without Claude. Product-path timing on held-out set 3 (first 32 questions, one cold
  CLI process each): median 7.4 s, p90 8.3 s, no fallbacks. Accuracy run still going.

### 2026-12-24 (evening): the shipped `csearch ask` trails its research version, and why

`csearch ask` was run end to end on both unseen sets (148 questions, one fresh process per question, judged blind):

| | Right code among the five | Exact first answer | Median time |
|---|---|---|---|
| Research version (F2) | 134/148 (90.5%) | 113 (76.4%) | 8.6 s |
| Shipped `csearch ask` (K1) | 125/148 (84.5%) | 107 (72.3%) | 7.6 s (p90 8.9 s), no fallbacks |

Diagnosis on a question the product lost: both indexes hold the same 19,409 code units and rank the right method
alike by keywords (2214 vs 2061), but the meaning-based search puts it 5th in research and 270th in the product. The
research version embeds each unit as `path :: qualified name` followed by its code; the product embedded only the
code. For a four-line method like `DisableableElement.is_ignoring_events`, the path and class name are most of what
the model can match. Two smaller gaps: after dropping file-level chunks and repeated pieces, the product handed its
picker about 72 candidates instead of 100, and it chose excerpt lines by word rarity among the candidates only.
All three are now changed in the product (uncommitted; tests pass), and the rerun (K2) is in progress with its pass
bar written down first (LOG "R90c K2 predeclaration").

### 2026-12-24 (night): F6 dropped; held-out set 4 frozen

- F6, the research pipeline with the AI picker reading the top 200 instead of 100, finds the right code among its
  five on 136 of 148 unseen questions (F2: 134) but gets the exact first answer right less often (109 vs 113). It
  missed the bar set beforehand (138 and 112) and is not used.
- A fourth unseen set is built from 46 repos no system has seen: 131 questions whose maintainer answer links code
  that, checked against the repo at that date, does what the question asks. What will be run on it and how the
  results will be read is written in the research log before any run. It will measure `csearch ask` itself, next
  to Claude Code grepping by itself (Sonnet and Haiku) and the research pipeline.

### 2026-12-25: held-out set 4 scored — `csearch ask` is as accurate as Claude grep at a fifth of the cost, but not at 90%

131 new questions from 46 repos no system had seen, judged blind in one pooled pass ("right" = the code a maintainer
would link; defensible neighbours count as wrong):

| | Right code among the five | Exact first answer | Median time | Cost per search |
|---|---|---|---|---|
| `csearch ask` (shipped form) | 110 (84.0%) | 83 (63.4%) | 7.8 s | ~$0.026 |
| Claude Code grep, Sonnet | 111 (84.7%) | 88 (67.2%) | 9 s | $0.119 |
| Research pipeline | 109 (83.2%) | 86 (65.6%) | — | $0.026 |
| Claude Code grep, Haiku | 104 (79.4%) | 72 (55.0%) | 12 s | $0.007 |

- The 90% target (118 of 131) is missed; speed and cost are met.
- Counting defensible neighbours, `csearch ask` reaches 96.2%, the same as Sonnet grep.
- Some system has the right code among its five on 125 of 131 (95.4%). Of the 6 no system gets, 4 are label
  problems (two equally valid places, or an answer that depends on a screenshot), so labels cap any system near 97%.
  90% is not shown to be impossible.
- `ask`'s 100 candidates contain the right code on 123 questions; its five on 110. The loss is the cheap model's
  choice of five, not the search. That is the next thing to fix ("P10": the cheap model keeps ten, the stronger one
  chooses five), with a fifth unseen set being mined to confirm whatever passes.
- `ask` is strongest on "where/what" questions (96%) and weakest on "why" questions (69%; Sonnet grep 84%).

### 2026-12-25 (evening): held-out set 5 — the new `csearch ask` beats Claude grep, is fast and cheap, but stops at 86%

What changed in the product: `csearch ask` now runs a small, locked-down Claude Code search agent (Sonnet, read-only
tools, no user settings) next to its own search and AI pick, and merges the two lists by vote. On the four spent
sets this combination reached 91.0% (254 of 279), so it was tested on a fifth unseen set built for it: 73 questions
from 36 repos, rules and pass marks written down before any system ran.

| | Right code among the five | Exact first answer | Median time | Cost per search |
|---|---|---|---|---|
| `csearch ask` (new) | 63 (86.3%, 95% range 77-92%) | 45 (61.6%) | 9.0 s | $0.048 |
| Claude Code grep, Sonnet | 61 (83.6%) | 41 (56.2%) | 8 s | $0.109 |

- Speed (under 10 s) and cost (cheaper than Claude grep, here by 2.3x) are met on unseen data.
- Accuracy is not: 86.3% against 90%. The 4-point gap between the spent sets (91%) and fresh data repeats what set 4
  showed; tuned numbers overstate fresh accuracy by about that much.
- Of the 10 misses, 5 have a doubtful expected answer (the system returned a place at least as good), 3 returned
  the class or function directly around the expected one, and 2 are real misses. Every miss returned a defensible
  neighbour. Counting the 3 near-misses, 90.4%.
- Claude grep has the same profile (83.6% strict, every miss a defensible neighbour). Neither the product nor the
  reference gets past the high 80s on strict scoring of unseen questions.

### 2026-12-25 — Codex independent offline lookup

Separate worktree from da3c894. Test whether one query with the pinned model can bypass the cost of
importing Torch and Transformers. Target a sub-500 ms median fresh CLI on an indexed small repo with
matching top-five rankings, lower memory, no new downloads or paid calls. Check the reference vectors,
the local labeled suites and the fixture. No access to live set 4 for tuning or evaluation.

The key distinction is launch cost versus embedding work. The baseline starts the full framework to
answer one short question. The branch checks the exact tokenizer and weight digests and uses a short
single-sequence ModernBERT forward pass with CLS pooling, local and global attention, and a gated
feedforward layer. Only one matrix is expanded from bfloat16 at a time. Missing files, mismatched
bytes, unsupported models and long queries stay on the reference path. No extra packages or downloads.

Six initial paired CLI launches on the 13-chunk fixture had a median of 2.843 s before and 0.280 s after.
The first real-repo run returned identical complete JSON on 52/52 questions against a resident reference.
A separate in-process comparison at depth 150 also matched on all 52, without invoking Claude.
Before the final test I chose to alternate the two fresh CLI processes within each question to control
for system load. Run with a separate copy of the original source from da3c894 and the same uv environment.

Before changing the engine I regenerated the labeled report with the committed da3c894 source. The tracked
report predates path-name-v1. The actual hybrid top-five counts are 32/52 overall and 1/14 on vocabulary
gaps. Committed that generated output separately in b09f1f1 to avoid attributing the change to acceleration.
The smoke report was current. Flask d73fa1c and Requests 611c616. No change to questions or criteria.

Final paired result on this Apple Silicon laptop, cached model, prebuilt copies, alternating order, 52
distinct questions. Both fresh CLIs and the loaded reference returned identical JSON on every question.
Wall median 2.801 → 0.306 s (9.15×), p90 3.368 → 0.385 s. Median of per-process peak RSS measured with
`/usr/bin/time -l` was 748.4 → 220.7 MiB. All new calls finished under 0.5 s. Maximum component difference
was 4.77e-6. Timings include process start through exit. The laptop was shared. This says nothing about
index speed, AI call latency or other CPUs. Near ties can still move outside the measured sample.
Reproduce with `HF_HUB_OFFLINE=1 uv run python experiments/2026-12-lookup/cold_query.py <da3c894 checkout>/src`
using the same Python environment. The adapter work remains gated. Raw rows in `.work/instant/comparison.json`.
Final verification passed. Both report files matched the pre-change runs byte for byte. Both real-model test runs passed 122 tests.

### 2026-12-25 — Codex · deterministic first location on tied scores

Branch 6afb937. The fixture query ties a file summary with the exact function. Row ID favors whichever
was inserted first. Test using the better keyword rank as the secondary key on exact ties. Preserve
non-tied results, path weights and numeric scores. Require the real CLI to pass and compare both suites
and the actual changed first and top-five results before accepting. No set 4 access.

The initial keyword-first tie rule changed five labeled top fives. Among these, a keyword-only hit
for extract_zipped_paths displaced the vector-only CaseInsensitiveDict.__setitem__ at rank three.
Neither changed measured recall, but that change illustrates the cost of preferring all literal matches.
Narrowed the preference to candidates ranked by both methods. The corrected rule changes only positions
two and three on flask-app-context. All 52 first relevant ranks are identical. The fixture returns the
target function at 17–20. Paired observations in `.work/ties/{before,after,final}.json`.
Both official reports reproduced byte for byte. 127 tests passed with keys absent and again with dummy keys. Ruff and Graphify update succeeded.

### 2026-12-25 — Codex · can a strong single match survive rank fusion?

User directed independent offline experimentation, starting at 41df77e. At depth 40 and equal path prior,
the lowest possible double hit 2/(60+40) beats the highest single hit 1/(60+1). The fusion discards
distance and keyword score gaps. Measure reachability first. Predeclare a simple candidate with a rank
discount tied to the default viewing depth (k=5). Use the previously spent 41 full-message questions on
the exact remaining lfreshc snapshots as development, then check the chosen method separately on the 35
lheldc questions with exact cached snapshots. Determine membership only by snapshot equality. Compare the
52 labeled questions and smoke set and keep the main gate fixed. Look for first and top-five gains without
sacrificing vocabulary gaps or latency. These are diagnostics on spent data, never a new confirmation.
No rejudging or paid calls. No set 4 access.

At 40 per leg a correct span existed for 41/52, and only 7/14 gap questions. Only 2/14 gap answers
were top-five in either leg. k=5 traded one first hit for two top-five hits on development, and one more
gap hit with unchanged overall top five on the labeled set. Raw BM25 magnitudes differ sharply between
short and long questions. Next test per-query, per-leg normalization so the size of a lead can matter
without comparing raw BM25 directly with distance. Reject variants that depend on test-set labels.

Relative, standardized and tail-centered scores all traded away first hits. The closest variant (1 +
min-max lead) times each RRF term gave 12/22 development hits at one/five vs 13/19, and 21/32 on the
labeled data. None addressed missing candidates. Measured top vector norms 17.26–17.56 on the labeled
set, too little variation to motivate a cosine migration. Among questions with a target somewhere in
the first 150 of either leg, 47/48 on the original data and 30/40 on development include a target with
documentation. Test a compact, natural-language rendering of split symbol names and existing descriptions,
preserving source keywords and using no generation. Use all documents for the small repos and replay
the union of 150 per leg on the larger development set, labeled as conditional.

Compact embeddings lost four development first hits in three-way fusion despite reaching 38/52
top-five on the two small repos. Drop the extra vector. Dense alone with the existing path weights
reached 37/52 and 5/14 gaps but lost five of 13 development first hits. Instead, for multiword queries
without an identifier, qualified name, path, call, acronym, bracket or assignment clue, select the
five strongest path-weighted dense candidates. For ordering only, bound their keyword disadvantage
at the contribution of rank six. Use ordinary fusion when a leg is missing. Keep k=60, actual evidence
and raw confidence. Frozen before opening the 35 other older questions. Development full messages
go from 13/19 to 13/20 hits at one/five, the same questions shortened to titles from 8/16 to 8/17.
Require no fall in either hit count on the 35 full messages or in pooled top-100 candidate coverage
on all 76. Report title losses separately. These historical labels have been used in other project
work. They can check regressions but cannot establish generalization.

Initial transfer failed. On 35 full messages, 9/23 → 9/22 at one/five. The Joplin connection-pool
question lost a labeled match in setupAppContext.ts, fourth to eighth. Titles went 14/20 → 13/21.
Do not promote. The exploratory replay used a prefix of depth 150 for depth 40 and deduplicated the
entire union for the deep pool. Verify both at the native depths including the real 150-hit cutoff.

Extend the same audit to the 72 skipped historical questions by restoring isolated copies from
local git objects. Keep snapshot membership and the two question forms paired. Freeze one additional
diagnostic before collecting the missing rows. Interleave ordinary fusion with path-weighted dense,
starting with fusion and skipping duplicates. This preserves first results and guarantees room in the
top five for at least three hybrid and two dense results. No syntax classifier or thresholds. Compare
the balanced policy on the same inputs including the 72 unseen here, separately. Repositories repeat,
so treat this as exploratory even if the policy helps. Neither method changes the product in this pass.

Direct verification on the 76 exact snapshots plus 52 labeled queries matched exploratory candidate
order at both depths, including the lost answer. See `.work/rank/verify.log`. In policy order shipped,
bounded and balanced, labeled hits at one/five were 21/32, 24/37 and 21/37. Gap top-five hits were
1, 5 and 3. The 35-message check gave 9/23, 9/22 and 9/20. The bounded rule only activated on eight
of 76 full messages. The five gap-set hits counted by the bounded policy include a broad enclosing
session class. The two-repository set was used during development. These are offline diagnostics,
not an official pass. No report, label, metric, or product changes.

Full audit complete at 04:02 EET (148 historical pairs across 73 repos plus 52 labeled questions).
Run `HF_HUB_OFFLINE=1 uv run python experiments/2026-12-lookup/fusion_audit.py collect ../csearch/experiments/2026-11-research/.work`
then the same script with `report`. Local output `.work/rank/{native.log,results.md}`. Requires the old
benchmark, snapshot manifests, Git objects and matching index cache. Three unparseable test/template
files were skipped by the product. All 200 input records saved. The initial 76 pairs and both labeled
repos reproduced every exploratory order at native depth. Of 148 deep pools, four differed from
archived K2 by one member each, with no change in whether the labeled span was present.

Full-message top-five hits, shipped / bounded / balanced, were 77 / 78 / 75. All three had 42
first hits. Bounded gained two and lost one. On the restored 72, 35 / 36 / 35. Title-only hits
were 74 / 74 / 72, including 38 / 36 / 36 restored. Do not ship. The syntax check detected clues
in 132/148 full messages. Among the 71 shipped misses, 47 had a labeled span somewhere in the
two lists of 40, 57 in the deep 100-symbol pool. These are ceilings under span overlap, not
observed reranker accuracy. Future ranking work should evaluate selection within the same candidates,
including the pasted-code cases. No use of set 4.

### 2026-12-25 — Codex · repeated JavaScript text

New pass after renewed usage. Baseline 9587a83. Compare 36 adjacent functions with the pinned Granite
model and the 146,843-byte cached NiceGUI bundle with FakeEmbedder(384) to isolate parsing and storage
cost. Use identical copies and the same model within each pair. Measure text and database bytes,
first-index time, unchanged-file skip, and BM25 matches. Verify ordinary TypeScript, JS, TSX, Unicode
and the index upgrade. The 52 Python questions can detect collateral changes only.

Before rescoring, select every prior cached pair with a JS, JSX, TS or TSX labeled answer and at most
2,500 total chunks in the old snapshot. Reindex disposable copies of old databases, compare using
the same real-model queries and overlap rule, then repeat index with no edits. Include titles and full
messages separately. This is a small regression screen, selected for runtime and language coverage.

Three fresh processes per version in order old, new, new, old, old, new on a shared laptop.
Use `HF_HUB_OFFLINE=1 uv run python experiments/2026-12-lookup/chunk_cost.py`, with a checkout of
9587a83's src on PYTHONPATH for the old code. Repeat with the NiceGUI d4501 snapshot's
`nicegui/static/vue.global.prod.js` as the argument. Times are medians from index_repository.
Another indexing task ran concurrently. Do not extrapolate these single-file times to whole repos.

- Pinned Granite, 36 adjacent functions. Text bytes 42,156 → 1,171. First index 4.932 → 3.299 s.
  BM25 matches for sextant 36 → 1. The only matching function, undock, went from outside five to first.
- Bundle, deterministic vectors. Chunk bodies 96,693,399 → 335,128 bytes. Database 241,180,672 →
  4,141,056 bytes (58× smaller). First index 23.878 → 0.387 s. 838 → 908 chunks as long lines split.
  Hydration, teleport and computed each matched 833 chunks before, then 4, 12 and 13. This measures
  duplication and storage. The remaining hits have not been judged for relevance.
- Reindex without edits embedded zero chunks on every run. On an existing bundle index, one stale file
  became zero and teleport matched 12 after regular reindexing. SQLite kept the allocated space.
  A forced rebuild reclaimed it. Outputs under `.work/js/` including `migrate.log`.

Twelve small snapshot pairs qualified. All 24 first-relevant ranks within five were unchanged,
including misses. Titles 3/12 first, 4/12 top-five. Full questions 3/12 first, 5/12 top-five.
The deep 100-symbol pool retained 11/12 for each form. This small historical sample cannot rule out
other regressions. The earlier fusion audit used the previous JS chunker. Reproduce it at 9587a83.
The probe snapshots and paired ranks live in `.work/js/{audit,final-comparison.log}`. After an initial
implementation, the overlap fix and comment handling changed outputs in three of the 12 repositories.
Rescored those and any unfinished snapshots, reusing results only where all input chunks were identical.
Offline suites 137 passed with API keys unset and 137 with dummy values. Generated starter and real
reports matched the tracked files byte for byte. No change to the failing G1 verdict.

### 2026-12-25 — Codex · why do retrieved answers miss the first five?

Start at 549d3a0. Freeze the pre-JS native captures and recompute the shipped ordering using the
actual fusion function. No new retrieval or labels. Account for every historical full message as a
top-five hit, a miss present in the default union or absent there. Use each leg's best overlapping
span and separately the first fused matching chunk, as these can differ. Stratify by the existing
syntax regex. Check sibling competition by counting preceding chunks of that file and file/symbol,
then contrast a label-informed removal with actually keeping the first occurrence per file or
symbol. Pair titles with messages to measure whether added context hides evidence available to
keyword search. This is a diagnostic on spent data, with no change to metrics or defaults.

Initial independent reconstruction found a shared relevant chunk for 72 of 77 hits but only 13
of 47 reachable misses. A further 20 of the 47 had a missing rank available at depth 150. Next
diagnostic: isolate the effect of truncation by giving every original candidate its missing ranks
from the deeper lists, admitting no new candidates. Use the same path prior, fusion, tie-breaking
and overlap function. Check whether the deeper lists agree with the shallow prefixes first.
Compare both losses and gains. No model calls and no changes to shipped behavior.

The depth control gained six, lost four on full messages. One loss was in an index.ts file at
vector and keyword rank one, moving from fourth to fifteenth. The shipped ranking also puts a
Whisper __init__.py implementation ninth despite both methods placing it first. Test whether
the entry-file prior suppresses functions by replaying the fixed default lists without the 0.6
penalty for non-module chunks only. Retain all test, generated, docs and other 0.3 penalties.
Disclose both message and title outcomes and concentration by repository. This was spotted by
looking at losses, so it is a new hypothesis on reused data, not a confirmation.

Results in `experiments/2026-12-lookup/FUSION_EVIDENCE.md`. Run `uv run --frozen python
experiments/2026-12-lookup/fusion_audit.py evidence` on the frozen captures, or add `--jsonl`
for paired ranks. Verified all 296 rows against separate aggregation scripts and the shipped
order, the earlier report byte for byte, and all 200 file checksums. No new labels or queries.

23 of 47 reachable misses land at 6–10. Only 15 were top-five in either leg. A different chunk
of the first correct file was in the top five for 15, but removing all earlier siblings with
perfect label knowledge would recover only five. Keeping one result per file gained eight and
lost 17. Restoring deep ranks won six, lost four on full messages and lost two net on titles.

The entry-file replay moved Whisper load_model from ninth to first. Full-message gains at five
were Flowise, Axolotl, Whisper and Ultralytics, with no losses. First place gained two and lost
one (Jotai 1 → 3). Title gains shared two of the four questions. Five distinct repos gained across
both forms. Axolotl hit an enclosing class. These few post-hoc observations justify a separate
test. They do not establish a general improvement. Keep the shipped prior.

### 2026-12-25 — Codex · repository-disjoint check of the entry-file exception

Start at f2ecc54. The old lookup manifests contain 88 ldev pairs (27 repos) plus 89 ltest titles
(42 more). All 69 repositories are disjoint by case-folded owner/name from the 73 that suggested
the exception. All question manifests and local Git directories are present. This is earlier work
used elsewhere, not a new blind benchmark. Keep the archived questions exactly as stored. No new
full messages, predictions from an external service, or set 4 access. Estimate workload from sizes
without looking at any rankings.

Before scoring, counted paths and labels. No ldev answer is in a 0.6 file. Only four ltest
questions have one (Kedro, Socket.IO, Vite, Next.js). Raising only those non-module candidates
cannot improve the first relevant rank when every relevant weight stays fixed. Others can lose.
The incremental workload estimate from old chunk counts was ~2M chunks. Freeze a cost-limited
check on **every snapshot of at most 200 manifest files** (37 questions, 14 repos, 25 also
have messages), plus the two remaining opportunities above that cutoff as separate stress cases.
This covers all four possible gains and samples potential losses. Report the two forms separately.
Use production depth 40, native candidates, existing span matching, the exact discovery exception
and no other interventions. Compare paired gains and losses at one and five, count affected repos
and check enclosing classes. No exclusion based on ranks. Do not extrapolate sampled losses.

All selected inputs fit the single-query backend (maximum 413 tokens and 1,340 characters).
Preflight on the four candidate snapshots using RepoWalker and chunk_file found each labeled
method/function at the exact archived lines. For Kedro there is also an enclosing class.
For Socket.IO both class windows overlap only part of the method. For Next.js one overlaps
part, one encloses the whole method. Vite has only the matching function. Count strict enclosure
separately and disclose partial class matches. The largest snapshot, Next.js, is 83,428 chunks
from 14,808 walked files. Probe in .work/entry/scope.py, output scope.log.

Uncapped collection saved 37 snapshots (63,065 chunks embedded), then I interrupted my
worker on Next.js during SentenceTransformer.encode at 13:32 EET. On a 24 GiB shared Mac,
vmmap reported a 33.1G peak process footprint. A later sample included 24.0G IOAccelerator
graphics regions and 6.2G Malloc Small. Footprint includes swapped memory, not just resident
bytes. System swap is shared. Do not attribute the entire machine's swap use to this job.
No scored outputs were viewed. The temporary tree was cleaned. Started the two outstanding
snapshots with PYTORCH_MPS_LOW_WATERMARK_RATIO=0.20 and PYTORCH_MPS_HIGH_WATERMARK_RATIO=0.38
for this subprocess only, no model or ranking changes. Keep this failure in the final report.

The 6.75 GiB cap failed building a single 1.06 GiB float mask, before scoring. Recovered the
exact 83,428 embedding inputs and measured tokenizer lengths in .work/entry/prep.py. In
packages/next/src/compiled/raw-body/index.js, one 1,575-character input has 4,222 tokens.
The character-based heuristic put it in a batch of 16. Padding makes that one mask cost
16 × 4222² × 4 bytes. 36 default size-16 batches exceeded 2,048 tokens per padded row.
One large singleton had 8,689 tokens before the model's usual limit. Singles and a width-four
batch of the longest short inputs passed a separate real-model probe (boundary.py).
Before scoring, used LocalEmbedder(batch_size=4) for both stress snapshots with MPS ratios
0.20 and 0.48. No text edits, extra truncation, filtering, retrieval or rule changes. Batch
width can affect floating point ties. Both arms still share identical candidates per question.

Both large indexes finished. The width-four worker reported 11.8G peak at the last sample
during Next.js database writing. This is a lower bound on the eventual peak. Both allocator
and width changed. Do not credit either alone. Two independent vLLM rebuilds at width four
reproduced the default candidates exactly for both titles and messages (.work/entry/parity.log).
This does not prove numerical equivalence on the large cases. Reproduce with the two MPS settings
above, HF_HUB_OFFLINE=1, and the entry-collect then entry-report commands in fusion_audit.py
using ../csearch/experiments/2026-11-research/.work as the source. Use fresh capture storage.

39 snapshots, 16 repos, 64 query forms. Independent rank and overlap reconstruction agreed
on every form (.work/entry/check.log). Only nine forms retrieved an eligible candidate. The
two small title gains were in different repos and at different cutoffs. No observed losses.
See ENTRY_CHECK.md. Post-score inspection of exact lines shows a direct gain the overlap
metric misses in Next.js, but Socket.IO still ranks the method 13th. No shipped change.
At most one extra top-five title hit across this archive, with 138 titles left unscored for
potential harm. No possible full-message gains here. Prioritize the observed memory issue.

### 2026-12-25 — Codex · bound padding in the production Granite indexer

Start at 1d7e0af. Both baseline harness reports match the committed files. Reproduced width 16
for 1,500 private-use characters (4,502 Granite tokens). A dry replay of the 83,428 Next.js
texts and lengths found 36 batches of 16 over 2,048 tokens per row. Use a multi-row budget
of 16 × 1,024² cells (64 MiB per float32 attention mask), keeping single long inputs intact.
Check actual lengths only when a cheap ASCII bound is insufficient. No context, model or
retrieval changes. Compare matched synthetic and ordinary runs under the same per-process GPU
limits, then re-index the historical Next.js snapshot with default batching. Compare its saved
candidates to the width-four reference, and rerun both evals. No uncapped reproduction.

Checks in .work/padding. Replaying the archived lengths (shapecheck.py) changed 162 of
83,428 batch assignments. Called model.tokenize on 11,652 potentially risky rows. The full
sizing pass took 6.36 s. No multi-row mask exceeded 16,777,216 cells. Long singleton rows
remain possible, including one truncated to the existing 8,192-token model context.

For each of ordinary and dense, run experiments/2026-12-lookup/padding_cost.py three times
per revision with /usr/bin/time -l .venv/bin/python and --save to retain the arrays. Alternate
revision order (old/new, new/old, old/new), PYTHONPATH pointing at either 1d7e0af's src or
the branch src. HF_HUB_OFFLINE=1, MPS low/high ratios 0.20/0.48 for both, nice 15. Peak is
whole process footprint on this Mac. Speed excludes the model warmup. Medians from times.log.

| 96 inputs | Peak MiB old → new | Chunks/s old → new |
|---|---:|---:|
| Ordinary synthetic Python | 1,669 → 1,669 | 224 → 225 |
| Replace one with 550 private-use characters | 2,741 → 1,715 | 64 → 190 |

All six pairs of arrays matched exactly. The short synthetic workload isolates padding.
Do not extrapolate its speedup to full indexing or treat the mask budget as a process cap.

Large-run check under the same GPU limits, using fresh processes and default index batching.
Run `/usr/bin/time -l .venv/bin/python .work/padding/check.py <stem>` on this machine, or
recreate it by reading the saved form in .work/entry/candidates/<stem>.json, restoring the
archived manifest with product_eval.sync, timing two index_repository calls on the same tree,
then comparing fusion_audit.capture at depth 40 with the exact saved rows. The archived references
used the previous width-four workaround. Each test queried one archived title with a fresh encoder.

| Snapshot stem | Files | Embeds | Cold s | Chunks/s | Repeat s | Peak GiB |
|---|---:|---:|---:|---:|---:|---:|
| vercel__next.js-d75044 | 14,808 | 83,428 | 1,181.53 | 70.61 | 2.40 | 11.50 |
| vitejs__vite-d14551 | 869 | 4,291 | 37.22 | 115.30 | 0.074 | 2.57 |

Both second passes skipped every file and embedded zero chunks. Dense and keyword IDs, ranks,
metadata and fused order all matched exactly. Peak here includes the whole process. No uncapped
rerun of the 33.1G failure. Its allocator settings differed, so the large runs establish
completion under a budget, not a controlled percentage saving. The subsequent singleton
shortcut only affects calls with one input. Neither bulk index entered that path.

Final checks in .work/padding/verify-final.log. 153 tests passed with keys unset and
153 with dummy keys, including pinned model tests. Starter and labeled Granite reports
matched 1d7e0af and their tracked counterparts byte for byte. G1 remains unchanged.
