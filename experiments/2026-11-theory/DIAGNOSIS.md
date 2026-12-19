# Which evidence do the misses need? Diagnostic pass, and one predicted fix

Claude Code, 2026-11-29 overnight. This follows `PEER_REVIEW.md`:
- Step 2: diagnose which evidence each miss needs, with no model calls.
- Step 3: test one mechanism, prediction first.

Reproduce:
- `uv run python experiments/2026-11-theory/diagnose.py` (outcomes, hidden evidence, nearby, history, fusion).
- `dose.py <split> <pick> <n> <lines>` (dose-response per pick run).
- `sample_misses.py` (views for `LABELS.md`).
- The full notebook is `../2026-11-research/LOG.md` (2026-11-29).

## Summary

1. **The quick pick drops answers whose relevant code is below the excerpt it was shown.**
   - On new repos, the share of the request's matching words hidden below line 10 predicts the drop: kept 94% when
     nothing is hidden, 37% when nearly everything is.
   - The finalist, reading the full function, shows no such slope on the same questions.
   - The pattern replicates on commit-message requests in the dev and v1 test splits.
   - SWE-bench issues show no slope.
2. **A fix chosen on that basis worked as predicted.**
   - Change: show the pick the lines that match the request ("focused excerpts"), within the same 10-line budget.
   - Top-5 coverage rose from 71.6% to 76.9%, against a prediction of about 78%.
   - Among the hidden-evidence questions, kept answers went from 34 to 52; the prediction was 52.
   - End to end with the Sonnet finalist, right-first rose from 65.7% to 69.3%, against a prediction of 70–72%.
     That is not significant on its own (p = 0.13).
   - That test ran on the spent holdout, which also generated the hypothesis.
   - **Confirmed on 8 unseen repos (hold2, predeclared):**
     - Pick top 5: 76.0% → 82.3% (p < 0.001).
     - Pick right-first: 51% → 64%.
     - End to end with Sonnet: 70.7% → 74.0% (p = 0.10, inside the predicted range).
3. **The repo's change history carries signal, but adds nothing here.** File-level history separates the right
   file from its rivals (AUC 0.69–0.77), but adding it to local ranking lowered accuracy on dev at every weight
   tried. Dropped, per the stop rule.
4. **Pool misses are mostly unanswerable.** Answers missing from the 100-candidate pool are rarely near the
   finalists (8–21%). In the hand-labelled sample, 4 of 6 were vague requests or incidental edits, for example
   "AI-assisted flaky E2E test fixes".
5. **A strict ceiling near 85%.** About 15% of holdout questions look unanswerable from the request alone (hand
   labels, wide uncertainty). The agent's 78% and our new 69% sit below it.
6. **Why the earlier dev test of focused excerpts saw nothing:**
   - Dev is one-third SWE-bench, which has no slope.
   - Dev's pick already kept 84% of the high-hidden answers.
   - The same prediction method, applied to dev, predicted the small gain the old run showed: +3 kept among high
     share, observed +3.
   - The dev split was blind to this mechanism by construction.

## 1. Hidden evidence: a dose-response, and a within-pipeline control

**Hidden share.** For each question whose answer the pick was shown, take the idf-weighted request words that
appear in the answer's full function (up to 150 lines, as the finalist sees it). The hidden share is the fraction
of that weight that is *not* in the pick's 10-line excerpt.

| Hidden share | Kept by the pick (holdout) | Finalist right, when shown the answer |
|---|---|---|
| 0 (n=108) | 94% | 92% |
| 0–0.3 (38) | 82% | 90% |
| 0.3–0.6 (58) | 79% | 91% |
| 0.6–0.9 (39) | 62% | 96% |
| 0.9–1 (27) | 37% | 90% |

- **Within one stage.** The slope is inside a single stage and a single prompt; the full-code stage on the same
  questions has none. Codex objected that the pick-vs-finalist comparison changes list length, reasoning and
  prompt. This contrast avoids that confound.
- **Edit position.** In 88% of dropped answers the first real edit is beyond line 10, against 51% for kept
  answers.
- **Replication (recent-commit questions):**
  - dev, pick of 100 × 10: 91% → 73%;
  - v1 test, pick of 50 × 20: 92% → 75%;
  - holdout, 50 × 20: 91% → 50%.
- **SWE-bench:** kept 90–100% at any share. Long issues on partly memorized repos give the pick other cues.
- **Caveat.** This is observational, and word overlap is only a proxy for evidence. Section 2 is the
  interventional test.

## 2. The predicted fix

**The fix.** The pick already had a focused-excerpt mode (`pick.py focus=1`). It shows the first line, the
signature, and the lines that best match the request and its expansion, within the same 10-line budget.
- Codex's correction is applied: word weights now come from the queried snapshot only.
- Everything else is held fixed: model, prompt, 100 candidates, visible reasoning.

**Why the fix should work, checked with no model calls.** On the holdout's high-hidden questions, the excerpt
changes how relevant each candidate looks:

| Matched-word weight in the excerpt | Plain excerpt | Focused excerpt |
|---|---|---|
| The right function | 2.0 | 7.1 |
| Median rival in the top 20 | 3.3 | 4.7 |

**The prediction**, written in LOG.md before any call, comes from the holdout curve applied to each answer's
hidden share under the focused excerpt.

| | Before | Predicted | Observed |
|---|---|---|---|
| Pick top 5 (303) | 71.6% | ~78% (76–80%) | **76.9%** (+27/−11, p = 0.014) |
| Kept, hidden share ≥ 0.6 (66) | 34 | ~52 (fail if < 45) | **52** |
| Kept, hidden share < 0.3 (146) | 132 | 127–134 | 128 |
| Pick alone, right first | 51.2% | — | 60.1% (+47/−20, p = 0.001) |
| + Sonnet finalist, right first | 65.7% | 70–72% | 69.3% (+27/−16, p = 0.13) |
| Agent's 60 questions | 37 | — | 42 (agent 47) |

**What changes for the pipelines:**
- **Two calls** (expansion + focused pick, about $0.009 and 11 s) now match the old three-call Haiku pipeline
  (58.7%).
- **The best pipeline** narrows the gap to the agent on its 60 questions from 10 to 5. It costs about the same as
  before: roughly $0.03 per search, 1/5 of the agent.

## 3. Nearby answers and history

**Nearby: in the same file as a finalist, or one call away.**
- **Pick-dropped answers:** 62–64% are nearby, mostly in the same file; half are among the 10 best-scored such
  neighbours.
- **Pool misses:** 8–21%, and none among the best 10.
- **Conclusion:** a "read the finalists' neighbours" round would help selection, which focused excerpts now partly
  fix, and not recall.

**History**, using only commits before the snapshot:

| Signal | What it measures | AUC, right file vs pool rivals |
|---|---|---|
| Similar past commits | BugLocator-style: past commits whose subjects resemble the request, credited to the files they touched | 0.69 dev, 0.77 holdout |
| Recency | How recently the file changed | 0.59 dev, 0.64 holdout |
| Frequency | How often the file changed in the last year | 0.57 dev, 0.61 holdout |

- **As a local ranking prior:** it lowered dev top-1 and top-5 at every weight tried (27.6% / 51.6% → 21.3% /
  46.6% at the smallest), and was neutral on the holdout.
- **Why:** the signal is file-level and mostly duplicates what the text already says.
- **Caveat:** function-level history was not tried.

## 4. What the misses need (hand labels, `LABELS.md`)

These are 21 sampled holdout misses with one labeller, so treat the shares as rough.

| Category | Count | Share |
|---|---|---|
| A: more of the same function (relevant code below the excerpt) | 7 | 33% |
| B: another search needed | 2 | 10% |
| C: judgement with the evidence visible | 3 | 14% |
| D: not in the request (vague, incidental edit, several defensible places) | 9 | 43% |

- **Selection misses** are mostly A, which is what the fix targeted.
- **Pool misses** are mostly D.
- **Benchmark note:** the mining rules strip commit scopes such as "fix(mcp):". In 93 of 303 holdout requests, the
  stripped scope named part of the answer's path or name, so the benchmark is harder than a user who names the
  component.

## 5. What this means for the theory

- **Where the losses are.** Codex was right that the pick-vs-finalist comparison did not prove an evidence
  bottleneck. The dose-response and the predicted intervention now do: the pick's losses on new repos are largely
  missing evidence, and showing the right lines recovers them.
- **The ceiling.** The remaining gap to the agent splits roughly into:
  - unanswerable requests, which no system fixes (the agent loses some too);
  - pool misses that need a second search;
  - judgement.
  The ceiling near 85% leaves about 15 points above the new 69%.
- **Method.** The dev split could not see this mechanism. Future tuning should use data that resembles the target:
  recent-commit requests on new repos. The spent holdout now serves as that development set; hold2 confirms.

## 6. Confirmation on 8 unseen repos (hold2)

Predeclared in LOG.md (2026-11-29) before the questions were built.
- **Set:** 300 recent-commit requests from airflow, zulip, saleor, mitmproxy, tldraw, babel, outline and directus.
  Same mining rules as the first holdout.
- **Scoring:** each configuration was scored once.

| Method (hold2, 300) | Right first | Top 5 | Est. model cost / search |
|---|---|---|---|
| Keywords only | 20.0% | 42.0% | $0 |
| Local hybrid | 25.0% | 49.0% | $0 |
| Expansion + pick (plain) | 51.0% | 76.0% | $0.008 |
| **Expansion + focused pick** | **64.0%** | **82.3%** | **$0.009** |
| Expansion + pick + Sonnet finalist (previous best) | 70.7% | 76.0% | $0.028 |
| **Expansion + focused pick + Sonnet finalist** | **74.0%** | **82.3%** | **$0.032** |

- **Primary (pick top 5): confirmed.**
  - +6.3 points: 22 gained, 3 lost, p < 0.001.
  - Predicted +3 to +8.
- **Pick right-first:** +13.0 points (+53/−14, p < 0.001), above the predicted +4 to +10.
- **End to end:** +3.3 points (+20/−10, p = 0.10), inside the predicted +2 to +6. As predicted, 300 questions are
  too few to show a gain that size clearly.
- **Signature.** Kept in the top 5, by hidden share, plain → focused:
  - 0: 88% → 90%;
  - 0–0.3: 94% → 100%;
  - 0.3–0.6: 87% → 93%;
  - 0.6–0.9: 83% → 96%;
  - 0.9–1: 60% → 90%.
  The gain is where the evidence was hidden, as on the first holdout.
- **Limits:**
  - No agent run on hold2, so the agent gap is measured only on the first holdout's 60 questions (42 vs 47).
  - Costs and times were recorded with 6–12 calls running at once.
