# Research plan: how far can cheap code search go? (started 2026-11-26)

**Question.** Given a natural-language request, return the function that has to change, with accuracy close to an agent
searching by itself and at a fraction of the cost. Push accuracy (top-1) and cost and latency per search, preferably
both. The human authorized independent decisions and backtracking.

**Starting point** (old 59-question set; Claude-written, reused many times, so treated as a sanity check only):
- *Fully local:* small model + AI-written descriptions 46% top-1. Qwen3 + descriptions 58%.
- *With a Haiku pick of the top 30:* small model 83% top-1 / 90% top-5 at ~0.35¢ and ~4 s per search.
- *Claude Code agent:* 100% at ~13¢ and ~7 s.

## Benchmark v1: independent, larger, and with a frozen test split

Every question comes with ground truth it did not need an AI to write: the functions a real change edited.
- **I-Py, issues → fix (Python):** SWE-bench Verified, the standard localization benchmark used by Agentless and
  LocAgent. Capped at 30 per repo. requests and flask are dropped: they were tuned on before.
- **I-JS, issues → fix (JS/TS):** SWE-PolyBench 500, the JavaScript and TypeScript instances. Capped at 30 per repo.
- **F, fresh commits (Python + JS/TS):** human-written commit subjects from large active repos, Aug–Nov 2026. Each
  maps to the 1–3 functions it changed. These are short like real product queries, and most are probably newer
  than the models' training data, so models are unlikely to remember the answers.

**Rules for building it.**
- *Snapshot:* every question is searched in the repo exactly as it was before the change (the parent or base
  commit). The fix itself is never visible.
- *Ground truth:* implementation functions overlapping lines the change removed or edited, at that snapshot.
  Test and doc files are excluded. Changes touching more than 5 functions are dropped.
- *Split:* each instance is assigned to dev (1/3) or test (2/3) by a stable hash of its id. Decisions use dev; test
  is scored only at milestones and reported in full.
- *Metrics:*
  - acc@1 and acc@5: any ground-truth function in the top k. This is what a person jumping to code needs.
  - all@5: every ground-truth function in the top 5, the literature-style number.
  - file@1 and file@5, and coverage@30.
  - Cost and latency per search, plus index cost.
  - Reported per set, because long issue reports and short queries behave differently.

## Research questions, in order
1. **Baselines on the new benchmark:** keywords, tiny, small and big models, each with and without descriptions,
   and each with and without the Haiku pick. Does the 83% survive?
2. **Raise coverage@30, which caps every pick step:** blends, query rewriting for long issues, file-level
   aggregation, larger candidate pools.
3. **Make the pick step local:** train a small reranker on real (query → changed function) pairs from training repos
   that never appear in the benchmark. If it matches Haiku, there's no AI call per search.
4. **Cut cost:** cheaper or shorter descriptions, describing only some functions, smaller pick prompts, fewer
   candidates.

**Stop or backtrack rules.**
- If a result reverses on test, report it and don't tune further on test.
- If (1) shows the 83% was an artifact of the old set, write that up first.

Notebook: `LOG.md`. Each finished study gets its own write-up file.
