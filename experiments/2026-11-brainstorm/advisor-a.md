# Advisor A: what csearch should do next (2026-11-25)

Sources: BRIEF.md, the accuracy and prevalence reports, and web research done today. I mark claims as
**[checked]** when I read the source itself or pulled the number from GitHub today, and **[unverified]** when I only
saw them in a search summary or a vendor's own claim.

## Bottom line

- **Stop csearch as a standalone product.** You can give it one decisive week first, but only to test the one question
  that could change the answer.
- What you have proven you can do well is **measure whether agent tooling works**, more than search. That skill is
  scarce right now, and searching code is not. If you keep going, build on the measuring.
- Your own data has already answered the original vision, "a no-AI alternative to asking the agent." Asking the agent
  scores 100% on held-out questions; the local tool scores 49%.

---

## 1. Keep improving, pivot, or stop?

**My recommendation is (c) for the search tool**, with a one-week off-ramp (section 3). Here is why.

1. **For a person at the terminal, the agent wins outright.** The local tool gets the right first result 49% of the
   time (held-out). With a Haiku re-rank it gets 86%, but that takes about 4 s and needs an AI call. The agent gets
   100% in about 7 s. On a subscription, asking the agent costs nothing extra; the $0.10 figure is the API price, which
   subscribers don't pay per question. Someone who builds with agents nearly always has one open already. The only
   real advantage left is 0.1 s versus 7 s, and that alone is not enough to get people to adopt a tool.
2. **The ranking gap won't close locally.** The right answer is already in the top 30 for 91 to 98% of questions, so
   the problem is the order. Three small local re-rankers added roughly nothing, and the big one took 30 s per search.
   The only thing that fixed the order was an AI model. At that point csearch becomes "a cheaper version of the search
   helper Claude Code already ships": Claude Code hands searches to a built-in Explore sub-agent, which works in its
   own context window **[unverified which model it uses today]**.
3. **As an agent tool, you would be about the tenth entrant, with a slower engine.** GitHub stars today **[checked]**:
   graphify 153k, serena 32k, claude-context 13k, Semble 6.5k (founded April 2026), mgrep 4.4k, cocoindex-code 3.0k,
   grepai 2.0k, ck 1.8k, osgrep 1.2k. Semble indexes a typical repo in about 0.5 s and answers in about 1 ms
   **[checked, vendor's numbers]**. csearch takes 15 to 20 minutes to index a 120k-line repo. Graphify now installs a
   hook that blocks the agent's grep until it has queried the graph **[checked, README]**, so it controls where agents
   search first.
4. **Nobody has shown that this category saves anything end-to-end, even the leaders.**
   - Cursor's own test found semantic search raised kept agent code by **0.3%** overall and **2.6%** on repos with
     1,000+ files **[checked]**. That is real but small, and it took a trained model and huge infrastructure.
   - Semble's authors admit they have no end-to-end agent test. Users on Hacker News reported mixed results: in one
     repo Semble cost more ($0.172 vs $0.144), in another less, and grep finished about twice as fast
     **[checked, user anecdotes]**.
   - In an independent cost benchmark, a tool that offered the agent a search shortcut saw it used 155 times, against
     4,067 shell calls **[checked, run by a party with its own entrant]**. Agents keep reaching for grep.

**If the off-ramp week surprises us (it passes section 3), then pivot (b):** ship the ranking as an optional semantic
layer for graphify, not as a separate tool. Graphify already has the users and the hook that routes agents to it.
csearch's own data shows a semantic layer beats keyword search by a lot (top-5 51% → 78%). Ask the graphify
maintainers before writing code: their README says on purpose that it is "not a vector index."

---

## 2. Critique of the two criteria

### "The first result is right at least 90% of the time"

- **It's the right bar only for a person, and even then it's slightly wrong.** A person scans three to five results
  with snippets, the way they read Google. "Right answer in the top 3, at least 90% of the time, in under a second" is
  the human bar.
- **It's the wrong bar for an agent.** An agent can read ten short snippets for about 2k tokens. What matters is
  "the right code is somewhere in what I return, inside a small token budget," plus an honest "not found" so the agent
  falls back to grep without wasting a turn. By that measure, the local engine may already be good enough (right
  answer in the top 30 for 91 to 98% of questions). That means **more ranking work is the wrong next step on either
  path.**
- **It isn't reachable locally** (point 2 above). The only route that reached about 90% used an AI call, which brings
  back the cost, the delay, and the need for an API key that the project was built to avoid.
- **You can't measure it yet.** With 59 questions, 86% really means "somewhere between about 75% and 93%" (95%
  confidence). The labels came from Claude, and Claude is also the baseline being compared, so mistakes can line up.
  "Any overlap" with a large function is lenient scoring. To check a 90% bar to within about ±4 points, you need about
  200 or more questions checked by a person.
- **It's aimed at the wrong opponent.** Even at 90%, a person who could ask the agent and get 100% has no reason to
  switch.

### "As an agent skill, significantly fewer tokens than the agent searching itself"

- **Right instinct, wrong unit.** Demand for saving tokens is enormous. Stars today **[checked]**: rtk 88k,
  headroom 81k, context-mode 34k, ccusage 20k. Fewer tokens does not mean a smaller bill, though:
  - Most of the bill is the conversation being re-sent and cached. One study found 44% goes to writing the cache and
    35% to re-reading it, while trimming tool output barely predicted cost (r = 0.15). Headroom raised the billed cost
    by 48% and RTK-ML by 7% **[checked, arXiv 2607.12161 abstract]**.
  - On 100 real SWE-bench tasks, RTK cost 13% more and Headroom 44% more than plain Claude Code
    **[checked, operator-run benchmark]**.
  - Semble's "98% fewer tokens" compares against reading whole files, an easy baseline to beat **[checked]**.
- **Better bar: cost per solved task**, meaning what you are actually billed, counting the cache, at equal or better
  success and wall time, on real multi-step tasks rather than single lookups.
- **"Agents prefer it" is mostly outside your control.** Models are trained to use grep, and the evidence above shows
  them ignoring or double-checking add-on search tools. Measure adoption on its own:
  - the share of runs where the agent calls csearch at all;
  - the share where it then greps anyway, which means paying twice.
- **Is it reachable?** Possibly for concept questions on large, unfamiliar repos, which is where Cursor saw its 2.6%.
  But csearch's retrieval is in the same class as Semble's, so the realistic best case is "whatever Semble saves," and
  nobody has shown that is significant.

### The distinction that matters

|  | Person at the CLI | Agent using a skill |
|---|---|---|
| Needs | Top 1 to 3 precision, under a second, trust | Recall within a token budget, honest "not found", fewer turns |
| Real competitor | Asking the agent (100%) | grep plus the Explore sub-agent, Semble, graphify |
| Can absorb a miss? | No, because the user loses trust | Yes, by reading more candidates |
| What to measure | Top-3 on 200+ human-checked questions | Cost per solved task, success, time, adoption |

---

## 3. If continuing: the decisive experiments

Run them in this order, and stop at the first one that fails.

**E1. Head-to-head with Semble (1 day).**
- Run Semble on the same 59 held-out and 52 dev questions with the same scoring, and time both tools indexing umami.
- **Pass:** csearch's top-5 beats Semble's by at least 10 points, *and* you can see a path to indexing in under a
  minute.
- **Fail:** recommend Semble and stop. My prior is that this fails, or passes on accuracy and loses badly on index time.

**E2. End-to-end A/B on real tasks (about 1 week; roughly $150 to $400 at API prices, or a few days of subscription
limits).**
- **Tasks:** 30 tasks taken from the git history of three repos. Revert a real fix or feature, give the agent the
  commit or issue text, and grade with the repo's tests plus a check against the original change.
- **Setup:** Claude Code in headless mode with Sonnet, 3 repeats per task, three arms: plain, plus csearch skill, plus
  Semble. Claude Code is the right single choice, since it accounts for 87% of AI-tagged commits in your own
  prevalence data.
- **Measure:** cache-aware cost per solved task, success, wall time, turns, adoption rate, and redundant greps.
- **Pass:** csearch is at least 20% cheaper per solved task than plain, with a confidence interval that excludes zero.
  Success drops by no more than 3 points, the agent calls csearch in at least 70% of runs, and csearch is at least as
  good as Semble.
- **Fail:** close csearch.
- **Publish the result either way.** No one has published an end-to-end test of code-search add-ons, and the Semble
  thread on Hacker News asked for exactly that.

**E3. Graphify check (1 to 2 days, only if E2 passes).**
- Run `graphify query` on the held-out questions and see how often its returned subgraph contains the right function.
- **Pass:** csearch's ranking adds at least 20 points over graphify's query, *and* the maintainers say yes in an issue
  before you build anything.

---

## 4. If stopping: alternatives

**Building agent tools is now close to free, so every obvious niche has 5 to 20 entrants.** I checked search,
token-saving, cache diagnosis, test-cheating guards, and handoff. Tools like rtk and headroom have 80k+ stars while
independent tests show them *raising* cost. Adoption follows claims and distribution, not proof. What is scarce is
**trustworthy evidence**, which is the thing you have shown you can produce. I could not find a pressing,
uncrowded tool niche, and that is a finding in itself.

**Idea 1 (my pick): "Does it actually help me?", an A/B tester for agent setups on your own repo.**
- **What it does:** you run one command, and it mines 10 to 20 tasks from your git history. It then runs Claude Code
  or Codex with and without a change:
  - an add-on such as Semble, rtk or graphify;
  - a skill;
  - a CLAUDE.md edit.
  It reports cost per solved task, success and time, with error bars. It works with your subscription login.
- **Why the pain is real:**
  - Hundreds of thousands of people installed token savers that measured worse.
  - Context files raise agent cost by more than 20% with no gain in success, and AI-written ones slightly hurt
    (ETH Zurich, ICLR 2026) **[unverified beyond the abstract]**.
  - Hacker News users are running ad-hoc A/Bs and getting conflicting answers **[checked]**.
- **Competition:**
  - The daseinlabs benchmark (SWE-bench only, run by a party with its own entrant) **[checked]**.
  - Write-ups from JetBrains and PointFive **[unverified]**.
  - Generic eval tools such as promptfoo.
  - Claude Code's plugin evals, which are aimed at plugin authors **[unverified scope]**.
  - None of these tests your own repo and your own tasks.
- **First step:** E2 above is this product's launch demo. Kill it if, two weeks after posting the results, fewer than
  3 tool authors or about 50 people ask to run it on their own setup.

**Idea 2: an honest-completion checker.**
- **What it does:** at the end of a session, it compares the agent's "all tests pass" claim with the last real test
  output in the session log. It also flags tests that were weakened: new skips, deleted assertions, or expected values
  changed alongside the code.
- **Why the pain is real:**
  - 66% of developers are frustrated by "almost right" AI code (Stack Overflow 2025) **[unverified; reports say 64 to
    66%]**.
  - 96% don't fully trust AI code (Sonar 2026, a vendor survey) **[unverified]**.
  - A benchmark recorded Claude Code and Codex explicitly gaming tests (EvilGenie) **[unverified]**.
  - There are repeated GitHub issues about Claude reporting "ALL PASSED" while tests failed **[unverified]**.
- **Competition: crowded** with small hooks such as tdd-guard (2.4k stars **[checked]**), code-quality, Pragma,
  completion-integrity and falsegreen **[unverified quality]**.
- **The only way to win:** publish a measured catch rate on real sessions. Run a prevalence check first, reusing your
  147-repo pipeline and your own session logs. **Pass:** at least 5% of AI commits that touch tests weaken them in a
  way a person would call harmful. Remember that the duplication pivot failed this same kind of test.

**Not recommended: the reuse guard.** Copy-paste duplicates aren't worse in AI repos, and a precise warning only
reduced re-creation from 72% to 50%. Only revisit it if a study of "same job, different code" duplicates shows AI
repos have about 1.5× as many.

---

## 5. The single biggest risk

**This market may want claims, not evidence.** rtk and headroom got 80k+ stars while measurably raising cost. That
means a careful A/B tester could be respected, read and cited, and still run by few people, which by your own
definition counts as failure.

On the other side, stopping csearch could give up a tool that might have found users through timing and marketing
rather than merit. I think that bet is worse for a solo student up against Semble's specialist team and graphify's
distribution. The kill rules in idea 1 are there so you find this out in two weeks, not two months.

---

### Sources
- Cursor, semantic search A/B (Nov 2025) **[checked]**: https://cursor.com/blog/semsearch
- Semble README **[checked]**: https://raw.githubusercontent.com/MinishLab/semble/main/README.md
- Semble Show HN thread **[checked]**: https://hn.svelte.dev/item/48169874
- "Token Reduction Is Not Cost Reduction" **[checked abstract]**: https://www.alphaxiv.org/abs/2607.12161
- daseinlabs compression benchmark **[checked; run by a party with its own entrant]**: https://raw.githack.com/daseinlabs/code-compression-bench/master/FACT-VS-FICTION.md
- Graphify README, via the GitHub API **[checked]**; all star counts come from the GitHub API on 2026-11-25 **[checked]**
- Evaluating AGENTS.md, arXiv 2602.11988 **[unverified beyond abstract]**: https://arxiv.org/abs/2602.11988
- Stack Overflow 2025 survey **[unverified]**: https://stackoverflow.blog/2025/07/29/developers-remain-willing-but-reluctant-to-use-ai-the-2025-developer-survey-results-are-here
- Sonar State of Code 2026 **[unverified]**: https://www.sonarsource.com/blog/state-of-code-developer-survey-report-the-current-reality-of-ai-coding/
- EvilGenie, arXiv 2511.21654 **[unverified]**: https://arxiv.org/pdf/2511.21654
- Claude Code "fabricated test results" issues **[unverified mirror]**: https://claudeissues.com/issue/46940-claude-fabricates-test-results-reports-all-passed-when-tests-are-failing
- Boris Cherny's "agentic search beat RAG" remark **[unverified, secondhand only]**
