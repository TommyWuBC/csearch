# How far does cheap code search go? Results (updated 2026-11-30)

**Question:** given a real change request (a bug report, a feature request, or a commit message), how often can a
cheap search tool point to the function that has to change, compared with a coding agent (Claude Code, Sonnet)?
How much does each step cost, and how long does it take?

**Scope:** this measures *change localization* (which function has to change). It is narrower than general code
navigation, and a cheaper lookup does not by itself make whole coding tasks cheaper: the earlier real-task A/B
(`experiments/2026-11-ab/REPORT.md`) found only 3–7% total savings from a search tool.

## Benchmarks

- **Benchmark v1 (702 questions), dev 221 / test 481.**
  - 220 SWE-bench Verified issues (Python), 174 SWE-PolyBench issues (JS/TS), and 308 human commit messages from
    8 repos (Aug–Nov 2026).
  - File hash pinned in `BASELINES.md`.
  - Tuning used dev, except for one early keywords-only look at all splits of the commit set (LOG, first entry).
- **Holdout (303 questions)**, built 2026-11-27 after the dev work.
  - 8 repos never used for any decision: ansible, sqlalchemy, wagtail, streamlit, playwright, nuxt, vitest and
    react.
  - Commit messages from 2026-08-01 to 2026-11-26, mined with the same rules as the v1 commit set.
  - Configurations were written down in LOG.md before any holdout score existed, then scored once
    (`HOLDOUT.md`).
- **Holdout 2 (300 questions)**, built 2026-11-29 from 8 more unused repos (airflow, zulip, saleor, mitmproxy,
  tldraw, babel, outline, directus) with the same rules. Its configurations and predictions were written down
  before it was built.
- **Holdout 3 (320 questions)**, built 2026-11-29 from 8 more unused repos (mypy, mlflow, prefect, langchain,
  puppeteer, bokeh, Ghost, payload; storybook and optuna were replaced by predeclared substitutes) with the same
  rules. Configurations and predictions were written down before any score.
- **Ground truth:** the functions the real change edited, at the commit before the change. Strict grading: the
  predicted function must be one of them.

## Latest result: a cheap agent beside the pipeline, confirmed on holdout 3 (2026-11-30)

- **The diagnosis** (`../2026-11-theory/remaining.py`, `pool.py`, LOG 2026-11-29 day):
  - The Sonnet agent's lead over the pipeline came from answers outside the 100-candidate pool, not from better
    choices: on its 60 first-holdout questions it got 5 of the 7 pool misses right.
  - A deeper keyword/embedding pool adds only 1–5 points, and filling it with whole files is worse.
  - A cheap agent (Claude Code with Haiku, read-only tools) finds different answers. Its five plus the pick's five
    held the answer for 53/60 questions, against 47 for the pick alone.
- **The change:** run the Haiku agent alongside expansion + focused pick, then let the Sonnet finalist read the
  pick's five plus the agent's other citations (up to 10, about 6 on average) and choose.
- **Development (both spent holdouts):** right first 69.3% → 75.9% and 74.0% → 78.3%.
- **Confirmation (holdout 3, predeclared):**

| Method (holdout 3, 320 questions) | Right function first | In top 5 | Est. model cost / search |
|---|---|---|---|
| Keywords only (BM25) | 18.8% | 39.4% | $0 |
| Local: small embedder + keywords | 20.6% | 45.0% | $0 |
| Haiku agent (Claude Code, read-only tools) | 57.5% | 66.9% | $0.008 |
| Expansion + focused Haiku pick | 59.4% | 76.3% | $0.009 |
| + Sonnet finalist (previous best) | 71.2% | 76.3% | $0.031 |
| **+ Haiku agent beside it, Sonnet finalist over both** | **74.7%** | **81.2%** | **$0.043** |

- **Primary endpoint:** +3.4 points over the previous best (18 gained, 7 lost, p = 0.043); predicted +3 to +8.
- **Against the Sonnet agent** (60 holdout-3 questions): 45 vs 45, at about a third of its cost ($0.043 vs
  $0.129). On the first holdout's 60: 45 vs 47.
- **A cheap agent ties the cheap pipeline:** 57.5% vs 59.4% (p = 0.58) at the same cost. The pipeline's edge comes
  from the Sonnet reader.
- **What did not work** (first holdout's 60, development):
  - Giving an agent the pipeline's five first: Haiku dropped answers that were already right (37 vs 42), and
    Sonnet gained 1 at the same cost.
  - A Haiku finalist over the union: 64.4%, barely above the Haiku agent alone.
- **Speed:** the union waits for the agent (median 14 s, 95th percentile 38 s) plus a 3 s finalist. That is
  slower than the Sonnet agent's median (13–21 s, measured under concurrency).
- **Caveats:**
  - Agents are scored by the line they cite, pipelines by function name.
  - Sets differ by several points: the previous best scores 69.3%, 74.0% and 71.2% on holdouts 1–3.
  - Agent comparisons rest on 60 questions per set.
  - All three holdouts are now spent.

## Earlier result: focused excerpts, confirmed on holdout 2 (2026-11-29)

- **The diagnosis** (`../2026-11-theory/DIAGNOSIS.md`):
  - The Haiku pick drops answers whose relevant code sits below the 10-line excerpt it is shown.
  - The more of the request's matching words are hidden, the more often the pick drops the answer: kept 94% when
    none are hidden, 37% when nearly all are.
  - The finalist, which reads the full code, shows no such slope.
- **The fix:** show the pick the signature plus the lines that match the request (`focus=1`), with the same
  10-line budget and everything else unchanged.
- **Testing:**
  - Predicted on the first holdout: top 5 71.6% → 76.9%, against about 78% predicted.
  - Then confirmed on holdout 2 under a predeclared plan.

| Method (holdout 2, 300 questions) | Right function first | In top 5 | Est. model cost / search |
|---|---|---|---|
| Keywords only (BM25) | 20.0% | 42.0% | $0 |
| Local: small embedder + keywords | 25.0% | 49.0% | $0 |
| Expansion + Haiku pick of 100 | 51.0% | 76.0% | $0.008 |
| **Expansion + Haiku pick of 100, focused excerpts** | **64.0%** | **82.3%** | **$0.009** |
| Expansion + pick + Sonnet finalist (previous best) | 70.7% | 76.0% | $0.028 |
| **Expansion + focused pick + Sonnet finalist** | **74.0%** | **82.3%** | **$0.032** |

- **Pick, top 5:** +6.3 points (22 gained, 3 lost, p < 0.001); predicted +3 to +8.
- **Pick, right first:** +13 points (p < 0.001).
- **End to end with the Sonnet finalist:** +3.3 points (20 gained, 10 lost, p = 0.10), inside the predicted +2
  to +6; not significant on 300 questions.
- **The cheap two-call pipeline now does about as well as the previous three-call Haiku pipeline.**
  - First holdout: 60.1% vs 58.7%.
  - That is one model call fewer, about 5–6 s faster.
- **Against the agent** (first holdout's 60 questions): 42 vs 47, where the gap was 37 vs 47. No agent run on
  holdout 2.
- **Why the earlier dev test missed it:** dev is one-third SWE-bench, where the pick keeps answers regardless.
  Commit-message requests on new repos are where the effect lives.

The sections below describe the first holdout and are unchanged.
- **Training data:** recent commit dates make memorization unlikely, but they do not prove that the models never
  saw this code.

## Main result: holdout, 8 new repos (303 questions)

| Method | Model calls | Right function first (95% CI) | In top 5 | Est. model cost / search |
|---|---|---|---|---|
| Keywords only (BM25) | 0 | 23.8% (19–29%) | 48.5% | $0 |
| Local: small embedder + keywords | 0 | 27.4% (23–33%) | 54.1% | $0 |
| Expansion + Haiku pick of 50 (v1 test winner) | 2 Haiku | 49.5% (44–55%) | 71.6% | $0.0053 |
| Expansion + Haiku pick of 100 | 2 Haiku | 51.2% (46–57%) | 71.6% | $0.0063 |
| **… + Haiku finalist** (reads the top 5 in full) | 3 Haiku | **58.7% (53–64%)** | 71.6% | **$0.0075** |
| **… + Sonnet finalist** | 2 Haiku + 1 Sonnet | **65.7% (60–71%)** | 71.6% | **$0.0255** |

On the 60 questions the agent also answered:

| Method | Right function first | In top 5 | Est. model cost / search |
|---|---|---|---|
| Expansion + pick of 50 | 48.3% | 68.3% | $0.0053 |
| + Haiku finalist | 53.3% | 66.7% | $0.0076 |
| + Sonnet finalist | 61.7% | 66.7% | $0.0252 |
| Claude Code agent (Sonnet, read-only tools) | 78.3% | 86.7% | $0.143 |

**Paired tests (same 303 questions, predeclared):**
- Haiku finalist vs the pick-of-50 pipeline: +9.2 points (47 gained, 19 lost, p = 0.0008).
- Sonnet finalist vs Haiku finalist: +6.9 points (25 gained, 4 lost, p = 0.0001).
- Pick of 100 vs pick of 50: +1.7 points (32 gained, 27 lost, p = 0.6), so no real difference.

**In one paragraph:** reading the full code of the top 5 is the biggest single gain since the first LLM pick, and it
held up on new repos. The best cheap pipeline finds the right function first 66% of the time at about 1/6 of the
agent's estimated model cost. The agent still leads by about 16 points on the same questions (62% vs 78%). New repos
are harder for everything: dev gave 70–75% for the finalists and 78–89% for the agent.

## Where the remaining misses are (holdout, Sonnet finalist)

- 199 of 303 right first.
- 18 have the answer at ranks 2–5. The re-order step is almost used up.
- **58 have the answer in the 100-candidate pool, but the Haiku pick did not put it in its top 5.** This is now the
  main bottleneck: top-5 coverage is 71.6% on the holdout, against 83% on dev.
- 28 have the answer outside the pool (pool coverage 91%).

On dev, the finalist's ceiling rises from 83% with 5 candidates to 87% with 10 and 89% with 15. A Haiku finalist
choosing 5 of 10 did not gain; a Sonnet one was not tried (about $9 on dev).

## Speed

Measured with `timing.py` on 20 dev questions:
- One call at a time, default and lean calls interleaved.
- Each pipeline time adds local work (query and snippet embedding plus ranking, about 0.3 s median) to every model
  stage in order.
- The agent's times are its recorded medians.

| Pipeline | Median time | 95th percentile | Est. model cost (lean calls) |
|---|---|---|---|
| Expansion + pick of 50 | 9.6 s | 11.2 s | $0.0055 |
| Expansion + pick of 100 + Haiku finalist | 16.4 s | 19.7 s | $0.0087 |
| Expansion + pick of 100 + Sonnet finalist | 14.1 s | 17.0 s | $0.032 |
| Claude Code agent | 12–13 s | — | $0.12–0.14 |

- **The finalist pipelines are no faster than the agent.** Their advantage is cost: about 4× cheaper with Sonnet,
  about 15× with Haiku.
- **Hidden thinking and output take most of each call's time:**
  - Expansion: 5.6 s, about 950 output tokens, 400 of them thinking.
  - Pick: 3.5–5.3 s.
  - Haiku finalist: 5.7 s, about 770 thinking tokens.
  - Sonnet finalist: 3.5 s, about 225 thinking tokens.
  - The CLI cannot turn thinking off. A direct API call with thinking disabled would probably be much faster, but
    needs an API key, which this project has avoided.
- **Lean calls** cut the estimated cost by 20–35%, but not the time: the difference is within ±0.3 s per call on
  real prompts. The 0.7 s saving appears only on tiny prompts.
- **Local work is small:**
  - Embedding the query and snippet: about 0.13 s.
  - Ranking: about 0.2 s (95th percentile 0.9 s).
  - Loading a repo's index: about 0.14 s.
  - Loading the embedding model: 4.3 s, once per process.
- The finalist cost here ($0.025 per Sonnet call) is higher than on the holdout ($0.019), because these dev
  functions are longer.

## What moved the needle

1. **A small LLM picks from a local shortlist** (dev 28% → 52%). Retrieval finds the right function in its top 100
   about 90% of the time; choosing is the hard part.
2. **Query expansion before retrieval:** +5 points first answer, +6 top 5 on the v1 test split (p = 0.01 and
   0.001). Haiku guesses identifiers and a code snippet; the snippet also serves as a HyDE vector.
3. **A finalist pass that reads the full code (≤150 lines) of the top 5 and re-orders them.**
   - Dev: four runs landed at 66–70%, from picks that scored 54–59%.
   - Holdout: +7.5 points (Haiku) and +14.5 points (Sonnet) over the same pick.
4. **Sonnet as the finalist:** +7 points over Haiku on the holdout. It thinks less than Haiku (about 210 hidden
   tokens vs 690), so it is no slower.

## Noise: read this before trusting a dev difference

An identical rerun of the same Haiku pick prompts scored 54% instead of 59%, and the two runs agreed on the top
answer for only 75% of questions.
- **A single dev run (221 questions) swings by about 5 points from model sampling alone.**
- Several overnight dev decisions were within that noise: reasoning before the pick, 100 × 10 vs 50 × 20 lines,
  and one call vs two.
- Voting over 2–4 runs did not help.
- Top-5 coverage is stable (82–83%).

## What did not help

- **Lean model calls** (short system prompt, no user settings, plugins, MCP servers or skills; same login):
  - Fixed context per call drops from about 21.5k tokens to about 1k.
  - Accuracy was unchanged within noise.
  - It is a cost and speed change only (see Speed).
- **Focused excerpts** (signature + query-matching lines instead of the first 10 lines): +3.6 points on dev,
  p = 0.19. Not significant.
- **Turning off the model's hidden thinking:** not possible through the CLI. Every Haiku call thinks 400–800 tokens,
  even with "output only JSON".
- **Earlier, on v1 dev:**
  - Index-time AI descriptions of every function.
  - Call-graph expansion.
  - Off-the-shelf and fine-tuned rerankers (MiniLM, and ModernBERT trained on a cluster GPU).
  - Specialized code embedders (SweRank, CodeRank).
  - A Sonnet *picker* of 50: 64% first answer, but it cost as much as the agent.

## Benchmark v1 test split (481 questions; scored once per frozen configuration, overnight)

| Method | Right function first | In top 5 | Right file first | Est. model cost / search |
|---|---|---|---|---|
| Keywords only (BM25) | 23% | 41% | 41% | $0 |
| Local: small embedder + keywords | 27% | 54% | 51% | $0 |
| Local + one Haiku pick of 100 | 54% | 75% | 78% | $0.006 |
| Expansion + local + Haiku pick of 50 | 59% (55–64%) | 81% | 79% | $0.006 |
| Claude Code agent (45-question sample) | 89% (77–95%) | 96% | — | $0.116 |

The finalist configurations were never scored on this split; the holdout replaced it.

**Lenient grading (secondary).** A blind Sonnet judge also accepted a "reasonable place to start", such as the
caller one step above the fix.
- On the 45-question test sample, this raised the two overnight pipelines from 64–67% to 82–87% and the agent
  from 89% to 96%.
- This is a softer bar on a small sample, not exact accuracy.

## Caveats

- **Intervals:** 95% Wilson intervals and sign tests treat questions as independent. Questions share repos, so both
  are somewhat optimistic.
- **Costs:** the CLI's API-price estimates, not subscription charges.
- **Timing scope:** holdout model times were recorded with several jobs running at once; the Speed section uses
  one-at-a-time calls.
- **Grading differs:** the agent is scored by the lines it cites; the pipelines by file and function name.
- **Retries:** malformed-answer retries are now fully counted in cost and time. Older caches may have missed a few.
- **Reproducibility bug:** keyword scores were once summed in a per-process random order. Fixed before every
  number above.

## Reproduce

Scripts are in this folder; `LOG.md` is the full notebook.
- Holdout: `confirm_holdout.py` (locked, resumable; `--report` regenerates `HOLDOUT.md` from caches).
- The best pipeline, on any split:
```
S='model=granite-r2-small hyde=haiku fuse=rrf w=1 prior=1 qx=haiku'
uv run python experiments/2026-11-research/qx.py haiku <split>
HYDE=haiku uv run python experiments/2026-11-research/embed.py granite-r2-small code
uv run python experiments/2026-11-research/pick.py gh-100x10-think-focus2 <split> "$S" n=100 lines=10 model=haiku think=1 focus=1
uv run python experiments/2026-11-research/finalists.py fin5nt-sonnet-focus2 <split> "$S" base=gh-100x10-think-focus2 lean=1 think=0 model=sonnet
uv run python experiments/2026-11-research/run.py <split> "$S pick=fin5nt-sonnet-focus2"
# the union (current best): Haiku agent on every question, then the Sonnet finalist over pick five + agent citations
uv run python experiments/2026-11-research/agent.py model=haiku split=<split> per_set=400
uv run python experiments/2026-11-research/finalists.py fin-union-haiku <split> "$S" base=gh-100x10-think-focus2 union=agent.haiku lean=1 think=0 model=sonnet reuse=fin5nt-sonnet-focus2
uv run python experiments/2026-11-research/run.py <split> "$S pick=fin-union-haiku"
uv run python experiments/2026-11-research/agent.py model=sonnet split=<split> per_set=60   # the agent reference
# holdout 2/3 from scratch: sh clone_hold2.sh (clone_hold3.sh) && build.py hold2 (hold3), then
# embed.py granite-r2-small code <its 8 repos>, then the steps above with that split.
# Focused-pick caches were made before the 2026-11-30 hash-seed fix; rerunning re-asks part of them.
uv run python experiments/2026-11-research/timing.py n=20   # one-at-a-time timing of every model stage
```
