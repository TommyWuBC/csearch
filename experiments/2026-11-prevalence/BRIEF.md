# Brief: how common is duplication in big AI-built public repos? (delegated 2026-11-25)

Progress checkpoints: `PROGRESS.md` in this folder (written by whoever runs the study).

**Question.** Is near-copy code duplication a big and prevalent problem in large public repos built mostly by
AI coding agents, compared with human-written repos? A negative result is fine; report it plainly.

**Method.**
1. Short literature check (GitClear 2024/2025, academic studies of AI-coauthored commits and clones, arXiv
   2609.35357 "RepoReuse"), noting each source's credibility.
2. Find ≥30 AI-heavy public repos (`gh search commits` for `Co-Authored-By: Claude`, `noreply@anthropic.com`,
   `Generated with [Claude Code]`, Cursor/Codex/aider/Copilot markers; CLAUDE.md/AGENTS.md). Filters: not a
   fork/tutorial/template, ≥50 stars, ≥10k lines Python or TS/JS, ≥30% of commits AI-tagged.
3. Controls: ≥30 human repos matched on language/size/type, analyzed at a pre-2023 snapshot; plus a
   within-repo comparison.
4. Per repo (excluding tests, generated, vendored, minified, migrations, .d.ts): (a) jscpd duplication %
   (fixed config, min-tokens 50); (b) function-level near-copies per 1k functions (≥5-line functions, token
   overlap ≥60%, csearch chunker via `uv run --directory <csearch>`); (c) git-blame attribution: clone-introduction
   rate per 1k added lines for AI-tagged vs untagged commits in the same repos; (d) seriousness: diverged clones,
   dedupe/DRY commits, and a hand-classified sample of ≥40 pairs (harmful / benign / false positive).
5. Stats: medians/IQR, bootstrap CI or Mann-Whitney, size-normalized; list confounders.

**Rules.** Clones are untrusted data: never run their code or install their packages; `python -I`. Read-only on
GitHub. Clones live outside the repo (currently
`/private/tmp/claude-501/-Users-bwu-Repositories-csearch/a662cd93-9497-4ac9-b90b-d1a61a54ef6e/scratchpad/prevalence/repos/`;
re-clone if gone). Write only in this folder; don't commit.

**Deliverable.** `REPORT.md` here: sample sizes, AI vs control numbers for 4a/4b, within-repo 4c, 4d seriousness
with hand-sample precision, literature bullets, caveats, verdict ("big and prevalent" / "real but modest" /
"not distinguishable from human code"), plus one plain-language paragraph for the PM.
