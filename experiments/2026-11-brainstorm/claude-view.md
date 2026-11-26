# Claude Code's view (written before reading the advisors)

**On the two criteria.**
- **Top-1 ≥ 90%** is the right bar for a *human* typing into a CLI. For an *agent skill* it's the wrong bar: the agent
  reads 5–10 short candidates and picks, so the agent is the re-ranker. What matters there is "the answer is in what
  we show" plus a small output. Our Haiku re-rank test is effectively a simulation of that (86% top-1, 90% top-5 on
  held-out). And because Claude Code alone already scores ~100% by grepping, an agent using csearch must still fall
  back to grep when csearch misses, or it gets *worse*. The real metric is tokens-to-correct-answer, fallback included.
- **Token savings** is the right question, but it's unmeasured. Today's $0.10–0.13 per question includes each fresh
  session's fixed prompt; the honest comparison is the extra tokens inside an ongoing session. My guess: a lookup step
  costs 3–10× fewer tokens with csearch (~1–2k tokens of results vs ~5–20k of grep output and file reads), but the
  lookup step may be a small share of a whole coding task.

**The competitive problem.** Semble already occupies exactly this position: an agent skill/MCP that cuts search
tokens, with installers, a public benchmark, and a static model that indexes a repo in under a second. Our index takes
15–20 minutes on a big repo. csearch only has a moat if it is clearly *more accurate* than Semble on realistic blind
questions, and we haven't measured Semble on those.

**What I'd do.** Run two decisive experiments (about 1–2 days each), then decide. No new building until both pass.
1. **Accuracy moat:** run Semble on our dev and held-out blind questions (same scoring). **Pass:** csearch beats it by
   ≥10 points on function-level top-5 (or matches it while being clearly better on top-1). Otherwise there's no
   differentiation: stop, and offer our findings (path priors, TS parser gaps, blind benchmark) upstream.
2. **Real token savings:** Claude Code on the 59 held-out questions plus ~15 real coding tasks in the owner's repos,
   with vs without a csearch skill. Measure total tokens, correctness, and how often the agent actually uses csearch.
   **Pass:** ≥40% fewer tokens at equal-or-better correctness, with csearch used in ≥80% of lookups.

If both pass, build the skill (about a week) and ship. If either fails, stop and publish the measured findings: AI
repos aren't more duplicated, agents already find code ~100% of the time, and what actually moves code-search
accuracy. My honest prior is that the moat is thin, and experiment 1 is the likelier one to fail.
