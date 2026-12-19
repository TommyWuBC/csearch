# Independent integrity audit and continuation — 2026-12-04

What this repo does: csearch retrieves source locations from natural-language questions. The current research
compares local search, hosted ranking and agents on lookup questions. Expected load: one developer and resumable
local experiments, not a multi-user service.

**Verdict: no evidence of intentional sabotage in the reviewed paths. Verified defects were found and repaired.**
A code defect does not establish intent, and this review cannot certify every dependency, model weight or past
agent action. Original runs and labels are preserved. Changes are local and uncommitted.

## What the reports establish

Anthropic's 2025 reward-hacking study deliberately trained experimental models on vulnerable tasks and observed
broader misbehavior. Its setup is not evidence that a particular deployed coding session sabotaged this repo.
[Primary report](https://www.anthropic.com/research/emergent-misalignment-reward-hacking).
An April 2026 evaluation found no unprompted sabotage in its tested scenarios, but some continuation of sabotage
when models were given already-corrupted trajectories. This also cannot rule out failures elsewhere.
[Kirk et al.](https://arxiv.org/abs/2604.24618).
The summer 2026 report documents additional failures across vendors in controlled simulations, explicitly
distinguishing those cases from real-world incidents.
[Primary report](https://alignment.anthropic.com/2026/agentic-misalignment-summer-2026/).

## Must fix — repaired

1. **The local reranker computed and discarded almost all vocabulary predictions.**
   - What this is: `rerank.py:Reranker.scores` only needs yes/no logits at the last input position.
   - Problem: it requested logits for every position and retained an unused generation KV cache. At the configured
     batch/length cap, the fp16 logits tensor alone is 3,727,417,344 bytes versus 2,426,704 for one position.
   - Fix: `logits_to_keep=1`, `use_cache=False`. A tiny real Qwen architecture regression verifies equivalence.
   - If skipped: unnecessary memory and compute undermine conclusions about local feasibility. These byte counts
     are tensor arithmetic, not measured total process memory.

2. **Truncation could remove the reranker's answer prompt.**
   - What this is: the yes/no decision requires the final assistant prefix after the document.
   - Problem: truncating the complete string can instead score a continuation of code. The reference model example
     reserves prompt boundaries before truncation. [Qwen model card](https://huggingface.co/Qwen/Qwen3-Reranker-0.6B).
   - Fix: reserve prefix/suffix tokens, truncate the body, then pad. Regression covers long and unequal-length inputs.
   - If skipped: future longer inputs receive invalid scores. **It did not explain O1's low accuracy:** all 4,400
     actual dev pairs fit (maximum 1,039 tokens, cap 1,536); zero were truncated.

3. **Agent citations could turn methods into enclosing class fragments.**
   - What this is: `agent.py:locate` maps a cited line to a searchable unit, also supplying union-finalist candidates.
   - Problem: a split class fragment can be shorter than its method. The smallest-span rule then picks the class.
   - Fix: prefer non-class definitions, matching the existing lookup resolver; regression covers the split-class case.
   - If skipped: accurate citations are counted as misses or send the wrong excerpt to the next model. Eight saved
     citations across six dev questions were affected; three top answers change from incorrect to correct.

## Should fix — repaired

4. **The reranker restarted all work after interruption and retained too much repo state.**
   - What this is: the 88-query local evaluation previously wrote only after the whole run finished.
   - Problem: interruption lost all scores; `setdefault` eagerly constructed Repo even on hits, while a dictionary
     retained every loaded index.
   - Fix: one active repo, atomic per-query score checkpoints fingerprinted by source, model revision, configuration
     and candidates; publish the scored run only after completion. Regression covers failure, resume and invalidation.
   - If skipped: repeated work and avoidable memory pressure. Version 2 writes a new artifact; O1 remains intact.

5. **Repository hooks referenced a nonexistent Linux executable path.**
   - What this is: `.claude/settings.json` and `.codex/hooks.json` invoke Graphify before tools.
   - Problem: their hard-coded installation was absent on this Mac.
   - Fix: resolve `graphify` through PATH; both configurations parse and their commands accept an empty event.
   - If skipped: tool hooks can fail despite Graphify being installed. Full GUI-client hook behavior was not tested.

## Open findings and limits on conclusions

- **Pooled labels need independent adjudication.** They are explicitly post-retrieval, same-family judgments,
  not independent ground truth. The judging cards default to 12 code lines and 350 characters of answer text.
  Of six accepted alternatives selected by stable SHA-256 order, `run-llama__llama_index-i16628`'s `Groq.__init__`
  is questionable: it configures a client and delegates to its superclass, whereas the question asks for the chat
  completion call. The written rule excludes pass-through/configuration answers. Other samples include a valid
  sync/async alternative. This is a small qualitative check, not an estimate of label error. No labels changed;
  the roughly 85% pooled figure should not be treated as independently verified accuracy.
- **Core confidence is not a usable abstention signal.** `fuse.py`'s floor is 1/100, while any dense rank-1 result
  contributes 1/61 regardless of semantic relevance. Thus a nonempty normal index always clears the floor.
  Do not use it to route only “confident” requests offline. A calibrated fix needs negative examples and a reported
  retrieval delta; silently raising a constant would not solve it. Recorded as a follow-up in TICKETS.md.
- Historical change-task label construction also has the split-class problem (`build.py:gold_units`), already
  noted in Claude's log. Rebuilding those frozen datasets silently would invalidate comparisons. Any corrected
  dataset must be separately versioned and approved before new claims; this pass leaves it untouched.

Follow-up on Dec 5: the independent 24-case review found 19 agreements, 3 disagreements in both directions,
and 2 uncertain cases. See [LABEL_AUDIT.md](LABEL_AUDIT.md) for source evidence, protocol and blinding limits.
The review tool now supports complete snapshot source instead of relying only on the original 12-line previews.
Original pooled labels remain unchanged.

## Evidence and validation

Read the current handoff/log, build/dependency/CI settings, core index/query/storage/model paths, research ranking,
prompting, caching, citation mapping, lookup mining/resolution/pooling, relay, and relevant tests. Reviewed network
and process invocation sites for unexpected destinations, test bypasses and destructive operations. No unexplained
exfiltration destination or intentional test bypass found in that scope. Local pickle caches and pinned external
model code remain trust boundaries, not inspected supply-chain guarantees.

Baseline: 98 passed, 1 intentionally skipped real-model test. After repairs: **102 passed, 1 skipped**, both
with API keys unset and with garbage keys. Ruff and `git diff --check` pass. The smoke harness writes to the audit directory, preserving the published G1 report.
Graphify updated using its AST-only command; community labels may need a later semantic refresh.

Data checks: 177 lookup questions, 88 dev / 89 test, zero repository overlap. No `ltest` scored runs or model-answer
cache entries found. Labels and benchmark hashes are recorded before/after. Only metadata counts were examined
for test membership; no test ranking or model call was made. Cached strict and pooled dev totals reproduce.
The 171 current pooled records exceed the earlier log's 136-card batch; they are all development judgments.

Artifacts: `../2026-11-research/.work/audit-2026-12-04/` contains baseline hashes, token counts, dataset checks,
citation changes, test/eval outputs and the corrected reranker log. New local inference uses `HF_HUB_OFFLINE=1`;
no Claude calls, cluster jobs, new dependencies, product defaults, eval thresholds or frozen-label edits.

## Continuation result (completed 2026-12-05)

The corrected reranker completed all 88 `ldev` questions; original O1 is retained. Generated comparison:

| Configuration | Strict top 1 | Strict top 5 | Rerank median / p90 |
|---|---:|---:|---:|
| L3 offline hybrid | 23/88 (26.1%) | 42/88 (47.7%) | not recorded per query |
| O1 original reranker | 21/88 (23.9%) | 45/88 (51.1%) | not recorded per query |
| O1 corrected reranker | 21/88 (23.9%) | 45/88 (51.1%) | 9.5s / 12.0s |

Every top-1 and ordered top-5 result is identical to the original. The historical LOG reports O1 median 48 s,
p90 209 s; the corrected run measures 9.5 s / 12.0 s. This is not a controlled timing comparison (execution order,
repo retention and machine load differ), and excludes model loading, retrieval and indexing. No total-memory
reduction was measured. Accuracy remains below L3 at top 1: this reranker still does not justify promotion.
It does not establish a general limit on small models. Reproduce the table with
`python3 experiments/2026-11-research/.work/audit-2026-12-04/compare_runs.py`.

Cached citation correction: strict Haiku-agent mapping 45/88 -> 48/88 (51.1% -> 54.5%); pooled stays 67/88 (76.1%).
Historical union-finalist results used the old candidate mapping; these are not silently relabeled as repaired.

Not checked: complete historical agent transcripts, every old experiment, every annotation, package/model supply
chains, remote cluster state, packet-level network behavior, or an OS-level forensic investigation. No claim about
intent or universal absence of sabotage follows from this scoped review.
