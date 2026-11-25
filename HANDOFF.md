# Handoff — csearch

Last updated: 2026-11-25 by Claude Code (overnight autonomous session, branch `explore/reuse-guard`, not pushed)

## Current state
The project is at a **direction decision**. Read `docs/DIRECTION.md` first. It recommends repositioning csearch as a
**duplicate guard for AI coding agents** (a PostToolUse hook that flags near-copies the agent just wrote), with
plain-English search kept as a secondary command. **Awaiting the human's choice.** Do not rewrite AGENTS.md (the
plan of record) or start the 4-week plan until the human confirms.

## Last actions taken
- Fixed 3 product bugs (commit `c9d6ce6`):
  1. `LocalEmbedder` loaded jina-v2 without `trust_remote_code`, which gave random weights. It now loads with pinned revisions.
  2. tree-sitter 0.26 segfaulted on real TSX. Pinned to `<0.26`, with an anonymized regression fixture.
  3. `vendor/` folders were not skipped.
- Eval (commit `2f8081d`): 52 blind, human-approved queries (`evals/labeled_queries/`), a literal ripgrep baseline,
  and `--embedder local`. Official G1 with the fixed model: hybrid R@5 0.481 vs ripgrep 0.192 (pass); MRR pass;
  vocab_gap 0.143 vs the 0.15 bar (FAIL by one query). Report: `evals/REPORT_G1.md`.
- Reuse experiments (scripts in `experiments/2026-11-reuse/`, summaries in `results/`; raw runs are in the session
  scratchpad and contain copies of private repos, so they are NOT committed):
  - Function re-add tasks (30 tasks): Sonnet reused the helper in 28/29. The hook made no difference.
  - Incidental-helper feature tasks: Sonnet baseline 20/23 reused. The hook run was lost to a usage outage and not re-run.
  - **Replay of 12 real duplication incidents** from the human's repos (3 repeats): Sonnet duplicates 72% →
    50% with guard v2 (36 runs each). Guard v1 (vague FYI) 67%. Haiku: 12/12 → 11/12 (it ignores the warning).
  - Guard v3 false alarms: fires in 5/53 ordinary runs (1 real duplicate, 3 borderline, 1 noise), ~0.2s per call.

## Next action
Get the human's decision on `docs/DIRECTION.md` (3 questions at the bottom). If they pick A, week 1 means moving
`experiments/2026-11-reuse/guard3.py` logic into `core/` (static-model index in `csearch.db`, incremental per-file update),
plus `csearch hook` / `csearch init` CLI and Claude Code plugin packaging.

## Gotchas
- Static model (potion-code-16M-v2, via `model2vec`) is not yet a project dependency; experiments use
  `uv run --with model2vec`. Adding it requires sign-off (new runtime dependency). `--with model2vec` upgrades
  huggingface-hub in the overlay env, which breaks transformers in the same process, so keep them in separate processes.
- Guard bug fixed during experiments: a candidate with the same name as the new function was excluded as "already
  called" (its own `function X(` matched). Same-name copies are the most common duplicates.
- Hook `additionalContext` reaches the model, but stream-json transcripts only show it with `--include-hook-events`.
- Headless runs: long absolute paths make agents mistype paths, which caused permission denials in 8 runs. Use short run dirs.
- Existing `.csearch` indexes built before `c9d6ce6` contain garbage vectors under the same model id. Delete and re-index.

## Do not
Do not push, merge to main, or rewrite AGENTS.md/README before the human decides. Do not commit raw experiment runs
(private code). Do not change the default model without eval and sign-off. Keep `core/` headless.
