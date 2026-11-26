# Is code duplication worse in public repos built mostly by AI agents? (2026-11-25)

Written by the delegated study agent (saved verbatim by the parent session; the agent's harness could not create
this file). Brief: `BRIEF.md`. Every stage, decision and resume command: `PROGRESS.md`. All tables: `stats_output.md`.

**Verdict: not distinguishable from human code.** If anything, the AI-heavy repos have somewhat *less* copy-paste
duplication. Every repo has some. AI-heavy repos are not worse than human repos from before agents existed, not
worse than recent repos with no AI trailers, and within the same repos AI-tagged commits introduce near-copies at
about the same rate as untagged commits. Not measured: "same job, different code" (semantic) duplicates, the one
place an AI-specific effect could still hide.

## Sample (147 repos included out of 259 analyzed)

| group | definition | analyzed | included |
|---|---|---|---|
| AI-heavy | created 2025-03..2026-10, ≥100 stars, ≥30% of non-merge commits carry an agent trailer over full history, ≥10k source lines (Py/TS/JS) | 100 | **53** |
| Pre-AI control | created 2018..2021-09, 100–3,000 stars, analyzed at the last commit before 2022-06-01 (before Copilot GA / ChatGPT), ≥10k lines | 100 | **56** |
| Recent untagged | created 2025–26, ≥100 stars, no AI trailers in the last 50 commits and <5% over full history | 59 | **38** |

- Discovery: 12,273 candidates; 2,480 screened for trailers; 535 had ≥30% in their last 50 commits; random picks
  with fixed seeds. AI candidates dropped mostly because AI use was recent (31 failed the full-history 30% rule)
  or the repo was under 10k lines (16).
- Tools behind AI-tagged commits: Claude Code 87%, then Cursor, Devin, Copilot, Codex.
- Group medians differ: size 68k / 21k / 26k lines; authors 13 / 33 / 7.5; age at analyzed commit 245 / 934 / 164
  days; stars 815 / 2,270 / 732 (AI / control / recent).

## 4a/4b: AI-heavy vs controls (medians; Mann-Whitney p vs AI-heavy)

| measure | AI-heavy (n=53) | pre-2022 control (n=56) | recent untagged (n=38) |
|---|---|---|---|
| jscpd duplicated lines % (min-tokens 50, min-lines 5, mild) | **1.15** [IQR 0.62–2.83] | **5.09** [1.39–9.60], p=3e-6 | 1.98 [1.19–4.19], p=0.04 |
| functions in a ≥0.6 pair, per 1k functions | 264 | 437, p=7e-9 | 333, p=0.015 |
| functions in a ≥0.8 pair, per 1k functions | **140** | **263**, p=6e-9 | 188, p=0.013 |
| functions in a ≥0.95 pair, per 1k functions | 50 | 116, p=9e-7 | 57, p=0.28 |

- Size-matched pairs (52): the AI repo is lower in ~44/52 (Wilcoxon p<1e-7).
- Adjusted for size, language, team and age: vs controls −75% jscpd [CI −84%, −60%], −56% on ≥0.8 functions;
  vs recent untagged −29% jscpd [−45%, −8%], −29% on ≥0.8 functions.
- Robust to a stricter file filter, to dropping research code / script collections (AI 1.14% vs control 4.05%,
  p=5e-4), and holds in JS/TS. In Python repos: no difference vs recent untagged (p=0.9).
- Dose-response over 129 post-2025 repos: higher AI commit share goes with slightly less duplication
  (Spearman ρ −0.19 to −0.25).
- Prevalence: 6/53 AI repos have jscpd ≥5% vs 28/56 controls; none of the AI repos reach ≥10% vs 14 controls.

## 4c: within the same repos (44 AI repos with ≥2k added lines in each class)

Near-copy "later copies" introduced per 1,000 added lines:

| threshold | AI-tagged (median) | untagged (median) | repos where AI higher | Wilcoxon p | pooled AI ÷ untagged |
|---|---|---|---|---|---|
| ≥0.6 | 3.13 | 2.71 | 26/44 | 0.13 | 1.01× |
| ≥0.8 | 1.53 | 1.26 | 28/44 | 0.11 | 0.89× |
| ≥0.95 | 0.44 | 0.46 | 28/44 | 0.08 | 0.73× |

Per-repo medians lean ~+20% toward AI commits, but nothing is significant and pooled rates lean the other way;
surviving-lines counting gives the same picture. A small effect (up to ~+25%) can't be ruled out; a large one isn't there.

## 4d: how serious

| hand-classified sample (one rater) | harmful | benign | false positive |
|---|---|---|---|
| AI-heavy, 50 pairs | 16 (32%, 5 major) | 29 (58%) | 5 (10%) |
| AI-heavy, ≥0.8 band (25) | 10 (40%) | 15 (60%) | 0 |
| AI-heavy, 0.6–0.8 band (25) | 6 (24%) | 14 (56%) | 5 (20%) |
| Control, 30 pairs | 10 (33%) | 18 (60%) | 2 (7%) |

- Precision: 90% of detected pairs are real textual duplicates (100% at ≥0.8); only 32% are harmful (40% at ≥0.8).
  Same mix in both groups.
- Harmful AI examples: a 35-line function copied between US and KR batch scripts; a React `Fold` component copied
  into a second folder; an origin resolver re-implemented in another package that had already drifted;
  `is_docker_running` copied verbatim into two modules.
- Rough scale: ~5–6% of functions in a typical AI-heavy repo sit in a harmful ≥0.8 near-copy; roughly twice that in controls.
- Diverged clones: 9.2% of ≥0.8 pairs (13.8% of ≥0.6) had exactly one copy edited after the second appeared
  (upper bound: any later edit counts).
- Clean-up commits ("remove duplicated", "extract shared", "DRY") are rare everywhere: 0.68 / 0.74 / 0.79 per 1k
  commits (AI / control / recent), in 15/53, 20/56, 7/38 repos. 80% of AI-repo clean-ups are themselves AI-tagged
  (base rate 65%). One maintainer: "Deslop: consolidate AI-duplicated utilities into shared helpers" (kody-hq/kody).

## Literature
- GitClear 2025 and 2026 (vendor, not peer reviewed, mostly private repos): duplicated blocks up 8× in 2024 and +81%
  2023→2026. A time trend; doesn't split code by author.
- Huang et al., MSR 2026 (arXiv 2601.21276, peer reviewed): agent PRs showed more embedding-based redundancy than
  human ones (0.29 vs 0.15); the redundancy analysis covers one repo (crewAI) with no detector validation.
- RepoReuse (arXiv 2609.35357, preprint): duplicated logic in 50.8% of task chains by turn 5. Lab benchmark.
- "Debt Behind the AI Boom" (arXiv 2603.28592, preprint, 6,299 repos): code smells, no duplication, no human baseline.
  Agent census (arXiv 2606.24429): trailers are a lower bound on agent use. FSE 2025: generators copying external code.
- Gap: no prior study compares whole-repo duplication of agent-heavy repos against matched human repos.

## Caveats
- Trailers undercount AI use (biases within-repo and recent-untagged comparisons toward "no difference"; the
  pre-2022 controls are AI-free by date).
- Controls are older, bigger teams, more stars, ~a quarter research code or script collections. Adjustment and the
  products-only check shrink the gap but don't close it. Honest reading: "not worse", not "AI makes code cleaner".
- AI repos are young (~8 months); duplication may accumulate later; blame sees only surviving code.
- Textual near-copies only; ≥0.8 is the trustworthy band. Attribution via blame is approximate.
- One rater, no second check. PMD CPD cross-check not run. Py/TS/JS only, public repos with ≥100 stars.

## Plain language (for the PM)
We checked 147 real, fairly popular open-source projects: 53 built mostly with AI coding assistants, 56 written by
people before those assistants existed, and 38 recent ones with no sign of AI help. Every project has some copied
code, and about a third of the copies we looked at by hand are the kind that cause bugs later. But the AI-built
projects don't have more than the human-written ones; on our measures they have somewhat less, and within the same
project the AI's changes add copies at about the same rate as people's. So "AI floods codebases with duplicates" is
not supported by public data, at least for copy-and-paste. Not checked: code that does the same job but is written
differently.

## Files
`repos.csv` (URL, analyzed commit, stars, AI share, LOC, included), `results_{ai,control,recent}.csv`,
`results/hand_sample_{ai,control}.csv`, `repo_labels.csv`, `stats_output.md`, scripts. `results_strict/` can be
deleted. Clones (~22 GB) are under the session scratchpad `prevalence/repos/` and can be deleted.
