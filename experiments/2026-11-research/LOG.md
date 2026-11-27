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
