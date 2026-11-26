# Does csearch cut an agent's usage on real coding tasks? (2026-11-26)

**Answer: no.** It saves about 3–7%, far short of the 25% bar, at the same quality.

**Setup.**
- *Tasks:* 20 real past commits (Flask 6, Requests 6, cue 5, BuzzBoard 3), each replayed from the commit's parent
  in a fresh export.
- *Runs:* Claude Code (Sonnet, headless) per task, twice per arm. Both arms got the same read-only shell. The "cs"
  arm also got `cs` (warm Qwen3 search returning exact function line ranges) and a two-sentence note on using it.
- *Grading:* a blind Sonnet judge compared each change with the original developer's (yes / partial / no).
- *Scripts:* `mine_tasks.py`, `cs_server.py`, `bin/cs`, `ab_run.py`, `grade.py`. Raw runs in `.work/` (not committed).

**Results (80 runs).**
- *All runs:* plain 25 correct / 7 partial / 8 no; csearch 28 / 12 / 0. Cost per task: plain mean $0.180 (median
  $0.149, 9 steps), csearch mean $0.189 (median $0.179, 11 steps). Per-task cost ratio cs/base: median 1.00.
- *Why the 8 "no"s don't count:* all 8 were plain runs that made no change at all. The agent mistyped the long
  scratch path (`…csearch-a662…` instead of `…csearch/a662…`), so its reads were refused and it gave up (a setup
  artifact; the csearch arm got correct relative paths from `cs`).
- *Excluding those 8:* correct 78% (plain) vs 70% (csearch); mean cost $0.189 vs $0.189; per-task ratio median
  0.97, mean 0.93 (csearch cheaper on 15 of 19 tasks). Median tokens 140k vs 158k.
- *Did agents use it?* csearch was used in 37 of 40 runs when offered.

**Why there were no savings.** Plain Claude Code already reads files in sections far more than whole (70 sectioned
vs 29 whole reads), and grep finds the right place in a step or two. `cs` adds a call and a few reads on top of
that, rather than replacing exploration.

**Caveats.**
- 20 tasks, 2 repetitions, one model (Sonnet).
- Mid-size repos (largest: Flask, Requests, cue's ~2k-line files); a 500k-line monorepo was not tested.
- Rerun with short run paths to remove the artifact entirely; it can only make csearch look worse, since the
  artifact mostly hit the plain arm.
