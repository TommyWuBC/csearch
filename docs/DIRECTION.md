# csearch: where we are and where to go (2026-11-25)

## Evening update: the evidence changed, and the morning recommendation no longer holds

| Question | Result | Source |
|---|---|---|
| Do AI-built repos have more duplicated code? | **No.** 53 AI-heavy public repos vs 56 human repos from before AI tools and 38 recent repos with no AI: the AI-heavy ones have *less* copy-paste (median 1.15% vs 5.09% and 1.98%). Inside the same repos, AI-written changes add copies at about the same rate as human ones. Only "same job, different code" duplicates weren't measured. | `experiments/2026-11-prevalence/REPORT.md` |
| How accurate is csearch now? | On 59 fresh blind questions (4 repos, settings fixed before seeing results), the exact function is in the top 5: **78% fully offline** (was ~45%), **90% with Haiku picking the best of 30** (~4 s, ~$0.004 per search). Right file in top 5: 90% / 92%. | `experiments/2026-11-accuracy/REPORT.md` |
| What were the wins? | Down-ranking test/example/generated files; the Qwen3-Embedding-0.6B model; extra embeddings for slices of long functions; a TS/JS parser fix that raised the share of TypeScript code that is searchable at all from 29–48% to 91–97%. | same |
| Does "just ask Claude Code" beat it? | **Yes.** Sonnet found the right function first on 59 of 59 held-out questions (including the private apptrack), median ~7 s, ~$0.13 per question. Caveat: a similar Claude model wrote the answer key. | same |

**What this means.** The duplicate guard's "AI makes more copies" premise isn't supported by public data. Plain-English
search now works (78% offline, 90% with a cheap model), but an AI agent answers "where is X?" perfectly in a few
seconds, so the people this was for (AI-first developers) already have a better option. csearch's remaining edge is
being free, instant and offline.

**Options for the human:**
1. **Stop building; publish what we learned.** The duplication comparison looks new (no prior study compared
   AI-heavy repos with matched human repos), and "agents already solve code search" is a measured, citable result.
   About a week. Useful to others, but not a tool people run.
2. **Release csearch small and honest:** a free, offline, private code search (78%, or 90% with an optional cheap
   model), for people who can't or won't send code to an AI. Low effort since the engine work is done; likely few users.
3. **Re-brainstorm a different problem, evidence first:** measure the pain (as we did today) before building.
   Leads from today: "same job, different code" duplicates (the one untested AI-specific angle); checking what
   agents built, for people who don't read code. Handing work between Claude and Codex at usage limits is a real pain
   but already crowded (10+ tools).

---

## Morning memo (superseded by the update above)

Written overnight after a full re-think. Every number here comes from experiments run last night.
The scripts are in `experiments/2026-11-reuse/` and the raw runs were kept local.

## TL;DR

- **The original idea was "plain-English Ctrl+F for your codebase."** It works now that two bugs are fixed: it finds the
  right code 48% of the time against grep's 19%. It's a nice-to-have, though, and AI-first developers ask their agent
  instead. Keep it as a feature, not the headline.
- **Agents finding code is not the problem anymore.** In 82 completed test runs, Claude Sonnet found and reused existing
  helpers 87–97% of the time. In 10 out of 10 cases it noticed an existing copy of the code it was about to write.
- **Agents duplicating code on purpose *is* a problem, and it's what actually happened in your repos.** When we replayed 12
  real duplication incidents from BuzzBoard, apptrack, cue and site, Claude re-created the duplicate 72% of the time.
  It usually even said so ("note: page.tsx already has one"), and nobody acted on it.
- **A precise warning at write time cut that to 50%.** That's a new check that runs after every agent edit, flags only
  near-copies, and says what to do. A vague "these look similar" note did nothing (67%). The check takes ~0.2s, runs
  locally, needs no API key, and fired in 5 of 53 ordinary coding runs (9%), one of which was a real duplicate.
- **Recommendation: reposition csearch as a duplicate guard for AI coding agents**, built on the engine we already
  have. Plain-English search stays as a secondary command.

## What we tested, and what each result means

| Question | Result | So what |
|---|---|---|
| Does the search engine work? | Two product bugs found and fixed: the AI model was loading with random weights, and the TS parser crashed on real React files. Plain-English search now finds the answer in the top 5 for 48% of 52 blind questions, against 19% for grep. The 14 "different words" questions are still hard (2 of 14). | The original product works, but its edge is modest. |
| Do agents need help *finding* code? | Re-adding a deleted function: Sonnet reused the existing helper in 28 of 29 tasks. Feature requests where the helper is incidental: 20 of 23. | No. This matches the industry: Claude Code uses grep, and Cursor is phasing out its semantic index. |
| Does duplication happen anyway? | Duplicate scan of your 4 AI-built repos: real duplicates in all 4. Examples: BuzzBoard's whole friends UI is copied between the page and the sidebar, and apptrack has the same rate formatter in server and web. | Yes. It's copy-and-keep-going, plus teammates working in parallel (cue's copies came from 2 people on the same day). |
| Will an agent re-create them? | Replaying 12 real incidents (remove the later copy, ask for it again, 3 repeats): **72% duplicated again**. | Yes, deliberately. It knows the copy exists and stays in scope. |
| Does a warning change that? | Vague FYI warning: 67%. **Precise near-copy warning: 50%** (18 of 36 vs 26 of 36). Fixed consistently on the same incidents, e.g. `ownStatusDot` reused 3 out of 3 times and `LocationBadge` moved to shared code 3 out of 3. | A third fewer duplicates. Wording and precision are everything. |
| Is it annoying? | v3 fires on 5 of 53 ordinary edits (9%): 1 real duplicate the tests missed, 3 borderline (similar Gmail/Microsoft flows), 1 noise. Runs in ~0.2s. | About the noise level of a linter rule. |
| Does it catch "same job, different code"? | No. The fast model can't tell those apart from noise (cue's two `pageText` functions score 0.56, below random pairs at the 99th percentile). | Phase 2, with a stronger model and an opt-in setting. |
| Cheaper model (Haiku)? | Duplicates 12 of 12 without the guard and 11 of 12 with it. The warning named the right copy in 10 of 12 runs, and Haiku ignored it. | Cheap agents need the stronger "block" mode (week 3). The guard only works if the agent acts on it. |

### Where it didn't help, honestly
- **Cross-package copies** (apptrack's web `formatRate` vs the server's `formatRateStat`): the agent keeps the copy.
  This is defensible, since the web app can't import server code. The real fix is a shared package, and the warning
  message already says "ignore if intentional".
- **Tiny helpers** (5-line `baseUrl`): the agent judges sharing isn't worth it. Probably right.
- **Big components** (`FriendRow`): the warning fires but the refactor is large, so the agent copies anyway.

## Options

| | What it is | Evidence it's needed | Competition | Verdict |
|---|---|---|---|---|
| **A. Duplicate guard for agents** | Automatic check on every agent edit, plus a PR/CI check and a cleanup report | Real duplicates in all 4 of your repos; 72% → 50% in replays (Sonnet); Anthropic closed the "detect duplicates" feature request as *not planned*; GitClear: copy-paste up 8×, refactoring down from 21% to 3.8% of changes | DRYwall (on-demand copy-paste finder, not automatic), Pharaoh (cloud), prompt rules in CLAUDE.md. None measured. | **Recommended** |
| B. Plain-English search for humans | The original idea, terminal tool plus VS Code | Works (48% vs 19%), but AI-first developers ask their agent | Semble, ColGrep, grepai (agent-focused) | Keep as a secondary command; it shares the index, so it costs nothing extra |
| C. Search tool for agents | "Give the agent semantic search" | Frontier agents already find code 87–97% of the time | Very crowded (6+ tools) | Drop |
| D. Graph features (Graphify) | The old plan's phase 3 | None from tonight | — | Drop for now |

## The product (option A), concretely

**One-line pitch:** *"Your AI agent keeps copy-pasting code it already knows exists. csearch catches it the moment it
happens, locally, in 0.2 seconds, and tells the agent how to fix it."*

**User experience:**
1. `uv tool install csearch` then `csearch init` in a repo. That builds an instant index (static model, under 1s for a 25k-line repo)
   and adds the hook to `.claude/settings.json`. It can also ship as a Claude Code plugin.
2. The developer works normally. When the agent writes a function that's a near-copy of one elsewhere, the agent
   immediately sees: *"`Avatar` (FriendsSidebar.tsx:23) is a near-copy of `Avatar` in friends/page.tsx:19 (~100% the same).
   To keep one copy, import it or move it to a shared module…"*. It usually fixes it in the same turn.
3. `csearch dupes` gives a one-off report of existing duplicates, ranked, with locations.
4. `csearch dupes --diff origin/main` runs as a PR/CI check. It catches the parallel-teammate case (cue) that a
   single session can't see.
5. `csearch query "where do we …"` is the original plain-English search, as a bonus.

**How it works:** what we already built (tree-sitter chunking, SQLite index), plus the fast static embedding model,
plus a token-overlap check for precision, plus "only flag similarity that this edit introduced".

## Plan (about 4 weeks)

| Week | Deliverable | Done when |
|---|---|---|
| 1 | **Productize the guard.** Move the guard logic into `core/` (static-model index in `csearch.db`, per-file incremental update inside the hook). Add `csearch hook` (stdin→stdout, Claude Code JSON), `csearch init`, and plugin packaging. Port the replay incidents as test fixtures. | One command installs it on BuzzBoard; the hook takes under 300ms; tests are green |
| 2 | **Benchmark in the repo.** Move `experiments/` into `evals/reuse/`: replay incidents (grow to ≥30, adding public OSS repos so it's shareable), ordinary-task false-alarm rate, and models (Sonnet, Haiku, plus one non-Claude agent if possible). Numbers are generated into a report. | `REPORT.md` shows the duplicate rate with and without the guard, plus the false-alarm rate, all script-generated |
| 3 | **Make it bite harder, safely.** A/B the message wording; a warn-before-write variant; an opt-in "block" mode; `csearch dupes` and `--diff` with a GitHub Action; an opt-in stronger model for "same job, different code". | The duplicate-rate reduction improves on the benchmark without raising false alarms above ~10% |
| 4 | **Ship it.** Dogfood on your active projects and with 2–3 friends (the local hook log shows warnings acted on vs. ignored); README built around the benchmark; PyPI release. | Real users have it installed; we know the "warning acted on" rate |
| later | Hooks for Cursor, Codex and Gemini CLI; VS Code view of `dupes` and `query` | — |

**Stop or rethink if:** the larger benchmark shows less than a 10-point reduction, or false alarms go above 15%, or
dogfooding shows people turn it off. Then fall back to B.

## Decisions I need from you
1. **Go with A** (duplicate guard, with search kept as a bonus)? Or pick B, or something else.
2. **Can the benchmark use incidents from your private repos?** Only as local evidence (the default), or never.
   Public numbers will come from public repos either way.
3. **Rename/reposition?** "csearch" still fits the engine, but the README, AGENTS.md and the tickets need rewriting for A.
   I won't rewrite AGENTS.md (the plan of record) until you say yes.

## Done overnight (branch `explore/reuse-guard`, not pushed)
- Fixed: jina model loaded with random weights (now pinned and correct); tree-sitter 0.26 segfault on real TSX
  (pinned to 0.25, with a regression test); `vendor/` folders not skipped.
- Eval: 52 blind, human-approved questions over Flask and Requests; a real ripgrep baseline; real-model eval mode.
- Experiments and scripts in `experiments/2026-11-reuse/`, results summaries in `experiments/2026-11-reuse/results/`.

## Caveats
- Small samples: 12 replay incidents × 3 repeats (Sonnet) and 1 repeat (Haiku), all from your repos. The direction holds
  up across repeats, but the exact percentages will move.
- "Duplicate" is scored mechanically: a local function re-created vs. imported or moved. Some duplicates are
  justified (package boundaries).
- Some external numbers (GitClear, the Cursor forum) are vendor or forum sources.
