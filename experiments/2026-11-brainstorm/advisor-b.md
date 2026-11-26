# Advisor B: what should csearch do next?

Date: 2026-11-25. Based only on BRIEF.md and the two data reports, plus light web research (vendor claims marked unverified).

## 1. Recommendation: do not keep improving csearch as it is. Spend one week on two cheap kill-tests, then probably pivot.

The numbers say one thing plainly: **a bare Claude Code agent, using only grep and read, got 100% top-1 on the held-out set (59 of 59) for about $0.13 and 7 seconds.** csearch's best local result is 49% top-1 and 78% top-5. The only way it reaches the owner's 86-90% is by calling Claude Haiku to re-rank. That removes the "offline, no-AI" selling point and still loses to the agent.

So csearch has to win on something the agent can't do cheaply, and nothing measured so far shows that. The "fewer tokens" claim is the only remaining reason to exist, and it is untested.

I would not call it dead yet, because the gap between "untested" and "false" is cheap to close (section 3). But I would not write more engine code until it is closed. Further accuracy work (rerankers, descriptions, bigger models) has already shown low returns: local rerankers gave about 0 gain, descriptions gave +8 points on top-1 and nothing on top-5.

## 2. Critique of the two criteria

**Criterion 1, top-1 >= 90%.** This is the right bar for a human typing into a CLI, because a person won't read five results. It is the wrong bar for an agent. An agent reads several candidates and checks them; for it, what matters is "is the answer in the top ~5-8, with short snippets" (78% now, 90% file-level) and "how many tokens did that cost." Applying a human bar to an agent product makes the project look further from done than it is, and it misdirects effort into re-ranking.

For the human use case, 90% top-1 is reachable only with an LLM re-rank (86% held-out, 4 s, needs a Claude login). That is a different product ("AI search with a local pre-filter"), and competes with just asking Claude Code. I'd drop the human-CLI framing as the goal.

**Criterion 2, fewer tokens than the agent searching alone.** This is the right bar, and the only commercially meaningful one. But three problems:

- **The baseline in the brief is inflated.** The $0.10-0.13 per question includes a fresh session's fixed system prompt. Inside a running session, three grep/read calls probably cost a few thousand tokens (my estimate, unverified). csearch output also costs tokens, and agents tend to re-read the file anyway to verify a hit, which erases savings (a common observation in the Semble discussion threads, anecdotal).
- **The test repos are too small to show savings.** Grep works well on 120k lines. Published savings claims (Semble's "98% fewer tokens", Zilliz's "~40%") are vendor numbers against "grep plus read whole files" baselines (unverified, and the baselines are generous). Real savings, if any, appear on very large repos that a student can't easily test, or on vaguely worded questions.
- **The right metric is tokens per correct finished task**, not tokens per search. A tool that saves 50% on search but is used 30% of the time, or sends the agent down a wrong path 10% of the time, can net out negative.

Also note the agent's skill adoption is a separate gate: models trained on grep tend to prefer it. "Agents prefer it" needs to be measured, not assumed.

**Reachable?** Plausibly on large repos only; unproven on typical vibecoder repos (small, under 100k lines), which is exactly the target audience. This is the core weakness: vibecoders' repos are the ones where grep already works.

**Competition is real and ahead.** Semble (free, MCP, installers, published benchmark), claude-context (Zilliz, thousands of stars), grepai, osgrep, mgrep, ColGrep, and reportedly Cursor moving toward grep over its semantic index (unverified). Semble claims 0.88-0.90 nDCG on Python/JS; csearch's own number on Semble's benchmark is 0.81-0.86, which is below Semble on the one comparison available. Semble has not been run on the owner's blind set, which is a gap.

## 3. Decisive experiments (do these before any new engine work)

**E1. Where do agent tokens actually go? (1-2 days, almost free.)**
Parse the owner's own Claude Code and Codex session logs (stored locally as JSONL under ~/.claude/projects). Classify each tool call: search/explore (grep, glob, file reads before first edit) vs edit/test/other. Report the share of total tokens (including cache reads) spent on code finding.
- Pass: code-finding is >= 25% of session tokens. Then a 40% saving on it is worth ~10% overall, which is at least visible.
- Fail: under 10%. Then the token story is capped below ~5% total and I would stop csearch.

**E2. Head-to-head with Semble on the owner's blind set (half a day to a day).**
Install Semble, run the same 59 held-out and 52 dev questions, same scoring.
- Pass: csearch local is within 5 points of Semble on top-5 (or clearly ahead on TS), or has a feature Semble lacks that matters.
- Fail: Semble is ahead by more than 5 points at no extra cost. Then csearch has no reason to exist as a separate tool; contribute upstream or stop.

**E3. In-session A/B, only if E1 and E2 pass (3-5 days, mostly agent time).**
30 realistic tasks (find-and-change, not pure lookup) across 4 repos, including one large repo (500k+ lines; any big open-source repo). Run each with and without the csearch skill, same model, fresh session. Record total tokens, success, wall time, and whether the agent chose csearch without being forced.
- Pass: median total tokens down >= 30% at equal or better success, and agent calls csearch in >= 70% of tasks.
- Fail: under 15% saving or under 40% adoption. Stop.

## 4. Alternatives (if E1 or E2 fails, or in parallel as the real direction)

The duplication study already killed one pivot: AI-heavy repos do not have more copy-paste than human repos (jscpd 1.15% vs 5.09% and 1.98%). Don't revive the "duplicate guard" as a prevalence-driven product. (The caveat: semantic duplicates were not measured, and 72% replay duplication in the owner's own repos is a small, private sample.)

**Alt A: Agent session analyzer ("where did my tokens and turns go").** Reads local transcripts, and reports waste patterns: repeated file reads, re-exploration after compaction, failed retry loops, tool-output bloat, and suggests specific fixes (lines to add to CLAUDE.md/AGENTS.md, files to exclude). Evidence of pain: people constantly complain about context loss, compaction quality drops, and agents re-fetching files and re-trying rejected approaches (several dev.to/HN posts; anecdotal, no systematic survey). Usage-limit pressure is also why the handoff-tool niche exists. Competition: ccusage and similar cost trackers (from memory, unverified details) show cost but not diagnosis; Claude Code has /context built in. Risk: vendors can add this natively. Advantage: E1 is already the first prototype, so the work isn't wasted. Real users: people hitting limits.

**Alt B: Conventions and decisions memory that is checked, not just written.** A tool that learns from the repo and from past agent corrections (rejected approaches, naming and structure conventions), writes the rules, and then flags when a new diff violates them. Evidence: "ignores project conventions" and "forgets rejected approaches" are among the most repeated complaints; the standard fix is a hand-written CLAUDE.md, which people say is the minimum. Competition: /init, many AGENTS.md generators, memory plugins (details unverified). Checking compliance is the thinner part of the market. Risk: hard to make rules precise enough to avoid noisy warnings.

**Alt C (lowest confidence): review aid for large agent diffs ("does this diff do what I asked, and what else did it touch").** The pain (review burden, "getting slopped") is well documented, but the space is crowded with funded tools (CodeRabbit, Greptile, built-in Claude review; from memory). Only worth it with a very narrow angle. I'd list it for completeness, not recommend it.

Pick Alt A first: cheapest, reuses E1, and has the clearest real users.

## 5. Biggest risk in this recommendation

That I'm killing csearch too early on evidence from favorable conditions: repos of 120k lines or less, a Claude-labeled test set, and an agent baseline labeled and run by similar Claude models (correlated bias, as the report itself says). If the real value of semantic search only appears on huge repos or vaguely worded questions, E3 on a big repo is the only test that would show it, and I've made it conditional on cheaper tests. Mitigation: include a large repo in E3, and treat E1 as a ceiling on value, not a verdict on the engine.

## Unverified / not checked
- All token-saving percentages (Semble 98%, Zilliz ~40%) are vendor claims with generous baselines.
- Competitor details (ccusage, Cursor's grep move, star counts) are from search snippets or memory.
- I did not run any code, read the source, or open the other planning documents, as instructed.
