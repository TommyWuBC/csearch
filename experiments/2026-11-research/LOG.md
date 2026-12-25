# Research notebook

Newest entries at the bottom. Numbers are acc@1 / acc@5 unless stated otherwise. Plan and definitions: `PLAN.md`.

## 2026-11-26: building benchmark v1

- **Data.** Downloaded SWE-bench Verified, SWE-bench Lite, SWE-PolyBench (500 and full) and Loc-Bench V1 from
  Hugging Face into `.work/datasets/`. Cloned 23 repos as bare partial clones (blobs over 1 MB skipped), 5.2 GB in
  total. The repos are read only through git plumbing; no repo code is ever run.
- **Pipeline (`build.py`).**
  - Every snapshot is chunked from git blobs with the product's tree-sitter chunker, cached per blob.
  - Ground truth is the innermost non-module chunk around each edited line or insertion point. An indented line
    appended at the end of a Python body counts for that body.
  - A hit means the same file and the same symbol name, so a different split part of a long function still
    counts.
  - The diff parser and the subject cleaning have a self-check.
- **Fresh set.** Commits from Aug 1 to Nov 22, 2026. Dropped: docs, test, CI, chore, refactor, typo, dependency and
  release commits; commits touching more than 3 source files or more than 200 changed lines; and commits whose
  ground truth is empty or more than 3 functions. Subjects are cleaned of tracker numbers, `type(scope):`
  prefixes and Django's `Fixed #N --`.
  - 268 questions across 7 repos so far; svelte is pending.
  - 51 of them (19%) name the target function outright (tag `names_target`).
  - The ground truth is 1 function for 164 questions, 2 for 70 and 3 for 34.
- **First number, keywords only (BM25 + path prior), fresh set, all splits:**
  - Overall: 23% / 47%, file@5 74%, cov@30 72%.
  - Questions naming the target: 47% / 88%.
  - The other questions: 17% / 38%.
  - This set is harder than the old 59-question set (27% / 51% keywords). The most likely reason is
    coverage: only 72% of answers are anywhere in the top 30, against about 90% before.

## 2026-11-26 (night): benchmark v1 complete; first baselines (dev split, 221 questions)

- **Benchmark v1:** 702 questions: fresh 308 (8 repos), swe 220 (10 repos), poly 174 (8 JS/TS repos incl. vscode,
  material-ui, three.js). Dev 221 / test 481.
  - Index sizes, unique implementation texts across each repo's snapshots: vscode 188k, n8n 153k, material-ui
    110k, sympy 75k, the rest under 35k.
  - Embedding speed on the M5 (fp16, max length 1024): granite-small about 80 texts/s, so all 750k texts take
    about 2.6 h. Qwen3 would take about 15 h, so it is deferred and kept as a reference only where affordable.
- **Keywords (BM25 + path prior), dev:**

  | Set | acc@1 | acc@5 | cov@30 | cov@100 |
  |---|---|---|---|---|
  | fresh | 19% | 48% | 71% | — |
  | poly | 22% | 39% | — | — |
  | swe | 21% | 37% | — | — |
  | all | 20% | 42% | 67% | 81% |

- **Tiny static model (potion-code):** much weaker here than on the old set. Alone: 10% / 23%. Fused with
  keywords (RRF, w=1): 17% / 41%, still below keywords alone.
  - *Interpretation:* real change requests rarely describe the function's own behaviour. The function that
    changes is often a helper; for example, "track SvelteDate snapshots in reactions" was fixed in `clone`.
- **Negative result, call-graph expansion:** inserting the callees and/or callers of the top 10–20 results after
  each result lowers acc@5 (42% → 34–36%) and cov@30 (67% → 56–63%). cov@100 is unchanged (about 81–82%).
  The neighbours mostly displace better candidates. Dropped.
- **Agent reference (Claude Code Sonnet, Read/Grep/Glob only, same "what has to change" prompt):** first 23 of 45
  sampled dev questions, 74% / 87%, about $0.10 and 10 s per search.
  - The other 22 runs failed: `git archive` refuses partial clones, so exports are now written blob by blob.
    Rerunning.
  - *Interpretation:* the old "agent = 100%" figure came from easy, code-derived questions. On real changes the
    target is about 75% top-1.


## 2026-11-26 (19:03 EST): Codex takeover — snapshot isolation and honest denominators

The relay was idle. Preserved Claude's Granite embedding worker (PID 23477); all other inherited jobs had ended.
The Sonnet reference actually completed all 45 sampled dev questions; its log/cache is newer than the prior entry.
The current pass corrects baseline measurement before trying new retrieval settings. No labels or splits changed.

Two integrity bugs were found:
- `BM25` cached precomputed IDF and length normalization across **all** snapshots. Although candidates were
  restricted to the pre-change commit, unrelated later code could still change their scores. It now caches term
  counts and computes IDF/document-length statistics only from the queried snapshot's distinct text keys.
  Regression: adding twenty huge future documents must leave current scores unchanged. Cache format is versioned;
  description contents also enter its signature so newly generated descriptions cannot leave stale lexical scores.
- `run.py` silently skipped queries without model picks: old BM25-30, BM25-100, and expanded-100 results had 220,
  214, and 163 rows instead of 221. It now refuses incomplete pick/query-expansion caches. Picks also carry their
  source/candidate fingerprint, checked during scoring, so changed ranking/source cannot reuse old answers.

`pick.py` bounds snippet characters (line counts do not bound minified code), validates subprocess success and five
unique in-range IDs, checkpoints every success atomically, removes stale entries before refreshing, cancels queued
calls after a failure, and keeps successful in-flight work. A simulated failure/resume test proves only missing
queries are retried. Full keyless suite: 83 passed / 1 existing opt-in slow test skipped; Ruff clean.

Old scripts, runs, and pick caches are preserved in `.work/pre-codex-20261126/`. Benchmark SHA256 is
`f6d26df52699b58b702f230b4439c87aff6a59e2acc39068766b664f578f3ba4`. Snapshot-correct keyword and
expanded-keyword dev runs are underway (`.work/snapshot-baselines.log`); the test split remains unscored this pass.


## 2026-11-26 19:09 EST: corrected dev baselines complete; model refresh paused at quota

Generated `BASELINES.md` with `report_baselines.py`; the script checks full question coverage, compares the same
221 development questions before/after, pairs the agent comparison on the original 45-question sample, and records
SHA256s of its inputs. Snapshot correction: keywords top-1 20.4% → 19.0%, top-5
42.1% → 42.5%; expanded keywords top-1 29.4% → 30.8%, top-5
62.0% → 63.8%. Expanded-keyword coverage@30 is 82.4%. These are development
results, not held-out evidence. The historical all-split fresh-set peek remains disclosed; it was not repeated.

A separate `pick.snapshot-qx-30x40.json` was seeded from the old cache, then checked against current candidates
and bounded prompts. All 221 requests changed; none of the old answers were silently reused. The real CLI attempt
hit the subscription usage limit (resets 9 PM America/New_York): 5 failures, 216 queued calls cancelled, 0
completed. No score was produced for it. The failure message originally exposed only the JSON envelope's trailing
metadata; now it extracts the actual `result` message, tested with a quota response. Do not retry before reset.
No waiting shell or automatic retry was started. Granite worker 23477 remains alive; do not duplicate it.

Validation: 11 focused regressions and full keyless suite 84 passed / 1 existing opt-in slow skip. The earlier
full garbage-key run passed 83 / 1 before the last quota-message test was added; Ruff and Graphify update pass.
The benchmark hash remains `f6d26df52699b58b702f230b4439c87aff6a59e2acc39068766b664f578f3ba4`. Raw outputs and all prior evidence are local under `.work/`.
Known follow-up: `agent.py` still lacks the pick runner's failure/atomic-checkpoint protections; the existing 45
reference rows all have nonempty locations and costs, but harden it before launching any new agent reference run.

## 2026-11-26 (late): Codex's corrections, the small model, and query expansion

- **Codex corrections (accepted):**
  - BM25 statistics now come from the queried snapshot only. Before, they were pooled across snapshots, which
    leaked a little information.
  - Pick results with missing questions are refused. My earlier pick numbers used 220, 214 or 163 of the 221
    questions, so they are superseded.
  - Corrected dev numbers (in `BASELINES.md`): keywords 19.0% / 42.5%; keywords + Haiku expansion 30.8% / 63.8%,
    cov@30 82%.
- **Agent reference (all 45 sampled dev questions):** Sonnet 78% / 87%, $0.087, 12.5 s median. This is the target.
- **granite-small (47M, local, no AI):**

  | Setup | acc@1 | acc@5 | cov@30 | cov@100 |
  |---|---|---|---|---|
  | Alone | 20% | 43% | — | — |
  | + keywords (RRF, w=1) | 28% | 52% | 73% | 89% |

  The RRF fusion is the best fully local setup so far.
- **Query expansion (`qx.py`):** before searching, Haiku guesses up to 20 identifiers/keywords and a short
  snippet, without seeing the code. About $0.002 and 9 s median; the snippet makes it slow.

  | Setup | acc@1 | acc@5 | cov@30 | cov@100 |
  |---|---|---|---|---|
  | granite-small + keywords, expansion on keywords | 36% | 63% | 83% | 94% |
  | Same, with the snippet also embedded (HyDE: average with the query vector) | 40% | 68% | 86% | 94% |
  | Snippet only, dense | 32% | 64% | — | — |

  The fusion weight barely matters (w=0.5/1/2: 39–40% / 66–69%).
  The fresh set (post-cutoff) gains too: 23% / 50% → 34% / 61%, so this is not only memorised SWE-bench.
- **Negative result, index-time descriptions on real change requests.** Tested on the 39 dev questions from the
  three fully described repos (pydantic, vite, excalidraw), with every way of using them: description vector as
  `alt`, description-only vectors, descriptions in keywords (`lexsum`), with and without expansion. No gain
  anywhere: 21–23% / 46–49% against 23% / 49% without descriptions, and 28–31% / 56% against 31% / 56% with
  expansion.
  - They helped on the old code-derived "where is X" questions (+8–15 points top-1). Real requests describe a
    symptom or a feature, not what a function does.
  - The descriptions cost $0.20–0.25 per 1,000 functions here, so n8n alone would be about $38.
  - Dropped. The cheap path needs no index-time AI at all.
- **Terms-only expansion (no snippet):** 3.9 s and $0.0014, against 9 s and $0.0021.
  - Keywords alone: 20% / 54%, cov@30 82% (snippet version: 31% / 64%, 82%).
  - granite-small + HyDE + keywords: 31% / 61%, cov@30 83% (snippet version: 40% / 68%, 86%).
  - Coverage, which caps the pick, is almost the same.
- **First complete pick: keywords + expansion → Haiku picks 5 of the top 30 (40 lines each), all 221 dev:**
  53% / 75% (fresh 48 / 69, poly 44 / 72, swe 68 / 86).
  - Per search: about 3.5 s and $0.0056 for the pick, plus 9 s and $0.002 for the expansion.
  - Agent: 78% / 87%, $0.087.
  - The picker is now the weak link. The answer is in its pool 82% of the time, but it ranks it first only 65%
    of those times.
  - `pick.py` now retries a malformed reply once (one out-of-range id had stopped the run).
- **Picker comparison (dev, 221, 30 candidates × 40 lines):**

  | Pool | Picker | acc@1 | acc@5 | Pick cost | Pick time |
  |---|---|---|---|---|---|
  | keywords + expansion | Haiku | 53% | 75% | $0.0056 | 3.5 s |
  | granite-small + HyDE + keywords + expansion (cov@30 86%) | Haiku | 53% | **80%** | $0.0047 | 3.4 s |
  | keywords + expansion | Sonnet | **64%** | 80% | $0.080 | 3.5 s |

  - A Sonnet pick costs about as much as the whole Sonnet agent ($0.087, 78% / 87%), so it has no cost advantage.
  - Haiku is the economical picker. Whole pipeline: about $0.007 and 12 s through the CLI (expansion 9 s + pick
    3.5 s; terms-only expansion would make it about 7 s).
- **SweRankEmbed-Small / CodeRankEmbed:** published small embedders (137M) trained for issue → function
  localization. The paper reports SweRankEmbed-Small above Claude-3.5 agents on SWE-bench-Lite Func@10.
  - Not run: the models need `trust_remote_code` (custom nomic-bert code from the Hub), which the session's safety
    check refused. Pending the human's decision.
  - Revisions are pinned in `embed.py`.
- **Local reranker study, setup:**
  - *Training data:* 2,864 training requests mined from 16 repos that are never in the benchmark (aiohttp, rich,
    textual, poetry, pip, scrapy, celery, httpx, eslint, vue core, nest, astro, TanStack query, hono,
    react-router, SvelteKit). Commits run Mar 2022 – Jul 2026, before the fresh window; written to
    `.work/bench/train.jsonl`, and the benchmark file hash is unchanged.
  - *Groups:* changed functions are positives; the other keyword top-50 are hard negatives (`ce_data.py`).
  - *Zero-shot baseline:* `gte-reranker-modernbert-base` reranking the local pool's top 30 lowers 28% / 52% to
    22% / 45%. Off-the-shelf rerankers don't understand "the code to change".
  - *Training:* fine-tuning with a listwise loss (`ce_train.py`, 1 positive vs 15 negatives, 384 tokens, 1 epoch).
- **SweRank, approved by the human:**
  - Its auto_map loads modeling code from Snowflake/snowflake-arctic-embed-m-long (rev 92d97331, cached).
    Reviewed it: torch/einops/transformers imports only, no network or exec calls. Runs with
    `uv run --with einops`, which adds no project dependency.
  - Mac speed while sharing the GPU with training: 18 texts/s, so 750k texts would take over 11 hours. Moving the
    heavy GPU work to the lab cluster (human offered; VPN needed).
  - `export_texts.py` writes a 257 MB export, and `remote/embed_remote.py` produces vectors in `embed.py`'s exact
    format.
- **More picker pools (Haiku, dev 221):**
  - Fast terms-only expansion pool (cov@30 83%), 30 × 40 lines: 52% / 74%. The whole pipeline takes about 7.3 s
    and $0.006, against about 12.5 s for the snippet version.
  - Snippet/HyDE pool, **50 candidates × 20 lines**: **56% / 80%**, cov@50 about 89%, $0.0049 and 3.5 s per pick.
    Best Haiku result so far: more candidates with shorter snippets beat 30 × 40 at the same cost.
- **100 candidates × 10 lines (HyDE pool, Haiku):** 57% / 80%, $0.0059. The Haiku pick plateaus at 56–57% top-1
  whether it sees 50 or 100 candidates.
- **Mac training speed** (M5 GPU via MPS, 16 pairs × 384 tokens per step, measured alone):
  gte-reranker-modernbert-base takes 2.7 s/step, about 2 h per epoch. ms-marco-MiniLM-L12 (33M) takes 0.8 s/step,
  about 36 min per epoch.
  - The first ModernBERT run was stopped after about 70 min without a progress line; it had shared the GPU with
    the SweRank test.
  - MiniLM is training on the Mac for an early signal; ModernBERT goes to the cluster.
- **Negative result, trained small reranker (MiniLM-L12, 33M, 1 epoch on the Mac, 43 min):**
  - Validation acc@1 rose from 21% to 35%.
  - On dev it reranks the local pool to 17% / 36%, against 28% / 52% with no reranking (zero-shot: 15% / 34%).
  - It is about level on fresh (25% / 48% vs 23% / 50%) and fails on long issue reports (poly 7% / 20%). The
    training requests are short commit subjects, and its 512-token window is mostly taken up by the issue text.
  - The larger ModernBERT run (2 epochs, 512 tokens) is queued on the cluster.
- **How strict is exact-function grading? (`judge.py`)**
  - *Method:* on the 45 agent-sample dev questions, a blind Sonnet judge saw each "wrong" top-1 answer next to the
    developer's real diff. It answered whether that function is a reasonable place to start: one the developer
    changed, or one a competent developer would reasonably change or open first.
  - *Results:*

    | System | Exact top-1 | Misses | Misses judged reasonable | Lenient top-1 |
    |---|---|---|---|---|
    | Agent (Sonnet) | 78% | 10 | 8 | **96%** |
    | Pipeline (granite + HyDE + expansion + Haiku pick, 50 × 20) | 58% | 19 | 11 | **82%** |

  - *Typical "reasonable" misses:* the caller one step above the fix, or a chunk that contains the fixed nested
    function.
  - *Caveats:* the judge is a Claude model, and "open first" is a lenient bar. It cost $0.72 for 24 verdicts.
  - *Conclusion:* exact grading understates everyone by about 20 points. The real gap is about 96% vs 82%.

## 2026-11-27 (overnight, Claude)

- **One AI call instead of two (no expansion; Haiku picks 5 of the no-AI pool's top 50 × 20 lines, `pick=g0-50x20`):**
  52% / 73% on dev 221 (fresh 48 / 70, poly 46 / 69, swe 61 / 82).

  | Pipeline | acc@1 | acc@5 | Cost | Time |
  |---|---|---|---|---|
  | No-AI pool → Haiku pick (1 call) | 52% | 73% | $0.0047 | ~3.5 s |
  | Expansion + HyDE pool → Haiku pick (2 calls) | 56% | 80% | $0.0070 | ~12.5 s |

  - Most of the latency is the expansion call, which writes a snippet (9 s median).
  - The fixed cost of one `claude -p` call is about 2.1 s and $0.0009 (measured with a trivial prompt). The CLI
    sends about 20k tokens of default context each time.
  - Dropping the expansion costs 4 points top-1 and 7 points top-5, and saves about 70% of the time.
- **One call, more candidates (no-AI pool top 100 × 10 lines, `pick=g0-100x10`): 54% / 79%** (fresh 48 / 76,
  poly 54 / 76, swe 62 / 85). $0.0059 and 3.5 s median per pick.
  - About equal to the two-call pipeline (56% / 80%, $0.007, 12.5 s), at less than a third of the time.
  - The no-AI pool's recall at 100 (89%) is close to the expanded pool's (94%). Once the picker sees 100
    candidates, the expansion call adds little.
  - **New best efficiency point:** one Haiku call, about 3.5 s, about $0.006, 54% / 79%.
- **Judge on the one-call pipeline** (`g0-100x10`, same 45 agent-sample questions): exact top-1 51%. Of 22
  misses, 14 were judged reasonable, so **lenient top-1 is 82%**, the same as the two-call pipeline (82%).
  - Agent: 96%.
  - Under fair grading, the expansion call buys nothing at top-1.
- **Reasoning before the answer (`think=1`: a few sentences, then the JSON), no-AI pool 50 × 20: 57% / 74%**,
  against 52% / 73% without it (fresh 55 / 70, poly 48 / 70, swe 65 / 82).
  - $0.0050, 4.9 s median, 772 output tokens median.
  - Top-1 is the best of any Haiku pick so far, with one call. The pick's in-pool ordering was the weak link, and
    a little reasoning fixes part of it.
- **Reasoning + 100 × 10, one call (`pick=g0-100x10-think`): 57% / 81%** (fresh 54 / 75, poly 48 / 83,
  swe 68 / 86). $0.0062 and 5.0 s median per search.
  - Best Haiku configuration so far: it matches or beats the two-call pipeline (56% / 80%, 12.5 s) with no
    expansion call.
  - With 221 questions, ±3 points is noise.
- **SweRankEmbed-Small (137M, embedded on the PACE cluster, free queue), dev 221:**

  | Pool | acc@1 | acc@5 | cov@30 | cov@100 |
  |---|---|---|---|---|
  | granite-small dense | 20% | 43% | 71% | 85% |
  | SweRank dense | 27% | 49% | 76% | 89% |
  | granite-small + keywords (RRF) | 28% | 52% | 73% | 89% |
  | SweRank + keywords (RRF) | 27% | 52% | 79% | 92% |
  | SweRank + granite + keywords (RRF) | 28% | 52% | 80% | 93% |

  - As a lone embedder, SweRank beats granite-small on every set, including the post-cutoff fresh set
    (25% / 43% vs 16% / 40%), so this is not only SWE-bench memorisation.
  - Once keywords are fused in, the top-5 gain is gone. Only recall improves (cov@100 89% → 92–93%).
  - Its value is a better pool for the picker.
- **Pick over the SweRank + granite pool (reasoning, 100 × 10): 58% / 80%**, against 57% / 81% for the granite
  pool. $0.0065, 5.0 s.
  - The gain is all on SWE-bench: swe 75 / 92 (granite pool 68 / 86), fresh 52 / 74 (54 / 75), poly 48 / 76
    (48 / 83).
  - SweRank was trained on SWE-bench-style issue data, so this could be distribution match or contamination. It
    does not carry to the post-cutoff fresh set.
  - **Decision:** keep granite-small, which is 3× smaller and needs no remote code. SweRank is not worth its
    extra cost here.
- **Negative result, cluster-trained ModernBERT reranker** (`gte-ft2`: gte-reranker-modernbert-base, 2 epochs,
  512 tokens, 15 hard negatives, about 24 min on an L40S in the free queue):
  - Validation acc@1 on held-out training requests rose from 35% to 52% (MiniLM: 21% → 35%).
  - Reranking the no-AI pool's top 30 on dev gives 25% / 53%, against 28% / 52% with no reranking
    (fresh 25 / 51, poly 19 / 46, swe 30 / 61). That is far better than MiniLM (17% / 36%) but still no gain.
  - **Conclusion:** at this data size (2.7k requests), a local reranker does not beat the first stage. The
    "find the code to change" judgement still needs an LLM. More, issue-style training data would be the next
    try, but that is a project of its own.
- **Usage limit at about 01:50–02:40:** the 5-hour plan limit hit mid-run.
  - The pick script failed safely; nothing was cached.
  - The agent script had cached 10 limit errors as empty "found nothing" answers (all poly, 1–7 s each). They
    were removed and rerun, and `agent.py` now refuses to cache an error reply. The dev agent cache had no empty
    answers.
- **CodeRankEmbed (137M) on dev:** 22% / 43% alone, 25% / 48% fused with keywords, against granite-small fused
  28% / 52%. Dropped.
- **Agent latency, corrected:** the Sonnet agent's median wall time is 12.5 s on dev and 11.6 s on test (mean 15.7 /
  14.3 s), not the ~90 s assumed in chat. The one-call pipeline (about 5 s) is about 2.5× faster, not 18×. The
  cost gap (about 18×) is the real advantage.
- **TEST: Agent baseline (Sonnet, 45 sampled = 15 per set): 89% / 96%** (fresh 87 / 93, swe 87 / 93,
  poly 93 / 100). $0.116, median 12 s. This is higher than dev (78% / 87%); with 45 questions, about ±5 points is
  noise.
- **TEST: one-call pipeline (frozen), all 481: 54% / 75%** (fresh 50 / 73, poly 52 / 74, swe 62 / 79).
  - all@5 56%, MRR 0.64; right file first 78%, in the top 5 91%.
  - $0.0062 and 5.2 s median per search.
  - Dev was 57% / 81%. The gap follows recall: the test pool's cov@100 is 85% (dev 89%).
- **TEST: judge (the 45 agent-sample test questions):**
  - Agent: exact 89%, 3 of 5 misses reasonable → **lenient 96%**.
  - One-call pipeline: exact 64% on this sample, 10 of 16 misses reasonable → **lenient 87%**.
  - Over dev + test (90 questions), lenient top-1 is agent 96% vs pipeline about 85%.
- **Bug found and fixed: rankings were not reproducible across processes.**
  - Scoring the two-call test run failed the pick-integrity check ("stale candidates") on a different question
    each time.
  - *Cause:* `BM25.scores` summed float32 terms in `set()` order, and string-set order changes with Python's
    per-process hash seed. Last-bit differences flipped near-tied candidates, in about 1 question in 481 per run.
  - *Fix:* sum in sorted token order (`index.py`).
  - *Test:* `test_bm25_scores_are_identical_across_hash_seeds` runs the scorer under 6 hash seeds. It fails without
    the fix.
  - *Effect on results:* noise-level, but every reported pick cache was refreshed under the fixed ranking (only
    questions whose candidate list changed were re-asked), and every configuration in `RESULTS.md` was
    rescored.
  - The integrity check Codex added is what caught this.
- **TEST: two-call pipeline** (Haiku expansion + HyDE pool → Haiku pick 50 × 20, `pick=gh-50x20`): **59% / 81%**
  (fresh 56 / 77, poly 57 / 82, swe 66 / 85); right file first 79%, in the top 5 91%.
  - It beats the frozen one-call pipeline (54% / 75%) on test. Paired sign test: top-1 55 vs 31 questions won,
    p = 0.013; top-5 44 vs 17, p = 0.001.
  - On dev they were tied (56% / 80% vs 57% / 81%). Dev's no-AI pool had unusually high recall (cov@100 89%; test
    85%), while the expanded pool holds at 94–95% on both.
  - **Lesson:** 221 dev questions cannot resolve a 5-point difference. The dev-based choice of the one-call
    pipeline was wrong. Both are reported. The test split was used for these two frozen configurations only, and
    no further tuning was done on it.
  - All rankings were rescored after the determinism fix; the numbers are unchanged.
- **Dev only: expansion + reasoning pick 100 × 10 (`pick=gh-100x10-think`): 59% / 83%** (fresh 52 / 78, poly 46 / 80,
  swe 79 / 92). Best dev result so far. Not scored on test, which already informed the choice; it is the
  candidate for a new held-out set.
- Two-call pipeline on test: median 8.7 s and $0.0063 per search (expansion + pick). Its judge result on the 45
  test-sample questions is exact 67% → lenient 82% (one call: 64% → 87%; agent: 96%).

### Morning summary (2026-11-27)
- **Test split scored** (481 questions; agent on 45): one call 54% / 75%, two calls 59% / 81%, agent 89% / 96%.
  - Fair grading: pipelines 82–87%, agent 96%.
  - Cost per search: $0.006 vs $0.116. Time: 5–9 s vs 12 s.
  - Full table in `RESULTS.md`.
- **What worked tonight:** a single pick over 100 candidates, and asking the picker to reason briefly first.
- **What didn't:** SweRank, CodeRank, and the cluster-trained ModernBERT reranker. A local reranker still cannot
  replace the LLM pick.
- **Honest misses:**
  - The dev-chosen one-call pipeline lost to the two-call one on test. Dev is too small for 5-point decisions.
  - The agent is faster than assumed (12 s median), so cost, not speed, is the pipeline's real advantage.
- **Fixed:** a ranking reproducibility bug (keyword-score summation order), and limit errors being cached as
  answers.


## 2026-11-27 — Codex independent review and proposed next experiments

User asked for an assessment of Claude's current experiment and realistic next steps for accuracy, speed, and cost.
Read HANDOFF, RESULTS, PLAN, the full recent notebook, DEVLOG, the implementation queue, and the relevant scorer,
picker, judge, agent, and reranker code. Used Graphify first. No model calls, training jobs, new retrieval settings,
new test evaluations, product changes, or paid cluster work were launched. The relay is idle.

### Evidence independently checked

Recomputed existing result files only; the local audit is `.work/review-20261127.json`. All four inspected test
files have exactly the same 481 IDs; benchmark SHA256 is still `f6d26df52699b58b702f230b4439c87aff6a59e2acc39068766b664f578f3ba4`.
- One call: 262/481 exact top-1, 361/481 top-5; mean reported cost $0.006166;
  median model-call wall time 5.16s.
- Two calls: 286/481 exact top-1, 388/481 top-5; mean reported cost $0.006296;
  median sum of model-call wall times 8.74s.
- Paired gains reproduce: top-1 55 wins / 31 losses, two-sided sign-test p=0.01267; top-5 44 / 17, p=0.000730.
- Same 45-question test sample: agent 40/45 (88.9%), one call 29/45 (64.4%), two calls 30/45 (66.7%). The full-set
  pipeline 59% and sampled agent 89% are not a same-question comparison; the matched gap remains substantial.
- Expanded retrieval puts a gold function in its top 50 for 430/481 questions and top 100 for 457/481.
  On 144/481 questions, gold is in the actual 50-candidate pool but the picker misses top-1.
  On 92/481, its first function is wrong but its first file is correct. These are
  opportunities for better selection/context, not guaranteed recoverable errors.

### Assessment

Another bounded research round is justified. The clearest accuracy hypothesis is better evidence for the picker:
`prompt_for` takes each candidate's first N lines, clipped again by a character budget. It does not select the
query-relevant body. A signature followed by a long docstring can use much of that allowance. Test better excerpts
and a short second inspection of a few finalists before spending on another model sweep. A hierarchical approach
has precedent in Agentless (files → elements → exact locations), but its results do not predict a gain here:
https://arxiv.org/html/2407.01489v2#S3.SS1

Speed/cost have a separate opportunity: the experiment launches the full Claude Code wrapper for each inference.
A custom `--system-prompt` is supported by both installed `claude --help` and the official docs; test a minimal,
task-specific prompt for the tool-free picker/expander, keeping permission controls and model settings unchanged.
Measure actual token use, cache state, quality, and wall time; do not assume the full reported fixed overhead is
removable. `--bare` is NOT a subscription-compatible shortcut: installed help and official docs say it does not
read OAuth/keychain credentials and requires API/provider credentials. Direct API timing is a separate optional
experiment, not a prerequisite or a default change.
Sources: https://code.claude.com/docs/en/cli-reference#system-prompt-flags and
https://code.claude.com/docs/en/headless#start-faster-with-bare-mode

A measured fallback to a stronger reader could trade some cost advantage for accuracy. For illustration only,
calling the current agent on 20% of queries after the two-call pipeline gives $0.00630 + 0.20 × $0.11608 ≈
$0.0295/search (nominal API-price equivalent). Whether a routing rule can identify those hard queries is untested;
do not assume self-reported model confidence is calibrated. This is not evidence of an achieved accuracy level.

Pause broad description generation and additional embedding/reranker training for now. The tested local rerankers
failed on this setup, not all possible local models: about 2.7k short commit requests, 384–512-token paired windows,
and 40-line code prefixes leave distribution/context confounders. More training would be a separate research bet.
There is no current evidence supporting 90% exact top-1 with a tiny fully local model on this task.

### Reporting issues to resolve before stronger claims

1. RESULTS' uncertainty is too narrow if intended as 95% intervals. A query-level Wilson interval for two-call
   top-1 is 55.0–63.8%; agent 40/45 is 76.5–95.2%. Queries share repos, so
   these independent-query intervals may themselves be optimistic; paired, repo-aware uncertainty is preferable.
2. The 82–87% judge figure means a reasonable starting point on 45 sampled questions, not exact-function accuracy
   on all 481. Keep it secondary and independently review a sample of the judge's decisions.
3. Costs are CLI estimates, not subscription charges or measured end-to-end agent savings. Official docs explicitly
   call them client-side estimates: https://code.claude.com/docs/en/headless#basic-usage
   Timing excludes some local work (query preparation/retrieval/model loading; the agent excludes snapshot export).
   The printed local '<0.1s' is not accompanied by timing in the scored run JSON. Measure cold/warm p50/p95 properly.
4. `pick.ask` retries a malformed response but returns only the successful attempt's cost/time. Fix accounting so
   the full retry cost/time survives, with an invalid-then-valid regression. Frequency may be low; the exact impact
   on existing published totals cannot be recovered from those caches alone.
5. `RESULTS.md` says the benchmark hash is pinned in PLAN, but PLAN does not contain it; it is in BASELINES/LOG.
   The report's 'every decision on dev' wording should also acknowledge the early fresh all-split peek recorded
   above. A fresh holdout is appropriate. Recent commit dates do not by themselves prove exclusion from the
   actual deployed models' training; qualify the post-cutoff claim unless model versions/cutoffs are verified.
6. The current task is change localization ('which function must change'), which is narrower than general code
   navigation. An 18× cheaper standalone lookup does not establish cheaper complete coding tasks. The previous
   real-task A/B found only 3–7% savings; it remains relevant to the product decision.

### Proposed research queue — recommendations, not started

| Work | Difficulty | Done condition / verification | Expected scope |
|---|---|---|---|
| R1: repair measurement and report claims | Simple–medium | Count all attempts; invalid-then-valid accounting test; generated same-question tables; actual model IDs and query/repo-aware intervals; separate warm/cold timings and index cost | pick.py, research reporting, tests; no product metric change |
| R2: reduce inference-wrapper overhead | Simple | Same fixed dev prompts, model, candidate lists, and output contract; interleaved repeated timing runs with cache state recorded; report accuracy, tokens, p50/p95 | research-only picker/expander invocation |
| R3: improve excerpt selection | Medium | Compare prefixes with signature + query-relevant body windows at the same candidate/text budget; no gold-informed excerpt selection; dev before/after including per-set misses | research prompt construction and tests |
| R4: inspect finalists before deciding | Medium–hard | Bounded read-only pass over 3–5 candidate functions/files and nearby definitions; initially measure the pass itself, then try conditional use only if it helps; log all calls and total cost | separate research workflow, no product graph adapter |
| R5: confirm a frozen choice on fresh data | Medium | Predeclare one selected configuration and comparators; new repos preferred over a narrow four-day date window; enough questions for paired uncertainty, same queries for agent reference; never tune on this holdout | separate benchmark version and generated report, requires chosen research scope |
| R6: repeat the real-task value test if localization improves | Medium–hard | Plain agent vs agent using search at equal success; count total task tokens/cost/time including fallbacks, amortized indexing and re-reading; use the previously agreed 25% savings bar | existing A/B harness; no shipping/default change |

Priority: R1–R3 first, R4 only as the main accuracy hypothesis, R5 after freezing the winner, R6 before productizing.
Proposed practical targets, NOT amended G1 criteria: at least a 5-point paired exact top-1 gain without an increased
mean search budget, or at least 25% lower end-to-end latency at comparable accuracy. Report uncertainty rather than
calling a small noisy difference a win. If the focused pass cannot move either outcome, publish the findings and
choose whether the honest existing tool is worth maintaining; do not keep training indefinitely.

For user acceptance after a chosen round: regenerate the comparison from caches; inspect several recovered and
regressed requests with source locations; repeat cold and warm timing from a clean process; check failed-call costs
are retained; run one ordinary coding task in each A/B arm and compare final correctness plus the complete usage
trace. Any eventual optional LLM query mode still requires the separate product decision recorded in HANDOFF.


## 2026-11-27 (day) — Claude Code: testing Codex's proposals (R1–R5)

User asked to test Codex's review "and push it as far as possible". Dev only until the holdout; every model is Haiku.

### R2: lean CLI calls (lib.claude, `lean=1`)
- Fixed context per tool-free `claude -p` call, tiny prompt (scratchpad overhead test, 3 interleaved reps):
  - default (`--setting-sources user`): ~21.5k input tokens (4k written + 17.5k cached), $0.0009, ~2.1 s.
  - `--system-prompt <short>` alone: ~18.4k. `--strict-mcp-config --disable-slash-commands`: ~3.8k.
  - all of those + `--setting-sources ""`: **~1k tokens, $0.0002, ~1.4 s** (API ~0.75 s). Login still works.
  - Side finding: with user settings, my own plugins/hooks reach the experiment calls (one variant answered
    "OK\n\nSkipped: nothing"). Lean mode removes that contamination.
- Real pick prompt (gh-100x10-think, same prompts, dev 221): $0.00616 → **$0.00533** (−13%); output 786 → 576
  tokens; acc@1 59.3% → 56.1%, acc@5 82.8% → 82.4% (+11/−18, p=0.27). See the noise floor below: not a real loss.

### Noise floor (the most important finding today)
An identical rerun of gh-100x10-think (same prompts, default calls) scored **54.3%** acc@1 vs 59.3% (+11/−22,
p=0.08); the two runs agree on the top answer for only 165/221. **A single dev pick run swings by ~5 points by
sampling alone.** Overnight dev decisions smaller than that (think +3, 100x10 vs 50x20, qx-on-dev) were within noise;
the dev-only "best" 59% / 83% was partly a lucky draw (mean of 4 near-identical runs: ~57%). acc@5 is stable (82–83%).
Voting over 2–4 runs (reciprocal-rank Borda, offline from caches) does not help: 55–61%, around the single-run mean.

### R3: focused excerpts (`focus=1`)
Same 10-line budget: the first line, the signature, and the lines with the most query-term weight (idf from the
snapshot's keyword index; query + qx terms + qx snippet; never gold) with neighbours, "..." for gaps. Note: the index
prepends a dedented docstring to many Python chunks, so line 1 is often not the signature; the excerpt finds it.
Lean + focus: 59.7% / 82.8% vs lean 56.1% / 82.4% (+18/−10, p=0.19). Within the noise floor: no evidence either way.

### R4: finalist pass (finalists.py)
After the pick, one more Haiku call reads the full code (≤150 lines, ≤8k chars each) of the pick's top 5, reasons in
≤4 sentences and re-orders them. Changes acc@1/MRR only. Dev, base gh-100x10-think:
**acc@1 59.3% → 66.5% (+28/−12, p=0.017)**; fresh 52→59, poly 46→61, swe 79→80. Cost +$0.0021, +~5 s (≈890
output tokens of reasoning; measured under concurrent runs). Of the base's 90 dev misses, 52 had gold at ranks 2–5
(the ceiling for a re-order), 25 at 6–100, 13 outside the pool.
- Robustness (dev, all lean finalists, base pick → + finalist, acc@1):
  - gh-100x10-think 59.3 → 66.5 (reasoning finalist) / → **70.1 (no-reasoning finalist, +35/−11, p=0.001)**.
  - gh-100x10-think-rep (the unlucky 54.3 rerun) → 68.3 (+36/−5, p<0.001).
  - gh-50x20 (no visible reasoning, the test winner) 55.7 → 66.1 (+28/−5, p<0.001).
  - Four finalist runs land at 66–70% (mean ~68%) whatever the base draw: the finalist removes most of the pick's
    sampling noise. acc@5 is unchanged by construction (82–83% for the 100-pick, 80% for the 50-pick).
- Hidden thinking: every Haiku call so far used adaptive extended thinking (cache usage `thinking_tokens`): pick
  400–600, finalist ~690 even with "Output only JSON". It is the main latency term (~3–4 s per call). Not switchable
  from the CLI: `MAX_THINKING_TOKENS=0`, `--settings '{"alwaysThinkingEnabled": false}'` and `--effort low` all still
  think 450–800 tokens on a real finalist prompt (trivial prompts think 0). The visible "reason first" text is
  therefore redundant; no-reasoning finalists are as good and ~0.8 s faster.

### R5: held-out set (benchmark v1 holdout)
- 8 repos never used for any decision: ansible, sqlalchemy, wagtail, streamlit (Py; streamlit also TS), playwright,
  nuxt, vitest, react (JS/TS). mermaid-js was dropped before building: it only has merge commits on first-parent.
  `clone_hold.sh`; `build.py hold` (same mining as the fresh set, 2026-08-01..2026-11-26, ≤40 per repo, ≤3 gold).
- **303 questions**, all split "hold", in `.work/bench/holdout.jsonl`, SHA256
  aa8722b6c2455f2cbb08ea6c5554d5aacdb718f8d2409a17beb43d7243e2e8b3. Benchmark v1 file unchanged (f6d26df5…).
- HyDE embedding is now append-only (re-embedding in new batches would shift old vectors and stale every pick cache).
- Sonnet finalist (lean, no visible reasoning, k=5) on gh-100x10-think: **75.1% acc@1** (+40/−5 vs the pick;
  +14/−3 vs the Haiku finalist, p=0.013). $0.0237 per call, p50 3.0 s (Sonnet thinks ~210 tokens; Haiku ~690).
  It reaches 91% of the re-order ceiling (acc@5 82.8%).
- Ceiling if the finalist sees more (offline, dev): top 5 82.8%, top 8 85.5%, top 10 87.3%, top 15 89.1%; same-file
  pool functions 85.1%; whole top-1 file 86.0% (median 27 functions).
- Haiku finalist choosing 5 of 10: 67.9% / 84.2% vs 70.1% / 82.8% (+7/−12, n.s.), $0.0035. No gain; not pursued
  (a Sonnet k=10 dev run would cost ~$9; skipped).

### Holdout predeclaration (written before any holdout score was computed or seen)
Spec S = `model=granite-r2-small hyde=haiku fuse=rrf w=1 prior=1 qx=haiku` (qx cache `haiku`, default calls).
Frozen, scored once on split "hold" (303):
- H0 keywords `fuse=bm25 prior=1`; H1 local `model=granite-r2-small fuse=rrf w=1 prior=1`.
- H2 two calls, the frozen overnight test winner: `S pick=gh-50x20` (default calls, n=50 lines=20).
- H3 the overnight dev candidate: `S pick=gh-100x10-think` (default calls, n=100 lines=10 think=1).
- **H4 primary new config:** H3 + Haiku finalist, lean, no visible reasoning, k=5 (`fin5nt` settings).
- H5: H3 + Sonnet finalist, same settings (the "stronger reader" trade-off).
- Agent reference: agent.py `model=sonnet split=hold per_set=60` (60 questions by hash), unchanged agent setup.
Primary claims to test: H4 vs H2 paired acc@1 (target ≥ +5 points); H5 vs H4; all on the agent's 60 questions.
Nothing is tuned after this; any new idea needs another held-out set.


## 2026-11-27 — Codex takeover after the day-run quota limit

The user asked to continue Claude's active work. HANDOFF was stale; the latest notebook, uncommitted scripts,
logs, and caches identify the new 303-question holdout confirmation as the active task. Preserved all of Claude's
work and its exact H0–H5 predeclaration. No relay or research workers were still running at takeover.

- Verified both pinned benchmark hashes; all 303 query expansions, query/HyDE vectors and source vectors exist.
  Holdout repositories are disjoint from benchmark v1 AND the reranker training repos. A read-only preflight
  prepared 100 candidates for every question without scoring labels or making model calls.
- Agent reference has 51 of the frozen 60 answers; the other nine failed at the 5-hour limit, reset 4 PM Eastern.
  All holdout pick/finalist caches were empty. The old `agent_hold.log` printed a 51-question score despite failure;
  that partial result must not enter a comparison.
- Completed H0/H1: keywords 72/303 top-1 (23.8%), 147/303 top-5 (48.5%); local hybrid
  83/303 top-1 (27.4%), 164/303 top-5 (54.1%). Output: `.work/hold-confirmation/local.log`.
  No settings changed after these frozen scores.

Fixed two remaining integrity gaps without altering inference settings or metrics:
1. `agent.py` now collects completed requests in the main thread, checkpoints each success atomically, cancels
   pending calls after failure, and exits unsuccessfully before reporting if any requested question is missing.
   The prior threaded writes could overwrite a newer cache, and quota failures still produced a partial headline.
   A failure/resume regression verifies successful calls survive and only missing questions run again.
2. `compare.py` now requires identical nonempty question sets instead of silently intersecting them. Its note now
   correctly says both Wilson intervals and the sign test assume independent questions; shared repos affect both.

Added `confirm_holdout.py`: a single, locked, resumable coordinator for the exact frozen agent/pick50/pick100/
Haiku-finalist/Sonnet-finalist/scoring sequence. Each stage logs separately and stops on error. It checks both
benchmark hashes and the source manifest before work; it refuses to proceed if research code changes while waiting.
The generated `HOLDOUT.md` is written only after all six 303-question result sets and all 60 agent answers exist.
It checks the finalist's top-five membership, reports the two predeclared paired comparisons, includes every model
stage in cost/time, and separates complete-holdout from same-question agent tables. It labels timing/billing limits.
Tests cover incomplete/duplicate rows, stopped-stage checkpoints, full-stage cost sums, and complete agent comparison.

**Running:** detached supervisor PID 48522, waiting for **4:05 PM Eastern Nov 27** (five-minute margin).
Command: `.venv/bin/python experiments/2026-11-research/confirm_holdout.py --after=2026-11-27T16:05:00-05:00`.
Authoritative status: `.work/hold-confirmation/state.json`. Stage commands are in `plan.json`, source hashes in
`sources.json`, stdout/stderr in `supervisor.log` and per-stage logs. Do not duplicate the job or edit research
Python sources while it is alive. No automatic retry loop after a failed stage: inspect the failure, then rerun
without `--after` to reuse completed caches. If the computer is asleep, it resumes when execution becomes possible.

Verification: 22 research tests; full suite 95 passed / 1 existing opt-in slow skip with API keys unset AND set to
garbage. Ruff, diff check, and Graphify update pass. No new model calls during this interactive pass; the scheduled
calls retain the declared models/prompts. No product/default/dependency changes, paid cluster use, push, or merge.
Takeover sources are under `.work/hold-confirmation/takeover/` for reviewing Codex's delta separately from Claude's.

Follow-up observation (not changed or used by frozen holdout): `focus_weights` uses union-of-snapshots document
frequencies, despite the focus-excerpt notebook saying snapshot-only. Frozen H0–H5 all use `focus=0`; their evidence
is unaffected. Correct that before any later focus-excerpt experiment and invalidate its prompt caches.


## 2026-11-27 16:32 EST — frozen holdout confirmation COMPLETE

The scheduled coordinator completed all six stages successfully at 21:32:41 UTC (4:32 PM Eastern), then exited.
All H0–H5 configurations have exactly 303 holdout results; the agent reference has all 60 predeclared answers.
The report was regenerated without model calls and reproduced byte-for-byte; scheduled source hashes still match.
Generated report: `experiments/2026-11-research/HOLDOUT.md` (authoritative numbers, uncertainty, and caveats).

The primary H4-versus-H2 observed +5-point target was met: +9.2 percentage points, 47 wins / 19 losses,
query-level two-sided sign-test p=0.0008. H5 beats H4 by 6.9 points, 25 wins / 4 losses, p=0.0001.
This compares the frozen configurations; it is not a product G1 pass. Their absolute accuracy is lower on these
new repositories than on dev, reinforcing the value of the held-out check. The generated full and paired tables
are reproduced below so this checkpoint does not depend on earlier chat summaries.

| Configuration | N | Exact top-1 (95% Wilson) | Top-5 | All targets@5 | Mean model cost estimate | Median recorded model time |
|---|---:|---:|---:|---:|---:|---:|
| H0 keywords | 303 | 23.8% (19.3%–28.9%) | 48.5% | 33.7% | $0.00000 | not measured |
| H1 local hybrid | 303 | 27.4% (22.7%–32.7%) | 54.1% | 37.3% | $0.00000 | not measured |
| H2 expansion + pick 50 | 303 | 49.5% (43.9%–55.1%) | 71.6% | 50.2% | $0.00529 | 8.45s |
| H3 expansion + pick 100 | 303 | 51.2% (45.5%–56.7%) | 71.6% | 51.2% | $0.00631 | 10.30s |
| H4 + Haiku finalist | 303 | 58.7% (53.1%–64.1%) | 71.6% | 51.2% | $0.00750 | 14.51s |
| H5 + Sonnet finalist | 303 | 65.7% (60.2%–70.8%) | 71.6% | 51.2% | $0.02545 | 13.25s |


| Configuration | Top-1 | Top-5 | Mean model cost estimate | Median recorded model time |
|---|---:|---:|---:|---:|
| H0 keywords | 28.3% | 41.7% | $0.00000 | not measured |
| H1 local hybrid | 23.3% | 51.7% | $0.00000 | not measured |
| H2 expansion + pick 50 | 48.3% | 68.3% | $0.00533 | 8.45s |
| H3 expansion + pick 100 | 45.0% | 66.7% | $0.00640 | 10.38s |
| H4 + Haiku finalist | 53.3% | 66.7% | $0.00758 | 14.45s |
| H5 + Sonnet finalist | 61.7% | 66.7% | $0.02523 | 13.27s |
| Sonnet agent | 78.3% | 86.7% | $0.14313 | 13.00s |


Accuracy improved. The finalist pipelines retain lower estimated model cost than the agent, but their recorded
model time is comparable to or slower than the agent on the same sample. These timings exclude local work and
were collected under varying concurrency; they do not establish end-to-end speed. Full-task savings remain unproven.
No further tuning was done on this holdout. No jobs remain. Product defaults, schema, dependencies and G1 are
unchanged; no push or merge. The next action is a human direction decision, not another autonomous tuning sweep.


## 2026-11-27 evening — Claude Code resumes after the quota reset

- Read Codex's takeover entries and `HOLDOUT.md`. The frozen plan matches the predeclaration exactly. Recomputed
  the holdout comparisons from `.work/runs/*.hold.json` with `compare.py`: identical numbers (H4 vs H2 +47/−19;
  H5 vs H4 +25/−4; H3 vs H2 +32/−27, p=0.6).
- Remaining holdout misses for H5 (analysis only; no tuning on the holdout): 199 hit; 18 at ranks 2–5; **58 in the
  pool at 6–100 that the Haiku pick did not pass on**; 28 outside the pool of 100. Holdout top-5 is 71.6% vs dev 83%:
  the first pick, not the re-order, is now the bottleneck. Per repo (H5 top-1): ansible 31/35, sqlalchemy 22/28,
  wagtail 29/40, streamlit 27/40, nuxt 26/40, vitest 24/40, playwright 22/40, react 18/40.
- Correction to the focus-excerpt entry above (Codex): `focus_weights` uses document frequencies over the union of
  the repo's indexed snapshots, not only the queried snapshot. Unused by every frozen config.
- **Clean timing (timing.py n=20, dev prompts, one call at a time, default/lean interleaved; `.work/timing.json`):**
  per-call p50 default → lean: qx 5.70 → 5.55 s; pick100t 5.26 → 5.36 s; pick50 3.49 → 3.73 s; Haiku finalist
  5.68 → 5.76 s; Sonnet finalist 3.87 → 3.46 s. Lean cuts estimated cost 20–35% (qx $0.0018 → $0.0011, pick100t
  $0.0064 → $0.0055, Sonnet finalist $0.039 → $0.025) but not time on real prompts. Local: query+snippet embed
  125 ms, rank 192 ms (p95 946), repo index load 142 ms, embedding model load 4.3 s once.
  End-to-end p50 / p95 (lean): two-call 9.6 / 11.2 s; + Haiku finalist 16.4 / 19.7 s; + Sonnet finalist 14.1 /
  17.0 s; agent 12–13 s (recorded medians). **The finalist pipelines are not faster than the agent; the advantage
  is cost (~4× with Sonnet, ~15× with Haiku).** Hidden thinking + output dominate every stage (qx writes ~950
  tokens incl. ~400 thinking).
- RESULTS.md rewritten around the holdout, with Codex's reporting corrections (hash location, dev peek, training
  cutoff wording, Wilson intervals, lenient grading as secondary, cost/timing scope, task scope).


## 2026-11-29 overnight — Claude Code — diagnostic pass (no model calls), then one predeclared test

Direction: `experiments/2026-11-theory/PEER_REVIEW.md` step 2 (diagnose which evidence each miss needs) and step 3
(one mechanism, prediction first). Owner said to continue on the recommended direction overnight.

**Setup.** The holdout and fresh-commit clones were shallow (history from 2026-07 only); they were deepened to
2024-07-01 (`git fetch --shallow-since`, data only). `experiments/2026-11-theory/diagnose.py` and `dose.py`
(no model calls) recompute each 100-pool locally and read the cached picks/finalists.

**Diagnostic results** (dev 221 / spent holdout 303; outcome partition reproduces 13/25/17/166 and 28/58/18/199):
- **Hidden evidence, dose-response.** Holdout, Haiku pick of 100 x 10 lines: the share of the request's (idf-weighted)
  matching words that sit beyond the 10-line excerpt predicts whether the pick keeps the answer: kept 94% (share 0,
  n=108), 82% (0-0.3), 79% (0.3-0.6), 62% (0.6-0.9), 37% (0.9-1, n=27). The Sonnet finalist, which reads <=150
  lines, shows no such gradient on the same questions (89-96% right when shown the answer). First real edit beyond
  line 10: 88% of dropped answers vs 51% of kept. Replicates on commit-message questions in dev (fresh: 91% -> 73%)
  and v1 test (fresh, pick of 50 x 20: 92% -> 75%); absent on SWE-bench (kept ~90-100% at any share).
  This answers Codex's confound for the pick-vs-finalist comparison: the gradient is within one stage, one prompt.
- **Nearby.** 62-64% of pick-dropped answers are in the same file as (mostly), or one call from, a finalist; half are
  among the 10 best-scored such neighbours. Pool misses: only 8-21% nearby, none in the best 10. Re-search by
  neighbourhood would help selection, not recall.
- **History** (file level, before the snapshot): similar-past-commit score separates answer files from pool rivals
  (AUC median 0.69 dev / 0.77 hold), recency/frequency weakly (0.56-0.64); but fusing it into local ranking lowers
  top-1/top-5 at every weight on dev (27.6/51.6 -> 21.3/46.6 at the smallest) and is neutral on hold. Pool misses:
  AUC 0.55-0.58. Redundant with the text signal and file-level only. Per the stop rule: drop history as a prior.
- **Why the old dev focus test saw nothing:** dev is a third SWE-bench (no gradient) and dev's pick already keeps
  84% of high-share answers. On dev the gradient-based prediction for focus excerpts was +3 kept among share >= 0.6
  and ~0 below 0.3; the old run measured +3 and -2. The prediction method is calibrated on dev.

**Fix before the test (Codex's note):** `focus_weights` now uses idf over the queried snapshot only (test added).

**Predeclared test (written before any call).** Spent holdout = development data now; any claim needs a fresh holdout.
- Run: `pick.py gh-100x10-think-focus2 hold "$S" n=100 lines=10 model=haiku think=1 focus=1`: identical to H3
  (non-lean, think) except focus excerpts. Then the H5 finalist settings on its output:
  `finalists.py fin5nt-sonnet-focus2 hold "$S" base=gh-100x10-think-focus2 lean=1 think=0 model=sonnet`.
- Prediction (from the holdout gradient applied to each answer's hidden share under the focus excerpt): top-5
  71.6% -> ~78% (76-80%). Among share >= 0.6 (n=66): kept 34 -> ~52 (>= 45). Share < 0.3 (n=146): 132, within -5..+2.
  End to end with the Sonnet finalist: top-1 65.7% -> ~70-72%.
- Contradiction: gain among share >= 0.6 below +8, or overall top-5 gain below +2 points.
- Estimated cost: about $2 pick + $6 finalist (API-price estimates; subscription login).

**Result of the predeclared test (spent holdout, 303; scored by run.py, paired by compare.py):**
- Pick top-5: 71.6% -> **76.9%** (+27/-11, p=0.014); predicted ~78% (76-80%). Hidden share >= 0.6: kept 34 -> **52**
  (predicted ~52, contradiction below 45). Share < 0.3: 132 -> 128 (predicted -5..+2). 0.3-0.6: 46 -> 48 (pred. 49).
  The mechanism prediction held: the gain is where the excerpt hid the evidence, and only there.
- Pick top-1 alone: 51.2% -> 60.1% (+47/-20, p=0.001). Two calls now match the old three-call Haiku-finalist
  pipeline (58.7%; +31/-27, p=0.69) at one call fewer.
- With the Sonnet finalist: top-1 65.7% -> **69.3%** (+27/-16, p=0.13); predicted 70-72%: right direction, short of
  the range, not significant. The finalist's success given the answer in its five fell 91.7% -> 90.1%: the
  newly kept answers are the harder, hidden-evidence ones. Agent's 60: 42 vs agent 47 (was 37).
- Costs (API-price estimates): focus pick $0.0072/search (p50 5.1 s), Sonnet finalist $0.0228.
- Caveat: this holdout generated the hypothesis. Confirmation needs new repos: hold2, predeclared below.

### Predeclaration: hold2 confirmation (written before the hold2 questions are built or scored)
- **Set:** `build.py hold2`, the same mining rules and window (2026-08-01..2026-11-26) and caps as the first holdout.
  Repos never used before: apache/airflow, zulip/zulip, saleor/saleor, mitmproxy/mitmproxy, tldraw/tldraw,
  babel/babel, outline/outline, directus/directus (`clone_hold2.sh`, history from 2024-07-01). The sha256 of
  `.work/bench/holdout2.jsonl` is recorded right after the build; nothing is tuned on it.
- **Configurations** (exact commands of the first holdout; S as in RESULTS.md):
  - P = `pick.py gh-100x10-think hold2 "$S" n=100 lines=10 model=haiku think=1`.
  - PF = `pick.py gh-100x10-think-focus2 hold2 "$S" n=100 lines=10 model=haiku think=1 focus=1`.
  - F = `finalists.py fin5nt-sonnet-gh100t hold2 "$S" base=gh-100x10-think lean=1 think=0 model=sonnet`.
  - FF = `finalists.py fin5nt-sonnet-focus2 hold2 "$S" base=gh-100x10-think-focus2 lean=1 think=0 model=sonnet`.
  - References, free: keywords only, and local hybrid. No agent run.
- **Primary endpoint:** pick top-5 coverage, PF vs P, paired two-sided sign test.
  - Prediction: +3 to +8 points.
  - Confirmed if PF > P with p < 0.05.
- **Secondary endpoints:**
  - Top-1, PF vs P: predicted +4 to +10.
  - Top-1, FF vs F: predicted +2 to +6; not powered to be significant.
  - The gain should concentrate where the hidden share is 0.6 or more (`dose.py`/`diagnose.py` on hold2).
- **Reporting:** report every number as it comes out, failures included. No reruns or setting changes after any
  hold2 score is seen.

- **hold2 built** (2026-11-29): 300 questions (airflow 40, babel 40, directus 40, mitmproxy 24, outline 40, saleor 36,
  tldraw 40, zulip 40); 43 name the target; median 8 words. sha256 `e64e69e7947c6994b6e94eb33b24c07bc666469a214047552011fb4688ef268c`. Frozen.

### hold2 results (predeclared; scored once)
- **Usage limit:** the 5-hour plan limit hit midway through both finalists (04:05). The picks were complete.
  Finalists resumed from cache after the reset; failed calls are never cached.
- **References:** keywords only 20.0% top-1 / 42.0% top-5; local hybrid 25.0% / 49.0%; pool coverage 89%.
- **Primary endpoint (pick top-5, PF vs P): CONFIRMED.**
  - 76.0% -> **82.3%** (+22/-3, p < 0.001).
  - Predicted +3 to +8; observed +6.3.
- **Secondary endpoint (pick top-1):** 51.0% -> **64.0%** (+53/-14, p < 0.001). Predicted +4 to +10; observed +13,
  above the range.
- **Signature (`dose.py hold2`), kept in top 5 by hidden share, plain -> focused:**
  - 0: 88% -> 90% (105);
  - 0-0.3: 94% -> 100% (31);
  - 0.3-0.6: 87% -> 93% (55);
  - 0.6-0.9: 83% -> 96% (53);
  - 0.9-1: 60% -> 90% (20).
  - The gain is where the excerpt hid the evidence, with no loss elsewhere.
- **Secondary, end to end with the Sonnet finalist (FF vs F):** 70.7% -> **74.0%** top-1 (+20/-10, p = 0.099).
  - Predicted +2 to +6; observed +3.3. Not significant, as predicted.
  - Top-5 76.0% -> 82.3%.
  - Pooled with the first (hypothesis-generating) holdout: +47/-26 over 603 questions. Hold2 alone is the clean
    number.
- **Mean model cost per search (API-price estimates):** expansion $0.0017; plain pick $0.0067, focused pick
  $0.0074; Sonnet finalist $0.0197 (after plain) / $0.0226 (after focused). Recorded under 2 x 6 concurrent calls.
- **Conclusion:**
  - Focused excerpts are confirmed on 8 unseen repos for the stage they target (the pick).
  - Two calls (expansion + focused pick) now give 64% right-first for about $0.009.
  - The best pipeline gives 74% for about $0.032.
- **Overnight model-call spend:** about $26 (API-price estimates on the subscription). The 5-hour plan limit was
  hit once.

## 2026-11-29 (day) — what is left after focused excerpts, and a seeded agent

The user asked to keep pushing toward the ceiling. Both holdouts are spent and serve as development data; any
claim from this round needs a third fresh set (hold3).

**Free diagnostics (`../2026-11-theory/remaining.py`, `pool.py`; focused pick + Sonnet finalist):**
- Outcomes: hold pool 28 / select 42 / order 23 / ok 210; hold2 pool 33 / select 20 / order 25 / ok 222.
- Right file first: 80.9% (hold), 81.7% (hold2), against 69.3% / 74.0% for the function. In order misses,
  the finalist's #1 is in an answer file 15/23 and 15/25.
- **Correction:** "larger pools add nothing" (my reply to the user this morning) was an artifact: RRF only
  scores each leg's top 100, so ranks past 100 are arbitrary. New `depth=` option in `run.py` (default 100,
  existing specs unchanged). Pool coverage with depth=1000: hold 91.1 / 92.1 / 93.1% at 100 / 200 / 300 (now 90.8%
  at 100); hold2 90.3 / 93.7 / 95.0% (now 89.0%). Keywords alone reach 97.4% / 96.3% at 1000.
- Filling the pool with the other functions of the top files is worse at every size (files are large).
- Agent vs pipeline on the agent's 60 hold questions: the agent's +5 net comes from pool misses (5 of 7 right
  first), not from selection (1 of 6) or ordering (1 of 5). Most of those 5 are not in the top 500 at any depth:
  the agent finds them by searching (grep, file names, the analogous code in a sibling file).
- Pick #1 = finalist #1 predicts correctness only weakly: right 76% / 81% when they agree (211 / 214), 53% / 57%
  when not. Too weak a gate for calling an agent only on doubt.

**Predeclared (written before any call): seeded agent.** `agent.py seed=<pick>` lists the pipeline's five
(`path:line name`) and asks the agent to check them first and search further if none fits. Same tools, same
scoring (cited line inside an answer function). The agent's 60 hold questions (`per_set=60`), against the unseeded
Sonnet agent (47/60 right first, $0.143) and the focused pipeline (42/60, $0.032):
- A1 `agent.py model=haiku split=hold per_set=60` (cheap agent, unseeded). Prediction: 36–45, cost $0.03–0.06.
- A2 `agent.py model=haiku split=hold per_set=60 seed=fin5nt-sonnet-focus2`. Prediction: 43–48, cost
  $0.02–0.05 plus the pipeline's $0.032.
- A3 `agent.py model=sonnet split=hold per_set=60 seed=fin5nt-sonnet-focus2`. Prediction: 47–52 (no worse than
  unseeded), agent cost $0.06–0.11 (fewer turns than unseeded) plus $0.032.
- Anchoring check: of the pipeline's 42 right answers, a seeded agent loses at most 3.
- n = 60 is small (a 95% interval is about ±11 points); these runs choose what goes to hold3, they prove nothing.
- Estimated spend about $12 (API-price estimates on the subscription).

### Predeclaration: hold3 set (repos fixed before cloning; configurations get predeclared before any hold3 score)
- Repos never used before: python/mypy, mlflow/mlflow, PrefectHQ/prefect, langchain-ai/langchain,
  puppeteer/puppeteer, storybookjs/storybook, TryGhost/Ghost, payloadcms/payload. Substitutes, in order, only if one
  fails to clone or yields fewer than 20 questions: optuna/optuna, bokeh/bokeh, facebook/docusaurus, twentyhq/twenty.
- Same mining rules, window (2026-08-01..2026-11-26) and caps as both holdouts (`clone_hold3.sh`, `build.py hold3`).
- I will not read hold3 questions or answers; sha256 recorded at build; nothing tuned on it.
- **hold3 built** (2026-11-29, day): storybookjs/storybook yielded no questions (merge commits only) and optuna/optuna
  one, so the first two substitutes were used in order: optuna (rejected, 1 question), then bokeh/bokeh. 320
  questions, 40 each from mypy, mlflow, prefect, langchain, puppeteer, bokeh, Ghost, payload. sha256
  `b582306db8d5e56af9529f942abffb6416d7d88983f9f4d75a8dc7f26fadebeb`. Frozen; contents not read.

**Results A1, A2 (agent's 60 hold questions; references: Sonnet agent 47, focused pipeline 42, focused two-call 34):**
- A2 seeded Haiku agent: **37/60** right first, 44 in top 5; $0.0085/search (plus the pipeline), median 13 s, 6 turns.
  **Prediction failed** (43–48). Anchoring check failed too: it lost 7 of the pipeline's 42 and gained 2 (one order
  miss, one pool miss). It moves away from right seeds and cites lines outside them.
- A1 unseeded Haiku agent: **36/60** right first, 45 in top 5; **$0.0088/search**, median 15 s, 8 turns. Inside
  the predicted 36–45 but at its bottom; cost far below the predicted $0.03–0.06. A cheap agent is a real
  competitor: it matches the focused two-call pipeline (34/60) at the same cost.
- **Free check, union:** the focused pick's five ∪ the Haiku agent's citations (mapped to the innermost unit) hold
  the answer for **53/60** (pick 47, agent 45, Sonnet agent's own five 52), 6.2 distinct functions on average.
  The two find different things (the agent: answers outside the pool).
- Infrastructure: `agent.py` export dirs now carry the pid (two parallel runs collided on `.work/a/<n>`; A3's first
  attempt failed on that and was resumed). `run.apply_pick(..., rows)` places picked units from outside the pool;
  `finalists.py union=<agent cache> [k=10] reuse=<finalist cache>`; `agent.locate`. Test added.

**Predeclared (written before any call): union finalist, on the spent holdouts (development data, 603).**
- Haiku agent on every hold and hold2 question: `agent.py model=haiku split=hold per_set=400`, same for hold2.
- U = `finalists.py fin-union-haiku <split> "$S" base=gh-100x10-think-focus2 union=agent.haiku lean=1 think=0
  model=sonnet reuse=fin5nt-sonnet-focus2`: Sonnet reads the focused pick's five plus the agent's new citations
  (up to 10) and ranks its best 5. Identical prompts reuse FF's answers.
- Prediction: union coverage +6 to +10 points over the pick's five; right first hold 69.3% -> 72–77%, hold2 74.0% ->
  76–81%. Contradiction: gain below +2 points on either split. Cost about $0.045/search (qx + pick $0.009, agent
  $0.009, finalist ~$0.027); latency about max(pick path, agent) + finalist, ~20 s.
- Also reported: the Haiku agent alone on all 603 (cheap-agent baseline).
- Estimated spend ~$15.
- **A3 seeded Sonnet agent: 48/60** right first (unseeded 47; 44 both, +4/−3), 53 in top 5; $0.143/search (plus
  the pipeline's $0.032), median 10 s (unseeded 13 s), 4 turns (5). Accuracy inside the predicted 47–52; **cost
  prediction failed** ($0.06–0.11 predicted): the agent reads about as much either way. Anchoring check passed
  (lost 1 of the pipeline's 42). Conclusion: seeding an agent is not worth it, for either model. Dropped.

**Result U on hold (303), scored by run.py, paired by compare.py:**
- Union coverage (pick's five ∪ agent citations, ≤10, mean 6.2): 86.5% vs 76.9% (+9.6, predicted +6..+10).
- **Right first 69.3% -> 75.9%** (+24/−4, p < 0.001), predicted 72–77%. Top 5 85.1%. File first 84%.
- Agent's 60: **45** (Sonnet agent 47; FF 42).
- Cost per search: qx $0.0017 + focused pick $0.0072 + Haiku agent $0.0082 + Sonnet finalist $0.0263 = **$0.043**
  (Sonnet agent $0.143). 186 of 303 prompts were new (the agent added a function); the rest reused FF's answers.
- Latency: the Haiku agent's median is 15 s but its p95 is 58 s; the pipeline is ~ agent + 3 s finalist. Slower
  than the Sonnet agent's 13 s median.
- Haiku agent alone, all of hold: 63.0% right first / 76% top 5, $0.008 (focused two-call: 60.1%).

**Added before running (cheap tier):** UH = the same union with a Haiku finalist (`model=haiku`, lean, think=0,
reuse=fin5nt-haiku-focus2 if present). Expectation: between the Haiku agent alone (63%) and U (75.9%), ~$0.021.
- **Usage limit** hit at 01:07 (resets 03:10) during U hold2 and UH hold; both resumed from cache afterwards.
- **U on hold2: right first 74.0% -> 78.3%** (+15/−2, p = 0.002), predicted 76–81%. Top 5 87.0%, file first 84%.
  Haiku agent alone on hold2: 64.0% right first / 76% top 5, $0.008 (focused two-call: 64.0%).
- **UH (Haiku finalist) on hold: 64.4%** right first (U 75.9%: +4/−39). Only +1.4 over the Haiku agent alone at
  2.5× its cost ($0.020). Dropped: the strong reader is what turns the union into accuracy.

### Predeclaration: hold3 confirmation (written before any hold3 score; contents not read)
S = `model=granite-r2-small hyde=haiku fuse=rrf w=1 prior=1 qx=haiku`. Each configuration scored once, on all 320
questions unless stated:
- K keywords `fuse=bm25 prior=1`; L local `model=granite-r2-small fuse=rrf w=1 prior=1` (free references).
- PF `pick.py gh-100x10-think-focus2 hold3 "$S" n=100 lines=10 model=haiku think=1 focus=1`.
- FF `finalists.py fin5nt-sonnet-focus2 hold3 "$S" base=gh-100x10-think-focus2 lean=1 think=0 model=sonnet`.
- HA `agent.py model=haiku split=hold3 per_set=400` (cheap agent, unseeded).
- **U** `finalists.py fin-union-haiku hold3 "$S" base=gh-100x10-think-focus2 union=agent.haiku lean=1 think=0
  model=sonnet reuse=fin5nt-sonnet-focus2`.
- SA `agent.py model=sonnet split=hold3 per_set=60` (60 questions by hash; the expensive reference).
**Primary endpoint:** right first, U vs FF, paired two-sided sign test. Prediction +3 to +8 points (dev: +6.6 hold,
+4.3 hold2). Confirmed if U > FF with p < 0.05.
**Secondary:**
- HA vs PF right first: a tie, −4 to +5 points (dev: +2.9, 0.0).
- U vs SA on SA's 60: SA ahead by −3 to +6 questions (dev: +2).
- U top 5 − FF top 5: +4 to +10 points (dev +8.2, +4.7).
- Cost per search: U about $0.043, SA about $0.14.
**Reporting:** every number as it comes out, failures included; no reruns or setting changes after any hold3
score is seen (resuming after a usage limit is not a rerun). Estimated spend about $27.

### hold3 run log
- 12:45: PF complete (320) and HA complete: **Haiku agent 57.2% right first / 67% top 5**, $0.008, median 14 s.
- A network outage (DNS: "Can't reach the API server", ENOTFOUND) stopped FF at 156/320 and SA at 28/60; failed
  calls are never cached. Resumed the same chain at 18:18 once the API was reachable (not a rerun: no scores beyond
  HA had been computed; settings unchanged). First attempt's log: `.work/hold3_chain.attempt1.log`.
- Resumed chain: PF re-asked 85 of 320, FF 198 (164 missing + 34 whose base changed), SA 32, U 180. Cause of the
  85: the focused excerpt's per-line sums ran in set order, which depends on PYTHONHASHSEED, so near-ties flipped
  between processes (confirmed: three seeds give three prompt digests on mypy; ranking itself is deterministic,
  and also under CPU load). Harmless for validity (both excerpts are legitimate; attempt 1's PF was never scored;
  run.py checks candidates, not prompts), but reruns are not exact. **Fixed after scoring** (`pick.excerpt` sums in
  sorted order; test `test_focus_excerpts_are_identical_across_hash_seeds` fails without it). Existing focused
  caches came from one seed each, so re-running `pick.py focus=1` on hold/hold2/hold3 re-asks part of them.

### hold3 results (predeclared; scored once)
| Method (hold3, 320) | Right first | Top 5 | Est. cost / search |
|---|---|---|---|
| Keywords only | 18.8% | 39.4% | $0 |
| Local hybrid | 20.6% | 45.0% | $0 |
| Expansion + focused Haiku pick (PF) | 59.4% | 76.3% | $0.0090 |
| Haiku agent, unseeded (HA) | 57.5% | 66.9% | $0.0078 |
| PF + Sonnet finalist (FF) | 71.2% | 76.3% | $0.031 |
| **PF ∪ Haiku agent + Sonnet finalist (U)** | **74.7%** | **81.2%** | **$0.043** |
- **Primary (U vs FF right first): CONFIRMED.** +3.4 points (+18/−7, p = 0.043); predicted +3 to +8 (bottom).
- U top 5 − FF top 5: +5.0 (+16/−0); predicted +4 to +10.
- HA vs PF: −1.9 points (+38/−44, p = 0.58); predicted a tie (−4 to +5).
- **SA's 60: Sonnet agent 45 (75%), U 45** (+4/−4 each way); predicted SA ahead by −3 to +6. FF 38, PF 35, HA 41.
  SA $0.129/search, median 20.5 s (under concurrency).
- Latency: HA median 13.6 s, p95 37.7 s; U ≈ HA + ~3 s finalist (pick path ~10 s runs alongside).
- Across the agent samples (hold 60 + hold3 60): U 90, Sonnet agent 92.
- **Conclusion:** running the cheap agent beside the cheap pipeline and letting Sonnet choose from both shortlists
  is confirmed on unseen repos. It reaches the Sonnet agent's accuracy on its sample at about a third of the cost.
  The gain comes from coverage (the agent finds answers outside the 100-candidate pool), as diagnosed.
- **Round spend** (API-price estimates on the subscription): about $52, including A1–A3 ($10), the Haiku agent on
  603 dev questions ($4), U/UH on dev ($11), hold3 ($27). One 5-hour limit and one network outage; both resumed.

## 2026-11-30 (evening) — feasibility of the owner's routed design (no model calls)

Owner's proposal: route easy / high-confidence requests to offline search, guaranteeing >= 90% right first when
offline is chosen; send hard ones to an agent, also >= 90%; cap latency at about 20 s. Checked against existing
caches (`../2026-11-theory/route.py`, deadline simulation below).

**Offline confidence (local hybrid, no network), precision of local #1 on the requests each rule accepts:**
- No rule reaches 90% on any split. Overall local top-1 is 20.6–27.6%.
- Best rules:
  - "legs agree on #1": 17–20% coverage, 40–50% precision.
  - "a code identifier in the request equals #1's name": 7–25% coverage, 41–73%.
  - Its "AND legs agree" variant: 3–9% coverage, 53–82% (95% lower bounds 32–52%).
- Even counting the top 5, those slices reach only 75–100% (tiny n).
- Reason: in change requests a named function is often not the one that changes (helpers, callers), so lexical
  certainty does not certify the edit location.

**Latency cap: simulated agent deadline for U** (if the Haiku agent has not finished by D seconds, or by the end of
the pick path if later, the finalist reads the pick's five only; recorded times, which were under concurrency):
- D = 16 s keeps 73.9 / 76.7 / 74.1% right first (no deadline: 75.9 / 78.3 / 74.7%) on hold / hold2 / hold3.
- Total median about 18–19 s.
- p95 is 20–26 s on hold / hold2. On hold3 it is 46 s, from pick-path times inflated during the network outage.
- The Haiku agent's own p95 is 38–81 s, so the deadline is what bounds the tail.
- Sonnet agent: p50 13 s, 43/60 finish within 20 s (hold). Its hold3 times include outage hangs.

**Verdicts written to the owner:** offline >= 90% is not achievable as a routing guarantee with current offline
signals; strict >= 90% on hard requests is not supported by any measurement (best ~75–78%, the same as the Sonnet
agent); a ~20 s cap is achievable with a deadline at a cost of ~1–2 points. Lenient grading ("a reasonable place to
start", judge) gave the agent 96% and older pipelines 82–87%: 90% is plausible under that definition, unmeasured
for U.

**Multi-agent readiness:** chain scripts copied from the session scratchpad into `chains/`. AGENTS.md now points to
`experiments/RESEARCH_RECORD.md`. HANDOFF Live restructured to the relay fields. Experiment model calls go through
`claude -p` on the owner's Claude login, so they share Claude's usage limit whichever agent launches them.

## 2026-12-01 — new task: "where is X" lookup benchmark (owner decision), sourcing and review rules

**Owner decision (2026-12-01):** build an honest lookup set from public GitHub threads where a maintainer answered
with a link into the code; double-check every answer before trusting it; Claude may label. Goal: a fast, cheap,
preferably offline pipeline close to 100% right first on lookup. Change localization is deferred, not dropped (the
owner wants it as a csearch feature too).

**Sourcing** (`experiments/2026-12-lookup/mine.py`, GitHub API only, no model calls):
- ~80 large Python/JS/TS projects. Issue + discussion search for threads created from 2024-06-01 whose comments
  contain `"<repo>/blob"` (snapshots stay inside our clones' history, which start 2024-05/07; also fewer threads
  old enough to be memorized).
- Thread filter before reading comments: discussions outside idea/RFC/feature/bug categories; issues with a
  question/usage/help label, a question-shaped title, or a strong lookup cue in the body.
- Answer filter: a comment by someone other than the asker, association OWNER/MEMBER/COLLABORATOR/CONTRIBUTOR, not a
  bot, linking a line (`#Lnn`) of a .py/.js/.ts-family file in the same repo.
- First probe: without the thread filter, ~95% of linked threads were bug reports or feature requests (they belong
  to the change task). With it: pydantic 5, vite 13, fastapi 12, transformers 29, diffusers 30 candidates.

**Resolution** (`resolve.py`): permalink commit, or the last first-parent commit on the linked branch before the
comment; the linked lines map to the innermost non-module chunk (product chunker). Module-level lines are flagged.

**Review rules, fixed before reading any answer:**
- *Pass q (question only, `resolve.py cards q`):* keep when the asker wants the location or workings of existing code
  ("where/how is X done", "what does this code do", "how does X work"), so the answer is a place in the code. Drop
  bug reports, feature requests, configuration/how-to questions answered by docs or user code, questions about other
  projects, and meta questions. The query is the title verbatim when it is a self-contained lookup question;
  otherwise a short query written from the asker's own words only, flagged `rewritten` (reported separately).
- *Pass a (answer + code, `resolve.py cards a`):* a link becomes gold only if it resolves to a function/class in a
  non-test source file at the snapshot and the code there actually does what the question asks about. Links given
  as examples, related code, workarounds, or the place to change are dropped. A question needs at least 1 gold unit
  (at most 3) to stay.
- *Split* (before any scoring): by repo, stable hash, about 40% dev / 60% test.

**Integrity note (2026-12-01): split pieces and the innermost-unit rule.** The product chunker splits functions and
classes over ~1,500 tokens into same-named pieces. "Innermost = smallest containing span" can then pick a short
*class* piece over the *method* piece around a line (seen on trl's PPOTrainer.train: lines inside `train` mapped to
`PPOTrainer`). Fixed in `2026-12-lookup/resolve.py` (prefer functions/methods, then the smallest span) before any
lookup scoring. The same rule is in `build.py gold_units` (change benchmarks, all spent): it can mislabel an edit inside
a huge method in a huge class as the class. Not yet quantified; open item.

**2026-12-01, later: first build too small, expanding before any scoring.** The first build gave 78 verified
questions from 34 repos (cap 15/repo; 69 verbatim titles, 9 rewritten; 69 with 1 gold unit). The repo-hash split put
only 20 in `ldev` (trl and vllm both hashed to `ltest`). 78 is too small to develop on, and 78/78 would only bound
accuracy at ~95%. No configuration has been scored on it. Expansion: (a) 86 more repos (`mine.py` MORE list), (b)
threads from 2023-01-01 to 2024-05-31 for all repos (older snapshots fetched at depth 1 via the API's commit for
the link's branch and date). react, docusaurus, prisma: GitHub search refuses them for this account (422), dropped.
The split rule is re-fixed after the expansion and before any scoring.

**2026-12-01, second wave pass q done.** 1,136 new candidates (86 new repos from 2024-06, plus all repos 2023-01 to
2024-05; 9 more repos refused by GitHub search: starlette, dbt-core, next.js discussions, cal.com, immich
discussions, nitro, and the 3 earlier). Pass q, same rules: 138 kept (12%; first wave 104/695 = 15%). Total kept 242
of 1,831. Two review notes added to the rules, applied to both waves from here: non-English titles are dropped (the
search models are English-only; recorded as a scope limit), and a question posted twice (issue + discussion) is kept
once. Pass q now reads the mined threads directly; only kept threads are resolved (`resolve.py --kept`), so repos
with no kept question are never cloned.

**2026-12-01: lookup set v1 built (`.work/bench/lookup.jsonl`).** 242 questions kept in pass q; pass a kept
verified gold for about 200; after the 15/repo cap: **177 questions, 69 repos, 88 `ldev` / 89 `ltest`** (repo-level
split, balanced: repos in stable-hash order, each to the smaller split). 160 verbatim titles, 17 rewritten. Gold:
157 with 1 unit, 17 with 2, 3 with 3. Years: 2023 47, 2024 66, 2025 58, 2026 6. Main pass-a drop reasons: the link is
a workaround or an example of usage, the answer is module-level code (constants, prompt templates: not a unit the
ranker can return), a test/example file, a link to another project, a range spanning several methods, or the
maintainer pointed at the place to change rather than the code asked about. No configuration has been scored.

## 2026-12-01 — lookup: predeclaration for the first offline baselines (dev only)

Splits: `ldev` for all development; `ltest` scored only for a final, predeclared confirmation.
Primary endpoint: strict acc@1 (top unit's (file, name) is gold); also acc@5. Configs (all offline, no model calls):
- L1 `fuse=bm25 prior=1` (keywords); L2 `model=granite-r2-small fuse=dense prior=1`;
- L3 `model=granite-r2-small fuse=rrf w=1 prior=1` (the current local hybrid).
Prediction for L3 on `ldev`: acc@1 30–45%, acc@5 55–70% (old Claude-written lookup set: 49%; real titles are noisier
but often name identifiers). Contradiction: L3 acc@1 above 60% would mean lookup is far easier than predicted and
the goal shifts to the last few points; below 20% would mean the titles are much harder than the old set.

**2026-12-01: lookup offline baselines on `ldev` (88).** L1 keywords 20.5/43.2% (acc@1/acc@5), cov@100 81%; L2 dense
22/41%, cov@100 76%; L3 hybrid **26/48%**, file@1 50%, file@5 78%, cov@100 82% (RRF depth 1000: same). Below the
predicted 30–45%: real lookup questions are about as hard for local search as change requests (21–28%). Only 16/88
questions (18%) contain the gold function's name.

## 2026-12-01 — lookup: predeclaration for AI-assisted configurations (dev only)

Lookup-specific prompts (set "lookup" only; change prompts unchanged): `qx.py LOOKUP` ("the code this question is
about", snippet of "the function that implements it") and `agent.py LOOKUP` ("function(s) whose code answers it").
The pick and finalist prompts already cover lookup ("the code that actually implements what it is about") and stay
frozen. Configs on `ldev`, primary endpoint acc@1:
- A1 `S` without pick (Haiku expansion + HyDE + hybrid): predicted 30–40%.
- A2 `S` + `gh-100x10-think-focus2` (Haiku pick of 100): 55–70% (bounded by coverage, ~85%).
- A3 Haiku Claude Code agent (`agent.py model=haiku`): 65–85%.
- A4 `fin5nt-sonnet-focus2` (Sonnet finalist over the pick): 60–75%. A5 `fin-union-haiku` (U): 70–85%.
Contradiction: if A3 or A5 reach >= 90%, lookup is solved by AI at current cost; if all stay below 60%, the set is
far harder than the change sets for AI too. Estimated spend about $5.

**2026-12-01: lookup AI results on `ldev` and a predeclaration error.** A1 (expansion + HyDE + hybrid) **39/73%**,
cov@100 90%. A2 (+ Haiku pick) **55/83%**. A3 Haiku agent **52/70%**, median 10 s, $0.007. Correction: the
predeclaration said the finalist prompt "already covers lookup"; it does not: `finalists.py PROMPT` asks which
function "would actually have to be edited to resolve the request". With it, A4 failed persistently on one question
(vllm #17117, "why does memory_allocated stay unchanged after sleep()": the model reasons that nothing needs editing
and returns no ranking), so A4 is incomplete (87/88) and not scored. A5 (U) with the change wording completed:
**59/85%**. Fix: `finalists.py LOOKUP` prompt (set "lookup" only; "which one actually answers the question"), new
cache names `fin5nt-sonnet-lk` / `fin-union-haiku-lk`; both wordings are reported.

**2026-12-01: lookup-worded finalists on `ldev`.** `fin5nt-sonnet-lk` **59/83%**; `fin-union-haiku-lk` (U) **59/86%**
(change wording: 59/85%). Every AI pipeline plateaus at ~59% strict acc@1 with ~85% acc@5 and ~76% file@1.

## 2026-12-01 — lookup: pooled acceptability judgments (rule fixed before judging)

Reading the 36 strict misses of U: many top-1s answer the question as well as or better than the maintainer's link
(e.g. `_enforce_trailing_slash` for "spurious slash added to base_url", `GroupChat.select_speaker` for "who decides
which agent runs next", sync/async twins, method vs its class). A single maintainer link is one acceptable answer, not
the only one. Standard IR remedy: pooled judgments. Protocol:
- Pool = the top-1 of every evaluated configuration (L3, A1, A2, A3, A4-lk, A5-lk; later configs are judged when
  they produce an unjudged top-1), excluding gold. Shown shuffled, without system names, with the question, the
  maintainer's answer text, and the candidate's code.
- **Acceptable** = a developer asking this question who lands on this function finds the answer there: it implements,
  decides or emits the asked-about behaviour; includes the sync/async twin, the method holding the behaviour inside
  the gold class (or the class when the gold is its method), and an equivalent implementation of the same component.
  **Not acceptable:** callers or wrappers that only pass things through, configuration/data holders, tests, docs,
  similar code in a different component (another trainer, another backend), generic helpers.
- Judge: Claude (same family as the pipelines; mitigated by blinding). Strict acc@1 stays the primary number in
  every table; pooled acc@1 is reported beside it.

**2026-12-01: pooled acceptability results on `ldev` (88).** 136 candidate top-1s judged blind (`2026-12-lookup/
pooled.jsonl`, `pool.py`). Strict -> pooled acc@1 (pooled without the "class of the gold method" clause):
L3 offline hybrid 26.1 -> 46.6% (39.8); A1 one Haiku call 38.6 -> 68.2% (60.2); A2 + Haiku pick 54.5 -> 80.7% (78.4);
A4lk Sonnet finalist 59.1 -> 84.1% (81.8); A5/A5lk union 59.1 -> 85.2% (84.1 / 83.0); A3 Haiku agent 51.1 -> 76.1%
(72.7). L1 keywords not pooled (27.3% lower bound). Reading: the strict single-link metric undercounts by ~25 points
for AI pipelines; with AI the realistic first-result rate is ~80–85%; offline hybrid is ~40–47%. Judge is Claude;
blinding by shuffled, unlabeled candidates.

## 2026-12-01 — lookup: predeclaration, offline re-ranking with a local LLM re-ranker (dev only)

Prior negative results (change task) covered small trained cross-encoders (MiniLM, ModernBERT) and code embedders
(CodeRank, SweRank). Not yet tried: modern LLM-based off-the-shelf re-rankers. O1: `Qwen/Qwen3-Reranker-0.6B`
(Apache-2.0, standard transformers, no remote code) scores (question, candidate) for the offline hybrid's top 50
(L3), instruction "is this code where the answer is", on the Mac GPU. Endpoint: strict and pooled acc@1 on `ldev`,
plus wall time per search. Prediction: strict 30–40% (L3 26%), pooled 50–60% (L3 47%), 2–5 s per search.
Contradiction: no gain over L3, or more than 10 s per search (not usable offline).

**2026-12-01: O1 result (negative).** Qwen3-Reranker-0.6B over L3's top 50 on `ldev`: strict acc@1 **24%** (L3 26%),
acc@5 51% (48%); median **48 s**, p90 209 s per search on the M5 GPU (fp16, batch 8, up to 1,536 tokens per pair).
Both contradiction criteria hit (no gain; far over 10 s). Not pooled. Dropped. Consistent with the earlier finding
that small re-rankers cannot make this judgement; an LLM pick does (A2: +16 strict over A1).


## 2026-12-04 — Codex audit: corrected O1 implementation, predeclared dev rerun
No evidence of intentional sabotage found in the reviewed paths. O1 is complete; the handoff was stale.
Verified code issues: all-position vocabulary logits and unused KV cache, repeated eager Repo construction with
all indexes retained, no checkpoint until all 88 questions finish, and truncation can remove the answer suffix.
Token-only inspection of all 4,400 actual `ldev` pairs finds **zero truncated inputs** (maximum 1,039 tokens), so
suffix loss does NOT explain O1's accuracy. At the configured cap, the discarded fp16 logits tensor can be 3.73 GB
per batch; last-position logits need 2.43 MB. These are tensor-size calculations, not measured total memory.

Continuation: keep model, candidate top 50, instruction, 60-line/3,000-character excerpt and 1,536-token budget.
Version 2 reserves suffix tokens, requests only last-position logits with use_cache=False, bounds live repo state,
and checkpoints fingerprinted scores. Original O1 artifacts and all labels stay intact. Test on `ldev` only;
`ltest` stays reserved. Prediction: strict ranking approximately unchanged (no truncated dev inputs), substantially
lower reranker latency/memory. Any accuracy movement will be reported, not attributed to new semantic capability.
Run after regression checks: HF_HUB_OFFLINE=1 uv run python experiments/2026-12-lookup/rerank.py ldev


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


## 2026-12-05 — Claude — lookup: predeclared one-shot confirmation on `ltest` (written before any ltest run)
Owner (2026-12-05): lock in held-out numbers first; AI selection (~90%) and offline pushes follow afterwards.
`ltest`: 89 questions, 42 repos, zero repo overlap with `ldev`. sha256: benchmark `a986c37b…`, labels.jsonl
`b83b6f14…`, pooled.jsonl `95d4e957…`. Checked before writing: no ltest cache entries, runs or query vectors exist.
Configurations, frozen exactly as on `ldev` (S = `model=granite-r2-small hyde=haiku fuse=rrf w=1 prior=1 qx=haiku`):
- L3 offline hybrid `model=granite-r2-small fuse=rrf w=1 prior=1` (no model calls).
- A1 S (one Haiku call). A2 S + `pick=gh-100x10-think-focus2` (n=100 lines=10 think=1 focus=1; two Haiku calls).
- A3 Haiku Claude Code agent (`agent.py model=haiku split=ltest per_set=89`), first citation via `agent.locate`.
- U `fin-union-haiku-lk` (Sonnet reads A2's five plus A3's citations; lean=1 think=0).
Disclosed difference from dev: `agent.locate` now carries Codex's 2026-12-04 fix (method over split class piece) for
A3 and U's union candidates; dev U used the old mapping. Not run: A4lk (U covers it at the same price class), O1/O2
(about 10 s per search locally; research only), L1.
Endpoints. Primary: pooled acc@1 of L3, A2, U with 95% Wilson intervals; strict acc@1 (judge-free) always beside it.
Secondary: strict acc@5, file@1, A1, A3, median wall time and cost per search. Paired exact sign tests on pooled
acc@1: A2 vs L3, U vs A2.
Predictions (dev in brackets): L3 strict 18–32% [26], pooled 36–56% [47]; A2 strict 44–62% [55], pooled 70–87% [81];
U strict 48–66% [59], pooled 76–90% [85]; A3 pooled 66–84% [76]. A2 > L3 at p < 0.01; U − A2 within −3..+10 points,
not significant at n = 89. Contradictions: U pooled < 72% (dev overfit or judge drift); U pooled >= 93% (test half
easier, dev ceiling estimate wrong); L3 pooled >= 65% (offline closer than believed).
Judging, fixed before any ltest card exists: pool = top-1s of L3, A1, A2, A3, U that are not strict gold; blind,
shuffled, system hidden (`2026-12-lookup/pool.py cards ltest`). The 2026-12-01 rule is unchanged; procedure tightened
after Codex's label audit: (a) cards show 30 code lines and 800 characters of maintainer text; a candidate longer
than its preview is rejected only after reading its full source (`pool.py inspect`); (b) a caller that repeats part
of the computation but not the property asked about is not acceptable (callers clause); (c) a generic mechanism when
the question is about a specific model/backend is not acceptable (component clause); (d) when one file:name key
covers several definitions (getter/setter), acceptable if any of them answers, as strict scoring keys by file:name;
(e) "uncertain" is recorded separately, counts as not acceptable in the headline, and its count is reported. Dev
judgments used 12-line previews without mandatory inspection, so dev and test pooled numbers differ in procedure.
Judge: Claude (same family; blinded). Codex may judge the same frozen cards independently afterwards; both sets are
reported and neither is revised after seeing the other. After scoring, `ltest` is spent: no tuning on it.
Estimated spend $4–5 in plan usage.

**2026-12-05: `ltest` confirmation results (predeclared above; scored once; n = 89, 42 repos).** All runs completed
without failures (chain `chains/ltest_chain.sh`, log `.work/lookup/lt_chain.log`). Pooled judging: 182 blind
candidates, 42 acceptable, 26 uncertain, 114 not (`2026-12-lookup/pooled.jsonl` sha256 `00c8a8b1…`; reasons in
`2026-12-lookup/ltest_judging_notes.md`; blind list for an independent judge `ltest_candidates_blind.jsonl`).
acc@1, strict / pooled headline (uncertain = no; Wilson 95%) / upper bound (uncertain = yes) / sensitivity (no
class-or-enclosing-unit-of-gold acceptances):
- L3 offline hybrid: 16.9 / **22.5 (15–32)** / 29.2 / 19.1. Strict acc@5 40%, file@1 37%.
- A1 one Haiku call: 25.8 / 47.2 / 53.9 / 42.7. acc@5 47%, file@1 49%.
- A2 + Haiku pick: 41.6 / **60.7 (50–70)** / 77.5 / 58.4. acc@5 72%, file@1 61%. ~$0.009, median 11.4 s.
- A3 Haiku agent: 39.3 / 61.8 / 78.7 / 59.6. acc@5 62%. $0.007, median 9.8 s.
- U `fin-union-haiku-lk`: 49.4 / **74.2 (64–82)** / 89.9 / 73.0. acc@5 78%, file@1 67%. ~$0.042, median 14 s
  (p90 72 s). Timings come from concurrent runs (workers=4), not a controlled timing test.
Paired pooled: A2 vs L3 +37/−3 (p < 0.0001); U vs A2 +15/−3 (p = 0.0075); U vs A3 +16/−5 (p = 0.027);
A3 vs A2 +12/−11 (p = 1). Spend $3.70.
Against predictions: every point estimate fell below its predicted range except U strict (49.4 in 48–66). L3 pooled
22.5 vs 36–56; A2 60.7 vs 70–87; U 74.2 vs 76–90 (above the 72% contradiction line); A3 61.8 vs 66–84. U − A2 =
+13.5 points, larger than predicted and significant. A2 > L3 at p < 0.01 as predicted.
Reading: (1) the strict, judge-free numbers fall about 10 points from dev on every configuration, so the test half
is harder or dev was favourable; it is not a judging artifact. (2) The judging rule for ambiguous cases moves AI
results by about 16 points (U 74 -> 90): 14 of U's 89 top answers hold the asked-about mechanism on the other side of
a pair the title does not name (client vs server, store type, map_local vs map_remote) or are the code the asker had
already read. Titles alone often do not say which component is meant. (3) Offline search gives an acceptable first
answer for about one question in four or five. (4) The Sonnet finalist over pick + agent citations is the only step
whose gain over the cheap pipeline is significant on held-out repos. `ltest` is now spent.


## 2026-12-06 — Claude — fresh lookup confirmation set (construction rules fixed before mining)
Owner (2026-12-06): go ahead with the AI push (option 2), then offline (option 3); both need a fresh held-out set.
Repos: `2026-12-lookup/mine.py FRESH` (150 repos, none in REPOS/MORE, so none in ldev/ltest). Skipped for clone and
index size: pytorch/pytorch, tensorflow, microsoft/vscode, elastic/kibana, aws-cdk/aws-sdk. Mining: same filters as
v1, same two windows (2024-06-01..now and 2023-01-01..2024-05-31), separate files `candidates.fresh*.jsonl` (v1 card
positions unchanged). Review: same two passes and rules as 2026-12-01 (pass q question-only; pass a verifies each
link against code; drop non-English titles, workarounds, usage examples, module-level code, tests, other projects),
same `clean()`, CAP 15 per repo. Build: `resolve.py bench fresh` -> `bench/lookup_fresh.jsonl`, split `lfresh`, all
questions held out; `context.py` adds `lfreshc`. v1 `lookup.jsonl` stays frozen (sha256 a986c37b…; `bench` without
`fresh` now excludes fresh repos). No system output on lfresh is computed or read before a final predeclaration.
Target: >= 90 questions; if fewer, report the size as is (no relaxing of rules after seeing yields).

## 2026-12-06 — Claude — predeclaration C1: the asker's full question as the query (dev only, `ldevc`)
Motivation: on ltest, 14 of U's 89 top answers were "uncertain" (right mechanism, other side of a pair the title
does not name, or the asker's starting point). An agent calling csearch has the user's whole message, not a title.
C1 replaces the query by title + cleaned question body (`2026-12-lookup/context.py`: URLs, HTML comments/tags and
checkbox lines removed; code kept; 1,200-character cap; median 636 characters). Configs unchanged otherwise:
L3c, A1c, A2c, A3c (Haiku agent), Uc (`fin-union-haiku-lk`), all on split `ldevc` (ids `<id>~c`).
Endpoints: strict acc@1 (primary, judge-free) and pooled acc@1. Pooled: a `~c` question inherits the dev judgment of
the same unit; new units are judged with the 2026-12-05 procedure (30-line previews, inspect before rejecting,
uncertain = not acceptable).
Predictions (title-only dev in brackets): L3c strict 32–45% [26] (identifiers and tracebacks in bodies help keyword
and vector search); A2c strict 58–70% [55]; Uc strict 64–76% [59], pooled 88–94% [85]. Contradictions: Uc strict
<= 59% (bodies add no usable signal or add noise); L3c below L3 (long noisy queries hurt offline retrieval).
This changes the task (more input), so results are reported as a separate operating point, never mixed with
title-only numbers. Estimated spend about $4.

**2026-12-06: C1 results (`ldevc`, dev only).** All runs completed (log `.work/lookup/c_chain.log`). acc@1 strict
(title-only dev in brackets): L3c 28.4 [26.1], A1c 40.9 [38.6], A2c 50.0 [54.5], A3c 55.7 [54.5], Uc 58.0 [59.1].
Strict acc@5: A2c 85 [83], Uc 90 [86]; cov@100 of the first stage 99 [90] with expansion, 89 [82] offline.
Primary endpoint missed: Uc strict <= 59% (contradiction criterion hit). Pooled (78 new units judged; notes
`2026-12-lookup/ldevc_judging_notes.md`): L3c 43.2 [46.6], A1c 67.0 [68.2], A2c 83.0 [80.7], A3c 81.8 [76.1],
Uc **93.2** [85.2] (predicted 88–94). Paired pooled Uc vs U +9/−2 (p = 0.065), but 5 of the 9 wins rest on today's
stricter judging. Fairness re-judgment of U's 13 title-only rejections with the same procedure (not blind;
`pooled_ldev_rejudge_2026-12-06.jsonl`): 2 become acceptable, 4 uncertain -> title U 77/88 = 87.5%; Uc vs U +7/−2
(p = 0.18). Offline: L3c pooled +10/−13 (long queries do not help the local hybrid overall).
Reading: with the asker's full question, AI pipelines more often land in the right component (pooled +6 points for U
on a same-procedure basis, not significant at n = 88), yet the exact maintainer function is picked no more often.
Context is a candidate operating point for agent use; it must be confirmed on `lfreshc` next to `lfresh`, both judged
with one procedure. Spend about $4.

## 2026-12-06 — Claude — predeclaration O3a: a local open model replaces Haiku in query expansion (dev only)
Owner's option 3 (push offline). The largest AI gain on dev came from Haiku expansion (identifiers + a guessed
snippet; L3 -> A1: pooled 47 -> 68). O3a runs the same `qx.py` LOOKUP prompt with a local model on the Mac:
`mlx-community/Qwen3.5-9B-4bit` via `mlx_lm.server` on localhost (`lib.local_llm`; greedy; thinking disabled/
stripped; throwaway `uv run --no-project --with mlx-lm` environment; no product dependency change). Cache
`qx.local9b`, HyDE vectors via `HYDE=local9b embed.py`. Config A1-local:
`model=granite-r2-small hyde=local9b fuse=rrf w=1 prior=1 qx=local9b`, split `ldev`, sequential calls (workers=1)
for clean per-query latency on the M5 (24 GB).
Endpoints: strict acc@1 (primary), pooled acc@1 (new top-1s judged with the 2026-12-05 procedure), cov@100,
median expansion latency. Predictions: strict 28–36% (L3 26, Haiku A1 39), pooled 50–62% (L3 47, A1 68), median
5–15 s per query. Contradictions: strict <= 26% (local expansion adds nothing); strict >= 39% (matches Haiku).
**O3a implementation change before any result (2026-12-06):** the first launch failed on every question: the local
model ignores "under 25 lines" and writes code until the 2,048-token cap (about 2 minutes per call), so the JSON is
cut off and unparsable. Changes: local calls capped at 512 tokens (`LOCAL_MAX_TOKENS`), and `qx.parse_expansion`
keeps a cut-off reply's complete terms list and partial code (a reply with neither still fails and is not cached;
Haiku caches are unaffected). No accuracy was computed before this change.

**2026-12-06/07: O3a result (dev).** Local Qwen3.5-9B expansion (86/88 usable; 2 replies had no terms or code on two
greedy attempts and are stored as `unusable_reply` = no expansion; median 16 s, p90 27 s per call on the M5 while
other jobs ran). A1-local strict acc@1 **20.5%** (L3 26.1, Haiku A1 38.6), acc@5 **61%** (L3 48, Haiku A1 73),
cov@100 88% (L3 82, A1 90), file@5 83%. Contradiction hit for the primary endpoint (worse than no expansion at
top 1), while recall rises a lot: the local model is a better candidate generator, not a better first answer.
Not pooled (top 1 below L3). `run.qvec(missing_ok)` added so a query without an expansion uses the plain vector.

## 2026-12-07 — Claude — predeclaration O3b: the local model also picks (dev only)
On top of A1-local, the same `pick.py` prompt with the local model choosing the best 5 of the first stage's top 30
(n=30, lines=10, focus=1, think=0; cache `pick.local9b-30x10-focus`). Differences from Haiku's pick (n=100,
think=1) are fixed here for laptop limits: a 100-candidate prompt is ~15k tokens of prefill, and free-text
reasoning risks overrunning the 512-token cap. Config A2-local:
`model=granite-r2-small hyde=local9b fuse=rrf w=1 prior=1 qx=local9b pick=local9b-30x10-focus`.
Prediction: strict acc@1 30–42% (A1-local 20, Haiku A2 55), median pick latency 15–45 s. Contradiction: strict
<= 26% (a local pick does not beat the plain offline hybrid). Pooled judging only if strict beats L3.
**O3b implementation change before any result:** the first run stopped on the 8th question because the local model
quoted the candidate ids (`["1", "12", ...]`); `pick.parse_best` now converts digit strings to ints (Haiku caches
unaffected: they always returned ints). Resumed from cache; no accuracy computed before this change.

**2026-12-07: O3b result (dev).** Local Qwen3.5-9B pick over A1-local's top 30 (88/88 completed; median 7.6 s,
p90 9.4 s per pick, plus ~16 s expansion = ~24 s per search on the M5). A2-local strict acc@1 **27.3%** (L3 26.1,
A1-local 20.5, Haiku A2 54.5), acc@5 57%, file@1 55%. Below the predicted 30–42%, just above the 26% contradiction
line (+1 question over L3). Reading: on a 24 GB laptop, a 9B open model in both AI roles adds about nothing over the
plain local hybrid and costs ~24 s per search.
**O3b pooled (2026-12-07, 2026-12-05 procedure, 34 new top-1s judged blind with L3/A2 already pooled; notes in
`2026-12-lookup/ldevc_judging_notes.md`):** acceptable first answer **52.3%** (95% 42–62%; 1 uncertain) vs L3 46.6%
and Haiku A2 80.7%; paired vs L3 +18/−13, sign test p = 0.47. The local pick moves answers around (31 questions
change verdict) but the net gain over the plain offline hybrid is not distinguishable from noise on 88 questions.
Offline on this laptop stays at about half of first answers acceptable; the AI pipelines stay at ~80%.

## 2026-12-07 — Claude — predeclaration: one-shot confirmation on the fresh set (written before any lfresh run)
Owner (2026-12-06/07): AI push and offline push, confirmed on a fresh held-out set; keep working independently.
Set (construction rules LOG 2026-12-06): `lfresh` 86 questions, 41 repos, none in ldev/ltest (target was 90; reported
as is). 40% of queries were rewritten into the asker's question in pass q (v1: 10%), so queries may read cleaner than
raw titles. `lfreshc` = the same 86 with title + cleaned body (`context.py`, ids `<id>~c`). sha256: lookup_fresh
`9536fb0e…`, lookup_ctx `969e77ca…`, lookup.jsonl `a986c37b…`, labels.jsonl `077d36c5…`, pooled.jsonl `86be4e72…`.
Checked before writing: no cache entry, run file or query vector for any lfresh/lfreshc id.
Configurations, frozen as on ltest (S = `model=granite-r2-small hyde=haiku fuse=rrf w=1 prior=1 qx=haiku`), each run
on both splits: L3 offline hybrid; A1 = S; A2 = S + `pick=gh-100x10-think-focus2`; A3 Haiku agent (`per_set=86`); U
`fin-union-haiku-lk` (Sonnet over A2's five plus A3's citations). Chain `chains/fresh_chain.sh`. Not run: O3b (local
9B pick; dev gain over L3 not significant, p = 0.47, ~24 s per search), L1, A4lk.
Endpoints. Primary: pooled acc@1 of U and Uc with 95% Wilson intervals, strict acc@1 beside it. Secondary: L3, L3c,
A2, A2c, A3, A3c pooled; strict acc@5; cost and median wall time. Paired exact sign tests on pooled acc@1, in this
order: H1 U vs A2 (replication of ltest), H2 Uc vs U (context helps), then A2 vs L3, Uc vs A2c, L3c vs L3.
Predictions: L3 strict 15–30%, pooled 22–45%; A2 strict 40–58%, pooled 60–80%; U strict 45–62%, pooled 72–88%;
Uc pooled 78–93%; L3c within ±8 points of L3. H1: U − A2 +5..+15 points, p < 0.05. H2: Uc − U 0..+10 points, not
expected to reach p < 0.05 at n = 86. Contradictions: U pooled < 70%; U − A2 <= 0 (finalist gain does not
replicate); Uc pooled < U pooled (context hurts held-out); L3 pooled >= 55%.
Judging, fixed before any card exists: one blind pass over both variants (`pool.py cards lfresh+lfreshc`): pool =
top-1s of the 10 runs that are not strict gold; each unit judged once under the title question (the card shows the
lfresh query and 800 characters of maintainer text), and the `~c` question inherits that judgment, so the judge does
not see which system or variant produced a unit. Procedure as ltest (2026-12-05): 30-line previews, full source read
before rejecting a truncated unit, callers/component clauses, getter/setter rule, "uncertain" separate and counted as
not acceptable (count reported, plus the upper bound with uncertain = yes). Disclosed difference: ldevc cards showed
the context query; these show the title, as on ltest. Judge: Claude (same family, blinded, single judge); the frozen
blind list is saved for an independent judge (Codex) afterwards; neither set is revised after seeing the other.
After scoring, lfresh and lfreshc are spent. Estimated spend about $8.

**2026-12-07: split-piece open item quantified (LOG 2026-12-01 integrity note; change benchmarks, all spent).** Upper
bound without re-reading patches (`2026-12-lookup/split_bound.py`): a gold *class* unit can be a mislabeled method
only if a longer function/method chunk in the same snapshot file overlaps it. 37 of 1,625 change questions (2.3%)
have such a unit: fresh dev 5/96, fresh test 7/212, hold 5/303, hold2 4/300, hold3 5/320, poly test 5/120, swe dev
1/71, swe test 5/149, poly dev 0/54. So any change-set accuracy moves by at most ~2 points (5 at most on the small
fresh dev); a paired difference by at most the same number of questions. No benchmark edited; the
fix stays in `resolve.py`/`agent.locate` for lookup. Examples: matplotlib Axes vs Axes.hist, django
BaseDatabaseSchemaEditor vs _alter_field.

**2026-12-07 02:28: fresh chain started** (`chains/fresh_chain.sh`, log `.work/lookup/f_chain.log`), exactly as predeclared above.

**2026-12-07: fresh-set confirmation results (predeclared above; scored once; n = 86, 41 repos per variant).** All
10 runs completed without failures in 22 minutes (log `.work/lookup/f_chain.log`). One blind card pass over both
variants: 295 candidates, 60 acceptable, 67 uncertain, 168 not (`2026-12-lookup/pooled.jsonl` sha256 `89a1dfb4…`;
reasons `2026-12-lookup/fresh_judging_notes.md`; frozen blind list `fresh_candidates_blind.jsonl`).
acc@1, strict / pooled headline (uncertain = no; Wilson 95%) / upper bound (uncertain = yes):
- Title (`lfresh`): L3 16.3 / **26.7 (19–37)** / 39.5; A1 23.3 / 45.3; A2 44.2 / **57.0 (46–67)** / 82.6;
  A3 43.0 / 55.8 / 81.4; U 50.0 / **65.1 (55–74)** / 86.0.
- Full question (`lfreshc`): L3c 23.3 / **37.2 (28–48)** / 48.8; A1c 25.6 / 51.2; A2c 55.8 / **70.9 (61–79)** /
  89.5; A3c 55.8 / 72.1 / 93.0; Uc 61.6 / **82.6 (73–89)** / 93.0.
Paired pooled (exact sign test): H1 U vs A2 +11/−4 (p = 0.12); H2 Uc vs U **+17/−2 (p = 0.0007)**; A2 vs L3 +30/−4
(p < 0.0001); Uc vs A2c +13/−3 (p = 0.021); L3c vs L3 +13/−4 (p = 0.049). Also A2c vs A2 +19/−7 (p = 0.029), A3c vs
A3 +18/−4 (p = 0.004), U vs A3 +13/−5 (p = 0.096). Uncertain counts with context fall (U 18 -> Uc 9).
Spend $7.44 (qx $0.30, pick $1.31, agent $1.23, finalist $4.59 over 172 searches; U ~ $0.043 per search).
Against predictions: L3 strict/pooled, A2 strict, U strict and Uc pooled inside their ranges; A2 pooled (57 vs 60–80)
and U pooled (65 vs 72–88) below. Contradiction hit: U pooled < 70% (title-only). H1: effect in the predicted range
(+8 points) but not significant (predicted p < 0.05). H2: larger than predicted (+17.5 vs 0..+10) and significant
(predicted not). L3c outside ±8 (+10.5). The other contradictions (U − A2 <= 0, Uc < U, L3 >= 55) did not occur.
Reading: (1) title-only numbers replicate ltest, not dev: two held-out sets put the best title-only pipeline at
65–74% acceptable (dev 85–87.5%). (2) The asker's full message as the query is the largest confirmed gain: +17.5
points for the best pipeline, it helps every pipeline including offline, and the exact-function rate rises too
(U 50 -> 62, A2 44 -> 56, L3 16 -> 23), unlike on dev. (3) Best confirmed operating point: Uc, 83% acceptable
(73–89), 62% exact maintainer function, ~$0.04 and ~10–15 s per search. (4) Single judge (Claude, blinded, same
family); the uncertain rule moves numbers by 4–20 points; 40% of fresh queries were rewritten in pass q; ultralytics
contributes 15 of 86 questions. lfresh and lfreshc are now spent.

## 2026-12-08 — Claude — predeclaration D1: csearch stays offline, an AI only picks from its results (dev only)
Owner (2026-12-08): "I trust your judgement, go ahead" after the fresh-set result. Product change made: AGENTS.md T17
now says the skill passes the user's whole request as the query (+ a long-message robustness test). The project
rule I2 forbids generative calls inside csearch's query path; the best pipelines (A2/U) put Haiku expansion inside
the first stage. D1 asks how much of the gain survives when csearch is the plain offline hybrid and the AI only
picks from its results, i.e. what a calling agent could do with csearch's output under I2.
Configs (no qx/hyde; pick caches under new names so nothing is reused):
- P0 = L3 + Haiku pick of the offline top 100 (`pick=off-100x10-think-focus`, n=100 lines=10 think=1 focus=1).
- P1 = Sonnet finalist over P0's five + the Haiku agent's citations (`pick=fin-union-off-lk`, lean=1 think=0).
Both on `ldev` (title) and `ldevc` (full question). Reference rows already on dev: L3 26.1/46.6, A2 54.5/80.7,
U 59.1/87.5 (title); L3c 28.4/43.2, A2c 50.0/83.0, Uc 58.0/93.2 (full question) — strict/pooled.
Endpoints: strict acc@1 (primary) and pooled acc@1 (new top-1s judged with the 2026-12-05 procedure, title cards
then context cards, `~c` inherits as in C1). Predictions: P0 strict 40–50, pooled 65–78; P0c strict 40–52, pooled
68–82; P1 pooled 78–88; P1c pooled 85–93. Decision rule (stated now): if P1c is within 5 pooled points of Uc, the
offline-csearch + calling-agent design is a viable I2-compatible product path; if P0c trails A2c by >= 15 points,
expansion inside the search is essential. Dev only (no held-out set left): exploratory, never a confirmed number.
Estimated spend about $6.

**2026-12-08: D1 results (dev only; predeclared above).** All runs completed (log `.work/lookup/d1_chain.log`).
18 new top-1s judged with the 2026-12-05 procedure (notes `2026-12-lookup/ldevc_judging_notes.md`, D1 section).
acc@1 strict / pooled (95%), references in brackets:
- Title (`ldev`): P0 45.5 / 71.6 (61–80) [A2 54.5 / 80.7]; P1 53.4 / 84.1 (75–90) [U 59.1 / 85.2].
- Full question (`ldevc`): P0c 48.9 / 80.7 (71–88) [A2c 50.0 / 83.0]; P1c 58.0 / 92.0 (84–96) [Uc 58.0 / 93.2].
Paired pooled: P1 vs U +2/−3 (p = 1) title, +2/−3 (p = 1) full question; P0 vs A2 +5/−13 (p = 0.096) title, +5/−7
(p = 0.77) full question; P1 vs P0 +12/−1 and +12/−2; P1 vs agent alone +8/−1 (p = 0.039) and +10/−1 (p = 0.012).
Cost: pick $0.0071, finalist $0.030 per search (+ the agent's $0.007, cached) = ~$0.044, same as U; spend $6.52.
All four predictions inside their ranges. Decision rule: P1c is 1.2 points from Uc (within 5) -> the design "csearch
stays offline, the AI picks from its results" is viable under rule I2; P0c trails A2c by 2.3 points (< 15) ->
expansion inside the search step is not essential once the full question is used. With the title only, expansion
still helps the single pick (−9 points, p = 0.096) but not the finalist. Not confirmed on held-out data (none left);
the picker here is the research harness (Haiku pick, Sonnet finalist over the Haiku agent's citations), standing in
for a calling agent; the offline stage is the research config (granite-small + path prior), not the shipped jina.

## 2026-12-08 — Claude — predeclaration D2: the shipped offline engine on the lookup dev set
D1's offline stage was the research config (granite-small + path prior). csearch ships jina-embeddings-v2-base-code
and no path prior. D2 embeds the ldev repos with the shipped model through the product's own `LocalEmbedder`
(`embed.py jina-code`, same pinned weights and remote code) and scores, in the research harness (its BM25 and chunk
texts approximate the product's, so this is "product-like", not the CLI itself):
J0 = `model=jina-code fuse=rrf w=1` (shipped-like), J1 = J0 + `prior=1`, on ldev and ldevc; no model calls.
Endpoints: strict acc@1 and cov@100 (does the top 100 contain the answer: the ceiling for an AI picker).
Predictions: J0 strict 15–25% (L3 26.1), cov@100 70–82% (L3 82); ldevc similar or better. Decision rule: if J0's
cov@100 is >= 5 points below L3's on ldevc, the shipped default limits the D1 design and a default change
(granite-small + path prior) should go to the owner with an I8 before/after report; otherwise no change.
**D2 implementation change before any result (2026-12-08):** the first launch used the product's LocalEmbedder as
shipped (fp32, jina's 8,192-token window) and embedded every split's queries; it exhausted laptop memory and was
stopped after 13 minutes with nothing scored. Now: same pinned weights and remote code, but fp16, 2,048-token cap
(chunks are split near 1,500 tokens), batch 4, slices of 256 with the MPS cache cleared, only ldev/ldevc queries
(`QSPLITS`), one repo per process at low priority with a 30 s cool-down and a stop below 25% free memory
(`chains/d2_embed.sh`), run in parts. The stale fp32 query-vector file was deleted. Disclosed deviation from the
shipped settings: precision and length cap (affects only chunks above 2,048 tokens).

**2026-12-08/09: D2 results (dev, 69 of 88 questions; no model calls).** 24 of 27 ldev repos embedded with the
shipped model in throttled parts (`chains/d2_embed.sh`; free memory stayed >= 49%). The three largest repos (sympy
4 questions, vllm 14, airflow 1) were not run to spare the owner's laptop; all rows below use the same 69 questions
(`run.py --repos=...`). Shipped-like J0 (`model=jina-code fuse=rrf w=1`) vs research L3 (granite-small + prior):
- Title (`ldev`): acc@1 18.8% vs 29.0% (L3 better +7/−0, p = 0.016); cov@100 84.1% vs 84.1% (+2/−2); file@1 43.5
  vs 53.6% (+8/−1, p = 0.039). J1 (jina + prior): acc@1 18.8%, cov@100 87%.
- Full question (`ldevc`): acc@1 18.8% vs 30.4% (+11/−3, p = 0.057); cov@100 88.4% vs 92.8% (+4/−1, p = 0.38);
  file@1 49.3 vs 55.1%.
Against predictions: J0 strict inside 15–25; cov@100 above the predicted 70–82. Decision rule: J0's ldevc cov@100 is
4.3 points below L3's (threshold 5) -> rule says no default change is required for the "AI picks from the top 100"
design; the shipped engine's top 100 holds the answer almost as often. Not covered by the rule, reported as found:
for plain offline use the shipped model puts the right function first about 10 points less often (19% vs 29–30%),
consistent across both variants. A default switch would need the I8 eval report and the owner's sign-off.

## 2026-12-09 — Claude — predeclaration D3: switching csearch's default to granite-small + path prior
Owner, 2026-12-08 night: "do both" = run D2's three big repos AND pursue the default-model switch (I8 report first;
merging still needs the owner's final yes). Product change made in the working tree, uncommitted:
`DEFAULT_LOCAL_MODEL_ID` = `ibm-granite/granite-embedding-small-english-r2` (384-d, revision pinned
`2ab6fa8e…`, no remote code), and the research path prior (tests/examples/docs/generated ×0.3; `__init__.py`,
`index.ts/js`, `.d.ts` ×0.6) applied to the fused RRF score in `core/search` (confidence floor still uses the
unweighted score). Parameters copied from research, not tuned here. Evidence, all through csearch's own index and
query code: (1) the I8 harness on the G1 suites (flask + requests, 52 queries), old vs new model, prior on/off;
(2) `experiments/2026-12-lookup/product_eval.py`: 44 ldev questions in 14 repos (subset chosen before any result for
questions per indexing cost: marked, autogen, zustand, axios, solid, httpx, hatch, kit, fastapi, poetry, pydantic,
networkx, trl, xarray), each snapshot indexed by the product (tests included, as shipped), asked as title and as
full question, prior on/off; hit = top result overlaps a gold span (the harness rule); (3) D2 on all 88 once the big
repos finish; (4) index time and query latency. Predictions: new acc@1 above old by 5–12 points on (2), recall@5
similar. Decision rule: recommend the switch if, on (2), new+prior acc@1 >= old acc@1 in both variants, and recall@5
on (1) and (2) is no more than 5 points worse; otherwise report and recommend no switch. ldev is a dev set already
used by D2 (not held out). Deviation, disclosed: the old model runs in fp16 in (2) for time (the 2026-11-25 indexing
study found fp16 vectors identical to fp32); the new model runs exactly as shipped.
**D3 addendum, before the old-model run (night of 2026-12-09), exploratory:** the new model through the product path
scored far below the research harness on the same 44 questions (title acc@1 6/44 with prior vs research L3 strict
13/44; full question 11/44 vs 15/44), although the product's overlap rule is more lenient. Added, after seeing
that and before any old-model or variant result, a diagnosis of the product–research gap (not part of D3's rule):
`product_eval.py` now dumps each question's deep candidate lists (dense top 200, keyword top 100; the shipped
depth-40 cells are slices of the same lists, so shipped numbers are unchanged) and `variants` replays the fusion
offline: leg depth 100, dense leg restricted to implementation chunks (research embeds only those), never
returning module chunks, and the research-like combination. One index-time variant, `granite-hdr`, embeds the
research text (`path :: name` header + outside docstring) by patching `engine._with_relative_path` inside the
experiment process only. The old-model run was restarted (1 question done) to include the dumps; the first
new-model run is kept as `granite.v0.jsonl` and rerun with dumps (a determinism check).
**D3 diagnosis results (2026-12-09 ~02:00, exploratory, 44 ldev questions, new model):**
- Query-time fusion variants do not close the gap. With the shipped depth 40 and prior, title acc@1 is 6/44. Leg
  depth 100 gives 5; implementation-only dense 5; no module chunks 6; research-like fusion 4. On the full
  question every variant scores 11/44.
- Per leg, both product legs trail the research legs on the same questions, and research is scored strictly.
  Title rank 1 / top 40:
  - Dense: product 4/28, research 10/32.
  - Keyword: product 2/21, research 6/28.
- The determinism check passed: the rerun equals `granite.v0` on all 176 cells.
- `lexr` run (CPU only, no embeddings). It rebuilds the keyword index and query the research way, patched in the
  experiment process only. One FTS column holds every code word with its counts, plus the path and name, whole
  compound words plus their parts, light stemming, and the research stopwords. Before, the product indexed
  de-duplicated identifier parts, docstrings and `#` comments only: no term counts, no path, no `//` comments, no
  stemming.
  - Its keyword leg: title rank 1 / top 5 / top 40 = 6/18/28 (was 2/10/21); full question 8/17/35 (was 5/13/26).
  - Fused with the new model's dense leg (shipped depth and prior): title acc@1 13/44 (29.5%, was 6/44; +7/−0,
    p = 0.016). Full question 17/44 (38.6%, was 11/44; +8/−2, p = 0.11). recall@5 45.5% and 56.8% (were 43.2%
    and 54.5%).
  - This equals or beats research L3 on the same questions (13 and 15 strict). The keyword index is the main
    product–research gap.
- Not tuned on these questions: the research tokenizer dates from 2026-11 (v1 suites).
- Next:
  - Implement it in the product (working tree, uncommitted, owner sign-off needed).
  - Confirm through the product's own code and the I8 harness.
  - The header (dense-text) variant is still to run.
**D3 product change extended (2026-12-09 night, owner sign-off still needed):** the research keyword index is now in
the product. `core/index/lexical.py` adds `words()` (the research tokenizer: words with counts, compound + parts,
light stem). `build_fts_document` returns path + name + docstring + code words, and `prepare_fts_query` quotes
tokens and drops research stopwords. `core/index/store.py` moves to schema v3: a single-column `chunks_fts(words)`
rebuilt from stored chunks on first open, so old indexes upgrade in place. A test covers the v2 → v3 upgrade.
Equivalence check: the 44 questions through the product code (`product_eval.py run fake`) give keyword candidate
lists identical to the patched `lexr` run in all 88 question variants. So `<dense run>+lexr` combos are the product's
own output. The proposed default is now: granite-small, path prior, research keyword index. Before-numbers for the
I8 harness come from a clean worktree of HEAD 0cb6e7b (jina, old keyword index, no prior), so the old product is
measured, not approximated.
**D3 header variant (exploratory, 44 ldev questions, new model):** embedding the research text (`path :: name` +
docstring before the code; `granite-hdr`) instead of the bare code, both fused with the product keyword leg (`lexr`
dumps, because the patch also doubled path/name in that run's own FTS text):
- Title: acc@1 12/44 vs 13/44 (+1/−2); recall@5 25/44 vs 20/44 (+7/−2, p = 0.18).
- Full question: acc@1 17/44 both (+4/−4); recall@5 29/44 vs 25/44 (+4/−0, p = 0.125).
Recall in the top 5 may improve; the first answer does not. Not adopted in the product change (unproven, and
first-answer accuracy is D3's endpoint); listed as a candidate for a larger set.
**D3 results (2026-12-09 ~06:00; dev questions, not held out).** The old product is replayed from the dumped
candidate lists: the old-model run's dense leg fused with the first new-model run's keyword leg, which still used
the old keyword index (`jina+granite`, no prior). The new product is `granite+lexr` with the prior (`lexr` equals
the product's new keyword code, see above). Commands: `product_eval.py variants` and `product_eval.py compare`.
- (2) Product path, 44 questions, old vs new, acc@1 and recall@5 with paired sign tests:
  - Title: acc@1 4/44 (9.1%) vs 13/44 (29.5%), +11/−2, p = 0.022. recall@5 11 vs 20, +12/−3, p = 0.035.
  - Full question: acc@1 8/44 (18.2%) vs 17/44 (38.6%), +11/−2, p = 0.022. recall@5 14 vs 25, +13/−2, p = 0.007.
  - Predictions: acc@1 +5–12 points (actual +20 on both); recall@5 similar (actual +20 and +25). Above range.
- (1) G1 harness, 52 queries (flask + requests), hybrid recall@1 / recall@5 / MRR:
  - Before, from a clean worktree of HEAD 0cb6e7b: 0.173 / 0.481 / 0.282. This equals the committed
    `evals/REPORT_G1.md` byte for byte. vocab_gap recall@5 0.143; G1 FAIL.
  - After, from the working tree: 0.385 / 0.635 / 0.477. vocab_gap recall@5 0.143 (recall@1 0.000); G1 FAIL.
    `evals/REPORT_G1.md` is regenerated from it; a second run matched byte for byte.
- Decision rule: new acc@1 >= old in both variants (13 vs 4, 17 vs 8). recall@5 improves on (1) by 15 points and
  on (2) by 20 and 25 points. **The rule says recommend the switch.**
- Reported as found, not part of the rule: almost all of the gain comes from the keyword index and the path prior.
  The model is accuracy-neutral inside the product's hybrid search. Exploratory, paired, 44 questions:
  - Keyword index alone (old model, no prior): acc@1 title 7 vs 4 (+5/−2), full 12 vs 8 (+6/−2). recall@5 17 vs
    11 (+7/−1, p = 0.07) and 20 vs 14 (+9/−3).
  - Prior alone (new keyword index): old model title acc@1 +5/−0 (p = 0.062), full +3/−0, recall@5 +6/−0
    (p = 0.031) and +5/−0. New model title acc@1 +6/−0 (p = 0.031), full +4/−0. The prior never lost a question.
  - Model alone (both with the new keyword index and the prior), granite vs jina: acc@1 title 13 vs 12 (+3/−2),
    full 17 vs 15 (+6/−4). recall@5 20 vs 23 (+2/−5, p = 0.45) and 25 vs 25.
  - The research harness on the same 44 questions favours granite more: title 13 vs 9 (+4/−0, p = 0.125), full
    15 vs 10 (+7/−2, p = 0.18). There both models embed the `path :: name` header text; the product embeds bare
    code, which seems to suit jina better.
  - G1, old model + new keyword index + prior: hybrid 0.385 / 0.635 / 0.488, the same as granite overall.
    vocab_gap recall@5 is 0.214 (3/14 vs granite's 2/14), so **G1 PASSES with the old model and FAILS with
    granite**, by one question. Dense leg alone: granite 0.365 / 0.577 / 0.446 vs jina 0.212 / 0.481 / 0.301.
- (4) Cost, new vs old model:
  - Product index time for the 44 snapshots, incremental: 2,959 s vs 8,694 s, with jina in fp16. Background load
    differed between the runs, so this is rough (about 3x).
  - Median query time (title / full question): 36 / 38 ms vs 101 / 70 ms.
  - Download 94 MB vs 310 MB. Granite needs no remote code; jina runs pinned remote code. Vectors are 384 vs 768
    dimensions.
- (3) D2 on all 88 questions is still pending: sympy is embedded, vllm and airflow are running.
- Recommendation to the owner, whose call it is:
  - Ship the keyword index and the path prior; they are a clear win.
  - For the model, granite costs no accuracy in the product, indexes about 3x faster, answers queries 2–3x faster
    and drops remote code.
  - Its one cost is the G1 vocab_gap criterion: one query out of 14.
  - Keeping jina with the two fixes is the alternative that passes G1.
**D2 completed on all 88 questions (2026-12-09 07:50; dev; no model calls).** The big repos were embedded with the
shipped model through `chains/d2_embed.sh`, one repo per process: sympy 12,332 s (it shared the GPU), vllm
2,786 s, airflow 3,665 s. Free memory stayed at 67% or more. Scored with `run.py` and `compare.py`.
Shipped-like J0 vs research L3:
- Title: acc@1 20.5% vs 26.1% (L3 +7/−2, p = 0.18). acc@5 39.8% vs 47.7% (+9/−2, p = 0.065). cov@100 81.8% vs
  81.8% (+2/−2). J1 (prior): acc@1 20.5%, cov@100 85.2%.
- Full question: acc@1 20.5% vs 28.4% (+11/−4, p = 0.118). acc@5 46.6% vs 51.1%. cov@100 84.1% vs 88.6% (+2/−6).
- On the 19 big-repo questions alone, jina gets more first answers right: 5 vs 3 (title) and 5 vs 4 (full).
  This narrows the 69-question gap of about 10 points to 6–8.
- Decision rule: J0's full-question cov@100 is 4.5 points below L3's (threshold 5). It is unchanged on 88:
  no default change is required for the AI-picks design.
- This is D3's input (3). In the research harness the model gap stays in granite's favour but is not
  significant on 88. Through product code (D3 above) it is near zero once the keyword index and the prior are in.

## 2026-12-19 — Claude — program R90: 90%+ accurate, under 10 s, cheaper than Claude grep (predeclaration, phase 1–2)
Owner, 2026-12-19: "work with your recommendations" (D3 option (a) committed as b8924e0) and "all i want is the
result, overall high accuracy (lets say 90%+) fast (lets say under 10s) and cheaper than claude grep. if you deem any
one of multiple of those metrics impossibly, i need you to prove me why ... otherwise keep going at it with
different approaches." Operational definitions, fixed now, before any run:
- Task: "where is X" lookup with the asker's whole message (`ldevc` for development). Claims of 90% need a new
  held-out lookup set (all others are spent); dev overestimated held-out by ~10 points last time (Uc 93 -> 83).
- Accuracy: acceptable first answer, blind-judged with the 2026-12-05 procedure, "uncertain" counted as wrong; exact
  maintainer function reported alongside.
- Speed: median end-to-end wall seconds per search, < 10 s, one search at a time (concurrent runs are rough and are
  re-timed one at a time on a subsample before any claim); p90 reported.
- Cost: mean USD per search at API prices (CLI `total_cost_usd`), below the "Claude grep" reference: Claude Code
  itself answering with Read/Grep/Glob in an export of the snapshot (`agent.py`, the user's settings, default effort).
- Model versions: the CLI aliases now resolve to `claude-haiku-5-5` and `claude-sonnet-5-5`; earlier runs did not
  record versions, so every R90 run is made fresh under the full model id and nothing old is mixed in.
Phase 1, the bar (dev, 88 questions):
- E1 = Sonnet 5.5 agent. Predicted acceptable 82–92%, exact 50–65%, median 25–60 s, $0.08–0.20 per search.
- E1h = Haiku 5.5 agent. Predicted acceptable 72–85%, median 8–15 s, $0.006–0.015.
Phase 2, fast pipelines (offline stage = L3 on the full message; no agent):
- F1 = L3 top 100 -> Haiku 5.5 pick (think, focus, 10 lines each) -> Sonnet 5.5 finalist over the pick's 5 (lean, no
  reasoning, 150 lines each). Predicted acceptable 80–90%, median < 10 s, ~$0.035.
- F2 = F1 with `--effort low` on both calls. Predicted within 3 points of F1, median 20–40% faster.
Decision rule: a pipeline goes to held-out confirmation if its acceptable accuracy is within 3 points of E1's (or
above), its median is < 10 s, and its cost is below E1's. If none qualifies, phase 3 tries accuracy levers (stronger
or better-informed finalist, product first stage, union with a fast agent under a deadline) before any confirmation.
Hard-limit track, run alongside: every miss of the best system gets a source-based autopsy as pool miss (no
acceptable answer in the top 100), selection miss, or question/label problem (underspecified question, several
equally valid answers, wrong gold). A limit is only claimed if the label/question share alone exceeds 10% on held-out.
Estimated spend ~$19 at API prices (plan usage): E1 ~$11, E1h ~$1, F1 ~$3.5, F2 ~$3.5.
**R90 phase 2 results (dev `ldevc`, 88; 2026-12-19 ~16:00).** Run with `chains/r90_chain.sh`, 4 concurrent calls
(times rough). 8 new top-1s judged blind (notes `2026-12-lookup/ldevc_judging_notes.md`, R90 section: 2 accepted,
2 uncertain, 4 rejected). Acceptable first answer (95%) / exact / median and p90 seconds (pick + finalist; the
offline stage adds well under 1 s) / cost per search:
- F1 (default effort): 79/88 = 89.8% (82–95) / 56.8% / 8.2 s, p90 12.1 s / $0.030. Pick alone 78.4%.
- F2 (`--effort low` on both calls): 79/88 = 89.8% (82–95) / 54.5% / 7.7 s, p90 10.3 s / $0.025. Pick alone 84.1%.
- Paired, acceptable: F2 vs F1 +0/−0 (the same questions right); F2 vs P1 (D1's best, with the Haiku agent,
  ~$0.044) +2/−4, p = 0.69; F2 vs U (A5lk) +3/−6, p = 0.51; F2 vs the old Haiku agent A3 +9/−2, p = 0.065.
- Predictions: F1 80–90% and < 10 s, ~$0.035 -> inside (cost lower); F2 within 3 points and 20–40% faster -> same
  accuracy, only ~6% faster at the median (thinking was already short), 15% at p90.
- Next (exploratory, not in the predeclaration): F2 on `lfreshc` (spent held-out set, used as a second dev set with
  the stricter judging procedure) to estimate the dev-to-held-out drop before building a new set.
**R90 pause (2026-12-19 16:00):** the owner's 5-hour usage limit stopped E1h (55/88), F2 on lfreshc (60/86 picks)
and G1 (46/88). Completed calls are cached; rerunning the same commands resumes. E1 (Sonnet agent) not started.

## 2026-12-21 — Claude — R90 held-out lookup set 3 (`lheld` / `lheldc`), rules fixed before mining
Why: every lookup set is spent; R90's 90% claim needs a new held-out set. Repos: `mine.py HELD`, 240 large
Python/JS/TS projects absent from REPOS, MORE, FRESH, every benchmark file and every clone so far (checked by script
against 315 used repos; aws-sdk-js-v3 dropped before mining as mostly generated code). Mining: the same two windows
as the fresh set (2024-06-01..now and 2023-01-01..2024-05-31), separate files `candidates.held*.jsonl`. Card order:
v1, then fresh, then held, so earlier card positions do not move. Review: the same two passes, rules and caps as
v1/fresh (LOG 2026-12-01 and 2026-12-06), by Claude, question before answer; `lheldc` = title + body with links
removed, as for `lfreshc`. Target size >= 150 questions (cap 15 per repo). No pipeline is run on these questions
until the configurations to confirm and their predictions are predeclared; scored once.

**R90 phase 1–2 complete (2026-12-21, dev `ldevc`, 88).** Usage came back; the stopped runs resumed from cache.
Acceptable first answer (95%) / exact / median and p90 s / mean cost per search:
- E1 = Claude grep, Sonnet 5.5 (`agent.py`, Read/Grep/Glob, default effort): 78/88 = 88.6% (80–94) / 56.8% /
  8.6 s, p90 12.1 s / $0.112. Predicted 82–92%, 25–60 s, $0.08–0.20: accuracy and cost inside, far faster.
- E1h = Claude grep, Haiku 5.5: 75/88 = 85.2% (76–91) / 56.8% / 11.5 s, p90 19.5 s / $0.005. Predicted 72–85%,
  8–15 s, $0.006–0.015: inside, slightly cheaper.
- F2 (from phase 2): 79/88 = 89.8% / 54.5% / 7.7 s, p90 10.3 s / $0.025 (pick $0.0035, 5.4 s; finalist $0.022,
  2.2 s). Paired, acceptable: F2 vs E1 +6/−5 (p = 1.0); F2 vs E1h +8/−4 (p = 0.39).
- G1 (finalist reasons first) 88.6%, G2 (finalist over 8) 88.6%: no gain over F2 (each −1, p = 1.0). Dropped.
- **Decision rule (predeclared): F2 qualifies** (above E1, median < 10 s, 4.5x cheaper than E1). F1 also qualifies
  but is slower and dearer for the same answers. Note for the report: Haiku grep is 5x cheaper than F2 but less
  accurate and slower; the predeclared reference is the Sonnet agent (Claude Code's default class).
**F2 on `lfreshc` (spent; second dev set, judged with the stricter 2026-12-06 procedure).** 13 new top-1s judged
blind (notes `fresh_judging_notes.md`, R90 section: 4 accepted, 6 uncertain, 3 rejected). F2 65/86 = 75.6% (66–83),
exact 57.0%, pick alone 73.3%; the earlier U (A5lk, with the Haiku agent) 82.6%. The 14-point dev-to-fresh drop is
mostly judging strictness, not retrieval: of F2's 21 fresh misses, 13 are "uncertain" top-1s (plausible neighbours:
the function the asker names, a caller, a declaration, the other half of a mechanism), 3 are selection errors (an
accepted answer among the finalist's 5), 1 is in the pick's 100 and 4 are not in the top 100 (3 in ultralytics,
whose v5/v8 trees duplicate most functions). On ldevc F2 has 0 uncertain top-1s; ldevc was judged mostly before the
stricter procedure. Counting uncertain as right, F2 is 78/86 = 90.7% on fresh. The headline stays strict.
Finalist vs pick: on fresh they disagree on 29 questions and are each right about half the time (pick 16,
finalist 18), so the finalist's preference among neighbours, not the pool, is the main lever.
**Phase 3, first lever (exploratory, dev sets only): H1 = F2 with a finalist prompt that spells out what counts as
the answer** (`finalists.py prompt=2`: where the behaviour is decided or computed, over callers, dispatchers,
pass-throughs, declarations, and a named function that only delegates). Prediction: fresh +3 to +6 points (fewer
uncertain top-1s), dev within ±2. Also E1 on `lfreshc` (~$10) for a like-for-like reference under strict judging.
**H1 result (2026-12-21): no effect.** ldevc 78/88 = 88.6% (F2 89.8%; paired +0/−1), lfreshc 65/86 = 75.6% (F2
75.6%; +2/−2), uncertain top-1s on fresh 13 -> 13. Prediction (+3 to +6 on fresh) failed. Spelling out the judging
criteria does not move the finalist off the plausible neighbours, which is what one expects if those questions are
ambiguous rather than the finalist careless. Dropped; F2 stays the candidate.
**Pool vs selection on fresh (2026-12-21, exploratory).** The expanded first stage (Haiku HyDE + terms, a 5.2 s
call) holds a strict gold unit in its top 100 for 0.99 of dev and 0.94 of fresh questions (L3: 0.89, 0.88). Adding
its top 3/5/8 to the pick's 5 lifts the share of fresh questions with an acceptable answer among the finalist's
candidates from 77 to 78/79/80 of 86 (dev 84 -> 87). The finalist turns 65 of those 77 into a correct top-1: on 12
it prefers a plausible neighbour. Majority votes over existing runs gain at most 2. E1 (Sonnet grep) on lfreshc
finished; 2 of its top-1s await judging (session stopped at the usage limit).
**E1 (Claude grep, Sonnet 5.5) on `lfreshc` (2026-12-23).** 65/86 = 75.6% (66–83) acceptable, exact 58.1%,
17 uncertain top-1s; median 10.6 s, p90 14.4 s; $0.053 per search (dev $0.112; smaller repos). Paired: F2 vs E1
+6/−6 (p = 1.0); U (A5lk) vs E1 +9/−3 (p = 0.15). So under the strict procedure the reference agent itself scores
76% on unseen questions, the same as F2, and its misses are even more often plausible neighbours (17 of 21). Counting
uncertain as right: E1 95.3%, F2 90.7%, U 93.0%. Evidence for the hard-limit track (label ambiguity), not yet the
predeclared test (that is the autopsy on the new held-out set).

## 2026-12-23 — Claude — R90 confirmation predeclaration (written before `lheld` is built; no system output exists)
Pass q on the held-out repos is done: 804 threads reviewed, 85 kept from 44 repos (pass a and the build follow; the
size is reported as is, target was >= 150). A capped agent cannot join the fast pipeline: within 7 s only 2–20% of
agent runs finish (agent.py walls on ldevc/lfreshc), so no agent union is confirmed.
Configurations on `lheldc` (title + body, ids `~c`), each run once, judged in one blind pooled pass (2026-12-05
procedure, the stricter 2026-12-06 reading used on lfresh; uncertain = wrong in the headline):
- F2 (the candidate): `model=granite-r2-small fuse=rrf w=1 prior=1` top 100 -> `pick.py` Haiku 5.5 @low (n=100,
  lines=10, think=1, focus=1) -> `finalists.py` Sonnet 5.5 @low (lean=1, think=0, k=5). **workers=1** on both, so
  every wall time is a one-at-a-time measurement.
- E1 (reference, "Claude grep"): `agent.py model=claude-sonnet-5-5` (Read/Grep/Glob), workers=3 (time is rough).
- E1h (cheap reference): `agent.py model=claude-haiku-5-5`, workers=3.
Predictions: F2 acceptable 72–84% (dev 89.8, fresh 75.6), uncertain top-1s 8–18%; E1 within ±6 points of F2;
E1h 3–12 points below E1. F2 median 6–9 s (+ < 0.5 s offline first stage), p90 < 13 s, $0.022–0.032 per search;
E1 $0.05–0.12.
Decisions, fixed now:
- Accuracy target met iff F2's strict acceptable share is >= 90%. Lenient (uncertain counted right) is reported
  next to it, never as the headline.
- Speed target met iff F2's median (pick + finalist, one at a time) plus 0.5 s is < 10 s.
- Cost target met iff F2's mean cost is below E1's on the same questions.
- Hard-limit autopsy: every question the best of F2/E1/E1h misses is classified from source as pool miss, selection
  miss, or question/label problem (several equally valid answers, underspecified question, wrong gold). A hard limit
  on strict accuracy is claimed only if the question/label share exceeds 10% of all questions AND the implied
  ceiling, 1 - share * (1 - 1/k) with k the number of equally valid answers per such question (median), is < 90%.
**F3 (exploratory, dev sets only; 2026-12-23).** F2 whose finalist also sees the expanded first stage's top 3
units missing from the pick's five (`finalists.py extra='<S spec>:3'`; in a product the Haiku expansion call runs
in parallel with the pick, so latency ~ max(5.2, 5.4) + finalist). Prediction: fresh +0 to +3, dev +0 to +2. It
joins the confirmation only if it beats F2 on fresh by >= 2 questions without losing on dev, and the amendment is
written before `lheld` is built. Opus as finalist is not tried: ~$0.055 per search would match E1's fresh cost
($0.053), failing the cost target.
**F3 result: not included.** ldevc 80/88 = 90.9% (F2 89.8; paired +3/−2), lfreshc 66/86 = 76.7% (F2 75.6; +3/−2),
uncertain on fresh 13 -> 10; finalist $0.037 (F2 $0.022), finalist median 2.8 s. +1 question on fresh is below the
predeclared bar (+2). The confirmation stays F2 / E1 / E1h as predeclared.
**Held-out set 3 built (2026-12-23), frozen before any system ran on it.** Pass q kept 85 of 804 threads; pass a
(maintainer link checked against the code at the snapshot) kept 62 questions from 32 repos (`lheld`, full-question
`lheldc`). Below the >= 150 hoped for; scored as is rather than mining a second wave, because n = 62 already
separates 76% from 90% (Wilson 95%: 64-85% vs 80-95%). Dropped in pass a: module-level or missing-file links, test
links, and links that do not answer the question as asked. The predeclared configs (F2, E1, E1h) run now via
`chains/r90_held_chain.sh`; F3 is not included (below its bar).

## 2026-12-24 — Claude — R90 confirmation on held-out set 3 (`lheldc`, 62 questions, scored once)
One blind pooled judging pass (96 candidates; notes in `2026-12-lookup/held_judging_notes.md`).

| | Acceptable first answer (95% CI) | Uncertain | Lenient | Median time | Cost per search |
|---|---|---|---|---|---|
| F2 (offline top 100 -> Haiku pick -> Sonnet finalist, low effort) | 48/62 = 77.4% (66–86%) | 9 | 91.9% | 8.6 s (p90 10.5), one at a time | $0.030 |
| E1, Claude grep, Sonnet 5.5 | 43/62 = 69.4% (57–79%) | 14 | 91.9% | 12 s (workers=3) | $0.061 |
| E1h, Claude grep, Haiku 5.5 | 44/62 = 71.0% (59–81%) | 11 | 88.7% | 14 s (workers=3) | $0.005 |
| F2's pick alone (Haiku) | 39/62 = 62.9% | 15 | | | |
| L3 offline only | 13/62 = 21.0% | 18 | | | |

Paired: F2 vs E1 +9/−4 (p = 0.27), F2 vs E1h +8/−4 (p = 0.39), E1h vs E1 +7/−6, finalist vs pick +13/−4 (p = 0.049).
Predictions: F2 77.4% inside 72–84 (yes); uncertain 14.5% inside 8–18 (yes); E1 within ±6 of F2 (no: −8.0);
E1h 3–12 below E1 (no: +1.6); F2 median 8.6 s inside 6–9 (yes), p90 10.5 < 13 (yes), cost $0.030 inside
0.022–0.032 (yes); E1 $0.061 inside 0.05–0.12 (yes).
**Decisions (as predeclared):**
- Speed MET: 8.6 + 0.5 = 9.1 s < 10 s (p90 10.5 s).
- Cost MET: $0.030 vs E1 $0.061 on the same questions (2.0x cheaper).
- Accuracy NOT MET: 77.4% strict (upper 95% bound 86%), 91.9% lenient. F2 is the most accurate of the three
  systems; the oracle best-of-three is 53/62 = 85.5%.
**Autopsy (F2's 14 misses, classified from source):**
- Question/label problems, 6 (9.7%): the asker names the function the system returned (SB3 `_sample_action`,
  `ReplayBuffer.sample`, `collect_rollouts` in the unscale question), or there are two defensible places
  (Flowise trace set-up for assistants vs chains, umami's distinct-session count vs session hashing, nicegui
  `schedule_browser` vs its nested `in_thread`). Median k = 2.
- Selection misses, 5: an acceptable unit was in the pick's five and the finalist chose a neighbour (SB3
  `SACPolicy._build`, litgpt `fit`, freqtrade `ft_stoploss_adjust`, postgres `types` containing `serialize`, voila
  `_load_jupyter_server_extension`).
- Pool misses, 3: nothing acceptable in the pick's five (Flowise `processPrediction`, mkdocs
  `findAnnotationMarkers`, both found by E1; torchmetrics, found by nobody).
- Hard limit NOT established: the question/label share 9.7% is below the 10% bar, and the implied ceiling is
  1 − 0.097 × 0.5 = 95% > 90%. Fixing all 8 selection and pool misses would give 56/62 = 90.3%, so 90% strict is
  not ruled out, but it needs almost every non-label miss fixed.
- Dev overstated accuracy: ldevc 89.8% vs lfreshc 75.6% vs lheldc 77.4%. The two unseen sets agree; dev was tuned
  on. All three sets are now spent (development data from here on).
**P1 (selection-capability probe on spent sets, 2026-12-24).** Same pick and five candidates as F2; the Sonnet 5.5
finalist at effort high and reasoning first (`think=1`), on lfreshc and lheldc. Question: is the selector the
limit (then a stronger selection step can reach 90%) or the labels (then a stronger selector gains little)?
Prediction: +0 to +4 questions per set; latency likely breaks 10 s, so this is a probe, not a candidate.
**P1 result: no gain.** lfreshc 63/86 = 73.3% (F2 75.6; paired +1/−3), lheldc 50/62 = 80.6% (F2 77.4; +4/−2);
pooled over both 113/148 for each. Where the two finalists disagree (18 questions) each is right about half the
time. More reasoning by the same model does not improve selection; finalist $0.026, median 5.1 s.
**G3 (spent sets as development data, 2026-12-24).** Graph signal for selection. Offline check first: adding the
units that the pick's top 2 call or contain (name-matched calls, nested functions) would bring an acceptable unit
into reach for only 1 of 44 F2 misses (ldevc 0/9, lfreshc 0/21, lheldc 1/14), so expansion is dropped. 26 of
the 44 misses already had an acceptable unit among the five. G3 = F2 + the finalist sees the call/contain edges
among its five (`finalists.py graph=0`) and one sentence that a caller/wrapper/container is usually not the
answer. Prediction: +0 to +3 per set. Bar to continue: >= +3 net over lfreshc + lheldc with no loss on ldevc.
**G3 result: worse, dropped.** ldevc 78/88 (F2 79; +0/−1), lfreshc 62/86 (F2 65; +1/−4), lheldc 45/62 (F2 48;
+1/−4); uncertain top-1s rise (fresh 13 -> 17, held 9 -> 13). Telling the finalist which candidates call or
contain which pushes it toward callees and members that are not the maintainer's spot as often as toward ones that
are. Selection-side changes tried so far, all on the same pick: reasoning first (G1), 8 candidates (G2), an
explicit definition of the answer (H1), the expanded search's extra candidates (F3), effort high (P1), call/contain
relations (G3): none beats F2 by more than noise, two are worse.
**O1 (owner-approved Opus probe, 2026-12-24; spent sets as development data).** F2 with only the finalist model
swapped to Opus 5.5 (same pick, same five candidates, effort low, no reasoning first, lean): `finalists.py
r90-o1-fin <split> ... model=claude-opus-5-5@low think=0`. On lfreshc and lheldc (148 questions), then ldevc if
usage allows. Question: is the chooser's model capability the limit? Reading: >= +8 net over the two unseen sets
(to ~82%+) says yes and justifies a held-out set 4 with an Opus finalist (cost permitting); <= +3 says the
remaining misses are mostly not fixable by a stronger chooser. Prediction: +2 to +7.
**O1 result (Opus 5.5 finalist): no meaningful gain.** lheldc 49/62 = 79.0% (F2 77.4; paired +4/−3), lfreshc
66/86 = 76.7% (F2 75.6; +4/−3), ldevc 76/88 = 86.4% (F2 89.8; +1/−4). Unseen sets together: +2 net (115 vs
113 of 148), below the predeclared +8 bar; by the reading fixed before the run, the remaining misses are mostly not
fixable by a stronger chooser. Opus finalist $0.047 per search (F2 total would be ~$0.051), median 2.4 s.
Where F2 and O1 disagree each is right about half the time (lfreshc 20 disagreements: 10 vs 11; lheldc 14: 7 vs
8), the same pattern as P1. Oracle over every system run on each set (12 on lfreshc incl. the agents and the slow
A-pipelines, 7 on lheldc): 79/86 = 91.9% and 56/62 = 90.3%. So the right answer is usually found by something,
but no chooser tried (Haiku, Sonnet low/high, Opus, with or without reasoning, definitions, relations, more
candidates) separates it from its defensible neighbour better than chance once they differ.
**Status of R90:** speed and cost met on the held-out set; strict accuracy 77–79% on both unseen sets with every
approach tried; lenient ~92%. The predeclared hard-limit test is not met (label share 9.7%), so impossibility is
not proven; but the chooser-strength lever is now exhausted, and the remaining options change the target's
definition or the product (owner decisions): report lenient accuracy, return two answers, or stop here.
**Top-2/3 for the owner's decision (F2, no new runs; lower bounds, unjudged 2nd/3rd answers count as wrong):**
lfreshc top-1 75.6%, top-2 >= 81.4%, top-3 >= 83.7%; lheldc 77.4%, >= 87.1%, >= 88.7%.

## 2026-12-24 (later) — Claude — R90b: owner hands over the target definition; product-path measurements

Owner (2026-12-24): "keep pushing until we met a hard limit/or you can prove we've reached one. you may also adjust
the goals/criterias/product direction as you see fit (that fits the general idea of this project)". Codex's review
(`2026-12-lookup/PEER_REVIEW_2026-12-24.md`) is taken on board: the ceiling formula used before does not bound a
task where several answers can earn credit (dropped), product claims need the path a user runs, and the timing
proxy (+0.5 s for the first stage) was optimistic.

**Other success measures for F2 on the two unseen sets (spent; no new model calls; F2's ranks 2–5 judged blind
with the same pooled cards, `pool.py cards <split> <max> F2` + `topk`):**

| F2 | lfreshc (86) | lheldc (62) | both (148) |
|---|---|---|---|
| exact first answer (strict acc@1) | 75.6% | 77.4% | 113 = 76.4% |
| right code in the top 3 (strict success@3) | 83.7% | 88.7% | 127 = 85.8% |
| right code among the five shown (strict success@5) | 89.5% | 91.9% | 134 = 90.5% |
| first answer in the right file (file@1, gold or accepted unit) | 82.6% | 87.1% | 125 = 84.5% |
| first answer exact or an objective neighbour (same file / named by the asker / direct call or containment) | 84.9% | 88.7% | 128 = 86.5% |
| first answer exact or judged defensible neighbour (lenient) | 90.7% | 91.9% | 135 = 91.2% |

None of the extra 2nd–5th answers graded today was acceptable beyond what gold already gave; 13 were recorded as
uncertain. 15 of F2's 22 "uncertain" first answers have an objective link to an acceptable unit; 7 rest on
judgment alone. Sonnet grep (E1) is better on file@1 (86.0% / 88.7%) but worse on the exact unit.

**Why 90% exact-first-answer is out of reach for this design (measured, not a formula):** the chooser can only
return one of its five candidates, and an acceptable one is among them on 134/148 = 90.5% of unseen questions. 90%
exact would need the chooser right on >= 133 of those 134. Measured conditional selection accuracy: Sonnet low
113/134 (84%), Sonnet high + reasoning 113, Opus low 115 (86%); Haiku-only ordering lower. No chooser tried comes
within 18 questions. A different architecture would have to raise both the five-candidate recall and selection;
the agents tried (E1, E1h, capped agents) are slower and less exact. This is a limit of the tested design and
models, not a proof for every possible system.

**Where the five-candidate misses come from (14):** 10 have no acceptable unit in the first stage's top 100 at all
(pick never saw it); 4 were in the top 100 (ranks 32–80) and the Haiku pick left them out. Query expansion (Haiku
HyDE + terms, spec S) raises first-stage gold coverage (lfreshc top-20 56 -> 68, top-100 76 -> 81; ldevc top-100 78
-> 87), but on the questions F2 misses it adds little: F2's five plus S's top 8 holds gold on 79/86 lfreshc (+2) and
86/88 ldevc (+2).

**Product-path timing (Codex #7), measured on a real index (axios, granite-small, cold `csearch query` process):**
4.4–6.3 s, of which ~1.9 s were Hugging Face Hub update checks on every query although the model is cached. Fix
(product): `LocalEmbedder` loads with `local_files_only=True` first and falls back to downloading only when the model
is missing -> cold query 2.6–2.7 s, same results, no network on query. A `claude -p` call costs ~2.4 s wall for a
one-word answer (API ~0.6 s): ~1.8 s is CLI start-up; starting the process early and writing the prompt later hides
~0.9 s of it. Estimate for F2 on the product path with both calls pre-started: ~2.7 + 4.6 + 1.4 = ~8.7 s.

**Decision (R90b, replaces the R90 accuracy definition):** the product returns a ranked list of five (CLI default,
skill, schema), read by a coding agent; the plan of record's go/no-go metric was recall@5. Primary accuracy target:
**strict success@5 >= 90%** (an acceptable unit among the five returned). Exact first answer (strict acc@1), lenient
acc@1 and file@1 are always reported next to it. Speed: **median end-to-end < 10 s measured on the product path**
(process start to output, both model calls included). Cost: below Claude grep (Sonnet agent) on the same questions.
Confirmation on a new held-out set 4 (new repos), predeclared before it is built. The research pipeline becomes an
opt-in product command so the confirmation measures what users run (scope change under the owner's 2026-12-24
grant; `query` stays LLM-free).

**F4 (next, spent sets as development data):** F2 + recall margin: a Haiku 5.5 expansion call starts with the
question (in parallel with the pick), its first stage's top 5 units missing from the pick's five join the finalist,
which ranks all (<= 10) and returns the best five (top 8 would put the finalist near $0.06 per search, about Sonnet
grep's cost; run on lfreshc + lheldc only, to spare the owner's usage). Bar to replace F2: success@5 pooled over lfreshc + lheldc >= +3
vs F2 with acc@1 not worse by more than 1 net, and a product-path median < 10 s. Prediction: +1 to +4 on success@5,
acc@1 +0 to +2.
**Held-out set 4 mining rule (2026-12-24, fixed before mining).** Repos: `2026-12-lookup/set4_repos.txt`, a seeded
random sample (seed 20261224) of 420 from GitHub search results (python/typescript/javascript, > 2500 stars, pushed
after 2025-10-01, not archived, issues on, < 400 MB, no list/tutorial-like names), minus every repo mined or cloned
before (full and short name, so renamed repos are excluded too). Mining, pass q and pass a use the same filters and
review rules as sets 1–3 (`mine.py --set=set4`, then `fresh_review.py`), cap 15 questions per repo. Whether set 4 is
used, and for which frozen system, is decided after the product-path (K1) and F4 results, and written here before
any system runs on it.
**F5 (2026-12-24, spent sets as development data; written before results).** The expanded first stage with Haiku
5.5 (S55: `hyde=h55 qx=h55`, the lookup expansion prompt, lean, effort low) has gold in its top 100 on 97% of
lfreshc and 98% of lheldc (plain first stage: 88% / 92%). F5 = the same pick and finalist as F2 (n=100, lines=10,
think, focus; Sonnet 5.5 low, lean, no reasoning) but the pick reads S55's top 100; pick lean=1 to match the
product. Expansion must finish before the pick, so the product path is expand (~5.4 s, starts with the question)
-> pick -> order: ~10 s; F5 is only worth a latency fix if it clears the bar. Bar: success@5 pooled over lfreshc +
lheldc >= 138/148 (F2 + 4) with acc@1 not worse than F2 by more than 1 net. Prediction: success@5 137–141, acc@1
+0 to +4.
**F4 result: dropped.** success@5 lfreshc 77/86, lheldc 57/62 = 134/148, identical to F2 (bar +3); acc@1 66 + 46 =
112 vs F2 113 (lfreshc +4/−3, lheldc +1/−3). Finalist $0.044 per search (F2 $0.023), median 2.65 s. The expanded
stage's top 5 rarely hold what the pick's five lack; when they do, the finalist does not rank it into the five.
**F5 result: fails its bar.** Judged blind (all ranks, 0 unjudged misses): success@5 lfreshc 80/86, lheldc 56/62 =
136/148 = 91.9% (F2 134; bar 138); acc@1 68 + 46 = 114 (F2 113). The expansion fixes coverage (only ~4 golds left
outside the top 100) but the Haiku pick then drops ~8 golds it now sees, so the net gain is +2. A product F5 needs the
expansion before the pick (short prompt `h55s`: median 4.4 s, p90 5.1 s, coverage@100 0.95 / 0.97 vs 0.97 / 0.98 for
`h55`), which puts it at ~10–12 s. Not adopted.
**Set 4 mining, second window (2026-12-24).** As for sets 1–3, set 4 is mined in both windows: 2024-06-01..now
(running) and then 2023-01-01..2024-05-31 (`--since=2023-01-01 --until=2024-05-31`, chained after the first; log
`mine_set4_old.log`). The first window yields about one candidate thread per repo (163 from 164 repos), so one
window would give ~30 usable questions.
**K1 interruption and product fix (2026-12-24).** The product-path run stopped after 32 of 62 lheldc questions:
`index_repository` crashed on esphome's `async_thread.py` (`class AsyncThreadRunner[T]`, Python 3.12 syntax; the
product runs on 3.11 and its Python chunker uses `ast`). The research index (build.py) already skips unparsable files
("index nothing for it, as the product would"); the product did not. Fix: `index_repository` now indexes such a file
empty with a warning (SyntaxError, UnicodeDecodeError, ValueError, RecursionError) and records its hash; test added.
This matches the research behaviour, so F2/K1 parity holds. The remaining questions resume after the lfreshc run
(`ask_eval2.log`); the already-finished rows are unaffected (indexing only).

**R90b K1 result (2026-12-24 evening; `csearch ask` through the product path, one fresh process per question, both
spent sets, judged blind with the pooled procedure; uncertain counts as wrong).**
- lfreshc: success@1 61/86 (70.9%), @3 68, @5 72/86 (83.7%). F2 on the same questions: 65 / 72 / 77 (89.5%).
- lheldc: success@1 46/62 (74.2%), @3 52, @5 53/62 (85.5%). F2: 48 / 55 / 57 (91.9%).
- Pooled: K1 success@5 125/148 (84.5%), acc@1 107/148 (72.3%); F2 134 (90.5%) and 113 (76.4%).
- Time: median 7.64 / 7.67 s, p90 8.87 / 8.86 s, 0 fallbacks (indexing reported apart).
- So the shipped `ask` is 9 questions (6 points) below the research pipeline it copies. 18 questions differ at @5:
  F2 only 13, K1 only 5.
**Diagnosis (exploratory).** `ask_eval.py cov` on the nicegui question F2 gets at rank 1 and K1 misses
(`DisableableElement.is_ignoring_events`): the product and research indexes hold the same 19,409 units, but the
gold is outside the product's 100 candidates (research: rank 13). Per leg (`legs.py` scratch): keyword ranks are
alike (product 2214, research 2061); the dense leg is the gap, product rank 270 vs research 5, same model. The
product embeds the bare chunk text; research embeds `path :: name` + an outside docstring + the code (the D3
`granite-hdr` variant, never shipped: +4/−0 recall@5 on 44 ldev questions, first answer unchanged). Two smaller
differences: the product pool after dropping module chunks and repeated symbols is ~72 candidates, not 100; and the
pick excerpts weight query words by idf over the candidates only (a shortcut flagged in `ask.py`), not the repo.
**R90c K2 predeclaration (written before any K2 output; spent sets, so exploratory/dev evidence only).** Product
change: vectors embed `path :: name` header + outside docstring + code (`engine.embedding_text`, index meta
`embedding_text=path-name-v1`; an index embedded the old way is rebuilt once); `ask` searches 150 deep and keeps the
first 100 distinct non-module candidates; pick excerpts use repo-wide idf (`IndexStore.document_frequencies`, FTS5
vocab). Run: `RUN=k2 ask_eval.py run lheldc`, then lfreshc, same procedure as K1; rows also store `ask`'s 100
candidates. Judge new units blind with the pooled procedure. Adopt the change if K2 success@5 pooled > K1 (125)
and K2 acc@1 >= K1 (107); report candidate coverage@100 (gold or judged-ok unit in the pool) for K1-equivalent
search is not available, so coverage is compared to research F2's top 100. Prediction: K2 success@5 128-136.
The held-out confirmation stays set 4, predeclared separately before any system runs on it.
**R90c F6 predeclaration (2026-12-24 evening, before any F6 output; spent sets = dev evidence).** Plain search's
top 200 holds the right code for 140 of 148 unseen questions vs 133 at 100 (label ranks). F6 = F2 with the pick
scanning the top 200 (`depth=200` legs, `n=200`), same prompt and the same total prompt size (120k characters, so
600 per candidate instead of 1,200), lean CLI context as the product. Chain `chains/r90_f6_chain.sh` (lfreshc,
lheldc). Bar to carry into the product (as K3): success@5 >= 138/148 pooled (F2 134 + 4) and acc@1 >= 112 (F2 113
- 1), judged blind with the pooled procedure. Prediction: success@5 135-139.
**R90c F6 result: bar failed, not adopted.** Judged blind (pooled procedure; lfreshc 8 new top-1s + 9 rank units,
lheldc 1 + 5). success@5: lfreshc 78/86 (F2 77), lheldc 58/62 (F2 57), pooled 136/148 = 91.9% (bar 138). acc@1: 64
and 45, pooled 109 (F2 113; bar 112); paired acc@1 vs F2 +4/−7 (p = 0.55). Gold-only cov@100 of the 200-deep
fused list is unchanged (0.88 / 0.95): the deeper legs reorder little in the top 100. A 200-long list with half-size
excerpts finds the right code on 2 more questions but the finalist then chooses worse. `run.py` now checks a deeper
pick's fingerprint against `max(100, n)` candidates (scoring of n=100 picks unchanged: F2 lfreshc rerun identical).

## 2026-12-24 (night) — Claude — held-out set 4 frozen; R90b confirmation predeclared (before any system runs on it)

**Set 4 built.** Pass q kept 202 threads in 57 repos; pass a (maintainer link checked against the code at the
snapshot, rules of 2026-12-01 unchanged; notes in `2026-12-lookup/held_judging_notes.md`) kept 131 questions from 46
repos (`lset4`, full-question `lset4c`, `.work/bench/lookup_set4*.jsonl`). Drops in pass a: links to `master`
with no commit at the thread date, module-level links, tests, examples, places to change, links that do not answer
the question as asked. No system has run on set 4. At n = 131 a 90% rate has a Wilson 95% interval of ~84–94%.

**What is tested (frozen now).**
- *Product:* `csearch ask "<question>" --repo <snapshot> --json`, one fresh process per question, sequential, index
  built before the timed call (`ask_eval.py run lset4c`, the K1 procedure). Code version: the K2 change if it passes
  its rule above on the spent sets, else K1; the decision and the source hash (`git diff` of `src/` + HEAD) are
  written here before the product run starts. No change to `src/` between that line and the end of the run.
- *References (same questions):* E1 = Claude Code grep agent with Sonnet 5.5, E1h = the same with Haiku 5.5
  (`agent.py`, up to 5 locations), F2 = the research pipeline (granite-small + RRF + path prior -> Haiku pick ->
  Sonnet finalist). They do not depend on the K2 decision and may start first.
- *Judging:* one blind pooled pass after all four have run (`pool.py cards lset4c`, then ranks 2–5 per config),
  2026-12-06 strictness: acceptable = the code a maintainer would link as where the asked behaviour is decided or
  computed; uncertain (a defensible neighbour, the class around the gold, a direct caller/callee, the function the
  asker names) counts as wrong.

**Targets (R90b) and how they are read.**
- Accuracy: product strict success@5 >= 90% (>= 118/131). Exact first answer (strict acc@1), success@3 and
  lenient (uncertain = right) are reported next to it.
- Speed: product median `ask` wall time < 10 s (process start to JSON on stdout, both model calls included;
  indexing reported separately: it runs once per repo state, not per search).
- Cost: product mean Claude cost per question < E1's mean on set 4.
- Reading: >= 118/131 = target met on unseen repos. 112–117 (85.5–89.3%) = not met; the interval still reaches
  90%, reported as "not shown". <= 111 = the product misses the target on unseen repos.
- Prediction: product success@5 112–120; F2 115–122; E1 success@5 110–120, E1 acc@1 95–105.
**Usage-limit incident (2026-12-24, ~18:00–19:00).** The 5-hour plan limit was hit while K2 and E1 (set 4) ran.
E1 caches only successful answers (60/131 done; resumed). K2 recorded 36 rows where `ask` fell back to plain search
because Claude was unavailable (4 lheldc nicegui, 32 lfreshc); those rows are removed (backup `*.k2.jsonl.bak`) and
rerun. `ask_eval.py run` now stops on a fallback instead of recording it, so the set-4 product run cannot silently
include fallbacks.
**E1 on set 4 finished (gold-only, before judging):** acc@1 0.53, acc@5 0.82, median 9 s, mean $0.119/search.
**E1h on set 4 finished (gold-only, before judging):** acc@1 0.45, acc@5 0.72, median 12 s, mean $0.007/search.

**R90c K2 result and set-4 product decision (2026-12-24 21:5x, written before the set-4 product run).** K2 reran
cleanly after the usage-limit fix (148/148 rows, 0 fallbacks; median `ask` wall 7.9 s held, 7.7 s fresh, p90 9.1/8.9 s).
New units judged blind (held: 1 top-1 + 2 ranks, all rejected; fresh: 1 top-1 uncertain, 9 ranks, 5 uncertain, 0 ok).
Strict scores, K1 -> K2 (F2 for reference): held success@1 46 -> 48 (48), success@5 53 -> 58 (57); fresh success@1
61 -> 62 (65), success@5 72 -> 72 (77). Pooled: success@5 125 -> **130** (bar > 125), success@1 107 -> **110** (bar
>= 107). **K2 adopted** under its predeclared rule (spent sets: dev evidence only; the gain is all on the held set).
Product for the set-4 run = K2, code at HEAD 1e3d9bc + working-tree src diff sha256[:16] f7d99e5b96e024cf
(`git diff HEAD -- src | shasum -a 256`); src/csearch/ask.py sha256[:16] 351d23c571be3a6c. No src edits until the run ends.
**Commit and push (2026-12-25, owner's request).** All work committed and the branch pushed to origin
(`explore/accuracy-and-ab`, not merged). Before pushing, the branch's unpushed history was rewritten
(`git filter-branch`) only to replace the cluster account and home path in `remote/*.sbatch` with placeholders;
every tree is otherwise byte-identical (old tip kept locally as `backup/pre-scrub-2026-12-25`). Hashes changed:
old 1e3d9bc = new 73f1bb1. The set-4 product code fingerprinted above is exactly `src/` at **af68f53** (tracked-src
diff 73f1bb1..af68f53 hashes to f7d99e5b96e024cf, ask.py to 351d23c571be3a6c; verified).

**Set-4 extra reporting, fixed before any set-4 judging (2026-12-25 01:10).** Spent-set breakdowns (exploratory,
`bysize.py` scratch; K2/F2 on lheldc+lfreshc, F2 also ldevc) show no subgroup off the overall rate: success@5 by repo
size (<3k / 3-10k / >10k units), gold language (py / other) and title type (why / how / is-does-can / other) all sit
at 83-95% with n 17-110 each. On set 4 these are reported as descriptive only (no subgroup claim without a new set).
Also reported on set 4, secondary: file@5 (any of the five in a gold file) and lenient success@5 (uncertain counts).
**Ceiling audit (set 4, after scoring):** for every question no system answers within five (union of K2, F2, E1, E1h,
strict), read the thread once more and sort it: (a) label problem (gold not the answer a careful reader would give,
or two equally valid places), (b) search miss (gold not in any system's top 100 / not cited), (c) choice miss. Share
(a) bounds the strict score any system can be expected to reach on this set.
Pool misses on the spent sets (K2: 12/148 with no gold/ok unit in the 100 candidates): 8 of 12 have another unit
from a gold file in the pool; most are behaviour questions whose answer is a mechanism named nowhere in the question
("Why does training pause after each epoch?" -> InfiniteDataLoader; "Is document search case sensitive?" ->
TitleContentFilter.filter).

## 2026-12-25 — Claude — R90b set-4 result (held-out confirmation; scored once, set 4 is spent from here)

Blind pooled judging done for all four systems (top-1 cards 245 units/115 questions, then ranks 2-5 per config:
K2 74, F2 39, E1 37, E1h 35 units; 2026-12-06 strictness, uncertain = wrong). `pool.py topk lset4c`, n = 131:

| system | success@1 | success@3 | success@5 (95%) | lenient@5 | file@5 | median time | cost/search |
|---|---|---|---|---|---|---|---|
| K2 = `csearch ask` (product) | 83 (63.4%) | 106 | **110 (84.0%, 77-89%)** | 126 (96.2%) | 119 | 7.84 s (p90 9.31) | ~$0.026 |
| F2 research pipeline | 86 (65.6%) | 105 | 109 (83.2%) | 121 | 117 | - | $0.026 |
| E1 Sonnet grep agent | 88 (67.2%) | 104 | 111 (84.7%) | 126 | 123 | 9 s | $0.119 |
| E1h Haiku grep agent | 72 (55.0%) | 100 | 104 (79.4%) | 120 | 111 | 12 s | $0.007 |

Product cost = mean of F2's cached Haiku-pick ($0.0054) + Sonnet-finalist ($0.0208) calls on the same 131 questions
(same models, effort and prompt budget as `ask`; `ask` does not log cost). Pool coverage: the product's 100
candidates hold the right code on 123/131 (93.9%).
**Reading (predeclared):** success@5 110 <= 111 -> **the product misses the 90% target on unseen repos.** Speed met
(median 7.84 s < 10). Cost met ($0.026 vs E1 $0.119, 4.6x cheaper). Predictions: product 112-120 (miss, below),
F2 115-122 (miss, below), E1 success@5 110-120 (hit), E1 acc@1 95-105 (miss, 88).
**Extra reporting (predeclared, descriptive).** Subgroups success@5, K2: repo <3k units 82% (67), 3-10k 88% (40),
>10k 83% (24); gold py 86% (66), other 82% (65); title where/what 96% (45), how 83% (36), is/does/can 83% (18),
why 69% (32). E1 on "why": 84%.
**Ceiling audit (predeclared).** Union of the four systems' top five: 125/131 (95.4%); 6 questions no system answers:
- (a) label problem, 4: X-AnyLabeling i362 (asks how the mask is controlled and exported; maintainer links one column
  in `mouseMoveEvent`, export answered by docs), open_clip d337 (L214-236 = `CustomResidualAttentionBlock`; the RN50
  text tower uses `ResidualAttentionBlock`, equally valid), MQTT.js i1774 (answer is "WeChat mini program uses
  wx.ts"; WeChat is only in the screenshot, not the text), pwndbg i4118 (asks whether the project uses LLDB
  expression evaluation; gold is one call site in CLI arg parsing, the LLDB `evaluate_expression` wrappers that all
  four cite are equally valid).
- (b) search miss, 0.
- (c) choice miss, 2: frigate i6593 (gold in the product pool at 33 and 85; all four cite `events.py:should_insert_db`,
  judged uncertain), quarto d12037 (gold `runPandoc` is the product pool's rank 1; the pick dropped it).
Label share 4/131 = 3.1%: labels cap any system near 97% strict on this set, so **90% is not shown impossible**.
The gap is in choosing: the product's pool holds the right code on 123 questions, its five on 110 (13 lost in the
Haiku pick, which alone decides success@5 since the Sonnet step only reorders), and some system gets 125.
**P10 predeclaration (2026-12-25, after set-4 scoring, before any P10 output; all sets spent = dev evidence).** The
Haiku pick alone decides success@5, and it drops right code it sees (set 4: pool 123, five 110; F5: ~8 of 148).
P10 = F2 with the pick returning its best 10 (`pick.py k=10`, same prompt otherwise, n=100 lines=10 think focus,
Haiku low) and the Sonnet finalist (low, lean, no reasoning, lines=150) choosing and ordering 5 of those 10
(`finalists.py k=10`). Sets: lfreshc + lheldc + lset4c (279 questions, each unseen when first scored; ldevc left out:
tuned on). F2 there: success@5 77 + 57 + 109 = 243 (87.1%), success@1 65 + 48 + 86 = 199. Judged blind, pooled
procedure. **Bar** to carry into the product: success@5 >= 250 and success@1 >= 197. Prediction: success@5 246-252,
success@1 196-202; finalist cost about 2x F2's ($0.04), finalist time +0.5-1.5 s. A pass is still dev evidence:
the product change would need a new unseen set (set 5) to confirm.
**Held-out set 5 mining rule (2026-12-25, fixed before mining; for confirming whatever passes a dev bar after set 4).**
Repos: `2026-12-lookup/set5_repos.txt`, a seeded random sample (seed 20261225) of 500 from the same GitHub search
results and filters as set 4 (python/typescript/javascript, > 2500 stars, pushed after 2025-10-01, not archived,
issues on, < 400 MB, same list/tutorial name filter), minus every repo mined or cloned before and all 420 set-4 repos
(full and short name; 1,438 eligible). Mining, pass q and pass a as for set 4 (`mine.py --set=set5`, both date
windows, then `fresh_review.py`), cap 15 questions per repo. No system runs on set 5 until a frozen system and its
reading are written here.
**P10 procedure note (2026-12-25, before any P10 scoring).** The lset4c finalist stopped on one question
(flash-attention i903: Sonnet returned 3 ids twice). Rule added for finalists choosing 5 of more than 5 (P10 only;
a product would need the same): a reply with 1-4 valid distinct ids is topped up to 5 in the pick's order and marked
`filled` in the cache. The lfreshc/lheldc finalists had already completed with exactly 5 ids, so the rule cannot
have changed them.
  Also (same day, before scoring): repeated ids are dropped before topping up (quarto d12162 returned [0, 1, 4, 2, 2]).
**P10 result: fails its bar, worse than F2.** Judged blind (pooled; lfreshc 0 new top-1 + 9 ranks, lheldc 1 + 3,
lset4c 1 + 23; 0 unjudged misses). success@5 74 + 57 + 108 = **239/279** (F2 243; bar 250), success@1 61 + 47 + 83 =
191 (F2 199). Finalist $0.036 vs $0.022, 2.7 s; 2 replies topped up. Free diagnostic (judged units only, so lower
bounds): asked for 10, Haiku's first five hold the right code on 235 (asked for 5: 243), its ten on 250; Sonnet
choosing 5 of the 10 keeps 239. F2 position check (279): pool misses 20; the pick keeps right code at first-stage
ranks 1-5 / 6-20 / 21-50 / 51-100 on 150/152, 59/65, 17/20, 17/22 and drops 16 (median rank 19). A perfect pick
would give 259 (92.8%).
**Vote observation (offline, no model calls, post hoc on the same 279; lower bounds).** Merging two systems' final
fives by votes (units in more lists first, then best position; top 5): F2+P10 243 (same pool and order: no gain),
K2+P10 248, **K2+F2 250 (89.6%)**, K2+E1 257. K2 and F2 rank different candidate lists; two runs over the same
ordered list agree too much to help.
**V2 predeclaration (2026-12-25, before any V2 output; spent sets = dev evidence).** Can the product get that
diversity alone? F2s = F2 with the pick shown the same 100 candidates in a seeded shuffled order (`pick.py
order=shuffle`, seed = question id), same finalist. V2 = vote-merge(F2 five, F2s five) with the rule above, fixed now.
Sets lfreshc + lheldc + lset4c. Judged blind, pooled procedure. **Bar** (to carry into the product as two parallel
pick+order runs): V2 success@5 >= 250 and success@1 >= 197. Prediction: success@5 245-251. Product cost would be ~2x
($0.05, still < E1's $0.119), latency about unchanged (the two runs in parallel). A pass still needs set 5.
**V2 result: fails its bar.** Judged blind (pooled; new units: fresh 1 top-1, held 2 ranks, set-4 10 ranks; 0
unjudged misses for V2). V2 success@5 76 + 57 + 109 = **242/279** (F2 243; bar 250), success@1 65 + 48 + 84 = 197.
F2s alone: success@1 61 + 47 + 78 = 186. A shuffled second look at the same 100 candidates does not supply the
diversity K2+F2 showed; that gain (post hoc, best of 8 combinations) needs two different candidate lists (product vs
research index), which the product does not have. Choice-step variants tried on the same pool now number 13 (G1, G2,
H1, F3, P1, G3, O1, F4, F5, F6, P10, F2s, V2); none beats F2 beyond noise.
**Where 90% appears on set 4 (offline, post hoc, lower bounds; set 4 is the set most like future unseen repos).**
success@5 of 131: K2 110, F2 109, E1 111, vote K2+F2 113, escalate-to-E1-when-the-finalist-moves-top-1 113
(cost ~$0.068), vote K2+E1+E1h 117, **vote K2+E1 118 (90.1%), vote F2+E1 119** — both always run the Sonnet grep
agent, so they cost ~$0.145 > E1's $0.119. Across the 279: escalation rules 250-253 at 23-48% escalated; always
vote F2+E1 259. Seeding the agent with the pipeline's five did not lower its cost in November (A3: $0.143 either way).
E1's cost on set 4 is mostly fixed context: per question 25.7k cache-write + 77k cache-read input tokens, 833
output, 5 turns. The CLI's lean flags (short system prompt, no user settings/plugins/MCP/skills) cut the fixed
context of tool-free calls from ~21k to ~1k tokens; the agent has never been run lean.
**E1L predeclaration (2026-12-25, before any E1L output; set 4 is spent = dev evidence).** E1L = E1 (Sonnet 5.5,
default effort, Read/Grep/Glob, same prompt, `agent.py ... workers=3`) with lean flags and a two-sentence agent
system prompt (`agent.py lean=1`). Then T = vote(E1L five, K2 five) (E1L first, rule as V2), the agent and `ask`
run in parallel. Judged blind, pooled. Bars: (1) E1L mean cost <= $0.060 (half of E1) with success@5 >= 108 (E1 111
- 3); (2) T success@5 >= 118/131 with K2 + E1L mean cost < $0.119 and median max(K2 wall, E1L wall) < 10 s.
Prediction: E1L $0.035-0.060, success@5 105-112, median 7-10 s; T 115-120. If both pass: build it into `ask`
(opt-in or default to be decided by the numbers) and confirm on set 5.
**E1L result (set 4, judged blind, pooled; 0 unjudged misses).** E1L success@1 83, success@3 106, **success@5
110/131** (E1 111), mean **$0.025/search** (E1 $0.119, 4.8x less), median 7.3 s (p90 11.9), 4 turns. Bar 1 PASSES
(>= 108 and <= $0.060). The fixed CLI context was most of the Sonnet grep agent's cost; accuracy did not move.
**T result: bar 2 FAILS by 2.** T = vote(E1L, K2): success@5 **116/131 = 88.5%** (bar 118), success@1 82; cost K2
$0.026 + E1L $0.025 = ~$0.051 (< $0.119); median max(K2, E1L) wall 8.66 s (p90 11.9; agent run 3 at a time).
Best within-budget result on set 4 so far (K2 110, E1 111, vote K2+E1 118 at $0.145).
**T279 predeclaration (2026-12-25, before any E1L output on lfreshc/lheldc; dev evidence).** Set 4 alone is 131
questions; T is checked on all three unseen-origin spent sets. Run E1L on lfreshc and lheldc (`agent.py
model=claude-sonnet-5-5 per_set=<n> split=<s> workers=3 lean=1`), build T = vote(E1L, K2) per split, judge blind,
pooled. Bar to build T into `ask` and confirm on set 5: T success@5 >= 251/279 (90.0%) pooled, cost < E1 on each
set, median wall < 10 s. Prediction: K2 240 -> T 249-255.
**T279 result (2026-12-25; blind pooled judging, 0 unjudged misses; spent sets, dev evidence): PASSES.** E1L on
lfreshc 77/86, lheldc 52/62 (set 4 110/131). T = vote(E1L, K2), agent first: lfreshc **80/86**, lheldc **58/62**,
lset4c **116/131** -> **254/279 = 91.0%** (bar 251; K2 alone 72+58+110 = 240 = 86.0%). Cost per search (product =
F2's cached Haiku pick + Sonnet finalist, as before; E1L measured): lfreshc $0.047 vs E1 $0.053, lheldc $0.049 vs
E1 $0.061, lset4c $0.051 vs E1 $0.119 -> below E1 on every set (margin 14% on lfreshc). Median max(K2 wall, E1L
wall): 8.9 / 8.7 / 8.7 s (p90 11.4-11.9). E1 (Sonnet grep) success@5 on the same sets: 79 (4 unjudged), 55 (3
unjudged), 111. Caveats: the 279 are spent (E1L's prompt/settings were not tuned on them, but T's design came from
set-4 combos); the cost margin vs E1 depends on E1's fixed context, which was smaller on fresh/held runs.
Next (as predeclared): build T into `csearch ask` (lean agent in parallel with search + pick + order, then vote;
core untouched) and confirm on held-out set 5 with a reading written before any set-5 output.
**Set-5 predeclaration (2026-12-25, written before any system output on set 5; pass a not yet done).** Product K3 =
`csearch ask` with the lean agent merged by vote (commits 21d0525, 3117af6). Split `lset5c` (asker's whole message,
as lset4c). Systems: **K3** (`RUN=k3 ask_eval.py run lset5c`: one cold `csearch ask` process per question, sequential,
index time excluded; the tree is the whole snapshot, not only indexable files, because the agent reads docs/configs
as in a user's repo and as E1L did in its exports) and **E1** (Sonnet grep, Claude Code with user settings, as on
sets 1-4). One blind pooled judging pass (top-1 cards, then ranks per config), same conventions.
Reading: (1) accuracy met iff K3 strict success@5 >= 90.0% on lset5c; (2) speed met iff median K3 wall < 10 s;
(3) cost met iff mean K3 cost (logged Haiku pick + Sonnet order + agent) < mean E1 cost on lset5c. All three ->
the owner's targets are met on a fresh unseen set by the shipped product. Also reported: K3 vs E1 paired success@5,
success@1, lenient@5, Wilson CI (n ~60 -> about +-8 points: one set cannot pin 90% tightly), the ceiling audit of
K3's misses (label problem / search miss / choice miss), agent timeouts and fallbacks. A K3 row whose agent failed
for a usage limit is not a measurement (rerun); an agent timeout (> 30 s) is product behaviour and counts.
Predictions: K3 success@5 86-93%, median 8.5-9.5 s, cost $0.045-0.055; E1 $0.06-0.12.

**Set 5 built (2026-12-25, before any system output).** Pass a (gold review, rules of 2026-12-01 as on set 4; notes in
`held_judging_notes.md`): 103 kept questions -> 73 with verified gold in 36 repos (`lset5`/`lset5c`). Dropped: links
with no commit/file at the thread date, module-only links, examples, tests, configs/locale tables, workarounds and
links that do not answer the question as asked. Product code for the K3 run: `src/csearch` tree 59985e2bcea2720a638c47f3c6b44aa5020a2562 (commit
3117af6; unchanged since). Wilson half-width at n=73, p=0.9: about +-7 points.

**Set-5 result (2026-12-25; held-out, read by the predeclared rule).** 73 questions, 36 repos, one blind pooled
judging pass over K3 and E1 (top-1 cards 48 units; K3 ranks 58; E1 ranks 22; notes in `held_judging_notes.md`
conventions; uncertain counts as wrong).

| | success@1 | success@3 | success@5 (95% CI) | median wall | mean cost |
|---|---|---|---|---|---|
| K3 (`csearch ask`, product path, cold process) | 45 (61.6%) | 58 | **63/73 = 86.3%** (77-92%) | **8.98 s** (p90 12.1) | **$0.048** |
| E1 (Claude Code grep, Sonnet) | 41 (56.2%) | 56 | 61/73 = 83.6% (73-90%) | 8 s | $0.109 |

Reading: (1) accuracy NOT met (86.3% < 90.0%; would need 66/73); (2) speed met; (3) cost met (2.3x cheaper than
E1). K3 beats E1 at every k (paired success@5: both 59, K3 only 4, E1 only 2, neither 8; not significant).
Agent timeouts 0, fallbacks 0. Prediction (86-93%) held at its low end. Lenient@5 (uncertain counted ok) is 73/73
for both systems: every miss returned a defensible neighbour.
Search pool coverage (gold among `ask`'s 100 search candidates, agent excluded): 60/73 (82%), lower than sets 1-4.
Ceiling audit of K3's 10 misses: doubtful label 5 (fail2ban `load_python_module` is the maintainer's guess; Fooocus
cfg=1 speed-up is per-step in `patched_sampling_function`, which K3 returned, not the one-off CLIP skip in `worker`;
glances `_get_process_curses_vms/rss` apply `auto_unit` to memory_info[1]/[0]; ms-swift `rescale_image` by
max_pixels; livekit gold is a workaround, not the event); granularity 3 (returned the class/container or direct
caller of the gold: coc.nvim `createProvider`, mamba `Mamba`, yt-dlp `YoutubeIE`; gold ranked 0 and 5 in the search
pool for mamba and coc and was dropped by pick/vote); real miss 2 (ms-swift forward entry `compute_loss` not found;
streamlink `FFMPEGMuxer` at pool rank 16 not picked, E1 found it). With granularity misses counted, 66/73 = 90.4%.
Set 5 is now spent (dev data).
