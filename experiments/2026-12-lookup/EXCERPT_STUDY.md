# Lookup evidence study — 2026-12-05

The corrected local reranker still loses to L3 at top 1. Before trying another model, separate whether the answer
was retrieved, whether it was shown, and whether the model selected it. These diagnostics use development data
only and the existing strict labels; acceptable alternatives can change their interpretation.

## Candidate reachability

Generated from saved L3 per-query ranks (88 questions):

| Candidate depth | Questions with strict gold | Strict fraction | With known acceptable alternative |
|---|---:|---:|---:|
| 1 | 23/88 | 26.1% | 41/88 (46.6%) |
| 5 | 42/88 | 47.7% | 56/88 (63.6%) |
| 10 | 54/88 | 61.4% | 63/88 (71.6%) |
| 20 | 62/88 | 70.5% | 73/88 (83.0%) |
| 50 | 67/88 | 76.1% | 74/88 (84.1%) |
| 100 | 72/88 | 81.8% | 76/88 (86.4%) |

At depth 50, even perfect selection is limited to 67/88 under these frozen strict labels. Doubling candidate
reading to 100 adds only five reachable answers. This is a bound for this candidate pool and metric, not a bound
on code search or acceptable-answer accuracy. A reranker alone cannot reach 90% strict accuracy here.

The last column adds the original pooled judgments, unchanged. At depth 50, known alternatives raise coverage
to 74/88. That is not a universal ceiling either: unjudged candidates may be acceptable, and some existing labels
are disputed. The original claim that roughly 85–90% is the achievable ceiling is stronger than the evidence.
Neither aggregate failure nor an oracle over tried methods proves that a question cannot be answered.

## Evidence shown to O1

Recomputed L3 top 50 with the same specification. For each strict-gold candidate, compare its complete indexed
text with O1's `first 60 lines, then first 3,000 characters`. Count a question as having complete gold evidence if
at least one of its retrieved gold candidates survives unchanged. This measures text clipping, not whether a
particular omitted line is necessary to answer the query.

| Group | Questions | O1 top-1 successes | O1 top-5 successes |
|---|---:|---:|---:|
| No strict gold in top 50 | 21 | 0 | 0 |
| All retrieved gold candidates clipped | 31 | 6 | 17 |
| At least one complete gold candidate | 36 | 15 | 28 |

34/74 reachable gold candidates are clipped; 32 exceed the 60-line limit, two are affected only
by the character cap. Smaller, easier functions can be overrepresented in the complete group, so its better
accuracy does not establish that clipping causes errors. Gold-symbol scoring can also accept a class fragment
without the specific behavior; this is another reason to distinguish an answer unit from sufficient evidence.

## O2: one predeclared rendering test

Reuse `pick.excerpt` to preserve the signature and select query-matching lines with neighbors in source order.
IDF comes only from the queried snapshot. Same 60 selected-line / 3,000-character budget, model, prompt, top 50,
fp16 batch size, and tokenizer cap. No gold labels influence the rendering. Prediction recorded before inference:
at least three additional top-1 successes, with median rerank latency no more than 20% higher than O1's 9.5 s.
This tests one evidence representation; it does not solve missing candidates or establish statistical generalization.

## O2 result: prediction met on development data, modest practical gain

| Rendering | Strict top 1 | Strict top 5 | Rerank median / p90 |
|---|---:|---:|---:|
| Head (O1) | 21/88 (23.9%) | 45/88 (51.1%) | 9.5s / 12.0s |
| Focused (O2) | 25/88 (28.4%) | 48/88 (54.5%) | 9.6s / 12.2s |

Paired top-1 changes: **4 wins, 0 losses**. The predeclared target (at least three additional
hits; median latency within 20%) is met. L3 without reranking scores 23/88, so O2's net advantage over that faster
baseline is only two questions. This run is not a confirmation on unseen repositories. Three wins are in TRL,
one in Zustand: only two repositories contribute the gains.

| Pre-existing group | Questions | O1 top 1 | O2 top 1 | Wins / losses |
|---|---:|---:|---:|---:|
| All gold candidates clipped | 31 | 6 | 9 | 3 / 0 |
| At least one complete gold candidate | 36 | 15 | 16 | 1 / 0 |
| No strict gold in top 50 | 21 | 0 | 0 | 0 / 0 |

The model revision, queries, base spec and candidate fingerprints match for all 88 questions. Only rendering
changes. The corrected O1 and O2 timings come from separate runs on this machine, include rendering and scoring,
and exclude model loading/retrieval/indexing; they are not an end-to-end CLI latency claim.

### What the four wins mean

- `huggingface__trl-i2472`: RLOO class -> initializer; the focused text reveals `self.model = policy`.
  The former class answer is unjudged in the frozen pool and may qualify under its broad class/method rule.
- `huggingface__trl-i3294`: GRPO class -> `_compute_loss`. The correct method's text did not change; competing
  candidate scores changed. The old class answer was already accepted in the frozen pool.
- `huggingface__trl-i3556`: PPO initializer -> `train`; the focused text reveals the actual k1/k3 KL formula.
  This is direct evidence for the intended rendering mechanism. The former initializer is unjudged in the pool.
- `pmndrs__zustand-d1961`: `newImpl` -> `oldImpl`; both implement the warning. The old top answer was already
  accepted, including in the independent audit. This strict win is improved agreement with the maintainer link,
  not a newly answered user question.

Thus four extra exact-function hits do **not** establish four extra acceptable answers. No new pooled judgments
were added. We should not declare an overall usefulness gain, generalization, or a model-capacity ceiling from
this small development comparison. Keep `render=focus` as a reproducible research option; no product promotion.
Reranking still costs about ten seconds, far above the fast-search target.

Next bounded step: inspect the 14 dev questions without a *known* acceptable answer in L3 top 50 (not proven
unanswerable). Separate ambiguous queries, missing evidence, wrong-component retrieval and unjudged valid
alternatives before selecting another mechanism. Resolve label-policy disagreements before making a final
held-out accuracy claim; reserve ltest. Do not tune focused line/character caps on these four wins.

Reproduce the comparison with
`python3 experiments/2026-11-research/.work/audit-2026-12-05/compare_excerpts.py`.
Paired IDs, groups, model/candidate consistency checks and hashes are in `comparison.json`; head/focused text
for each win is in `wins_evidence.json`. Neither comparison script makes model calls.


Raw diagnostic: `../2026-11-research/.work/audit-2026-12-05/evidence_coverage.json`. Study protocol and updates:
`../2026-11-research/LOG.md` entries dated 2026-12-05.
