# Advisor C: what csearch should do next (2026-11-25)

Sources read: BRIEF.md, the accuracy REPORT.md and the prevalence REPORT.md, plus a short web search on token-savings
claims. I did not read the code or anyone else's opinion.

## The short version

Stop working on csearch as a search tool for people. Run **one** decisive test, about a week of work, to find out
whether it is worth anything as a search tool for agents. If it fails, and I think it probably will, stop. Spend the
remaining time on the one thing this project has that the competitors lack: **a careful, honest way to measure
code-search tools for agents.** Duplicate-guard is dead. Your own data killed it, and you should not revive it.

## 1. Keep improving, pivot, or stop?

**Pivot to agents only, behind a go/no-go test. Expect to stop after it.**

What the numbers say:

- **Accuracy can't be the selling point.** Claude Code (Sonnet), using its own grep and read, scored 100% top-1 on
  the held-out set. The best local result is 49%. Adding a Haiku re-ranker brings it to 86%. Anyone with a coding
  agent already has a search tool that beats csearch, so it can only win on **cost and speed**.
- **csearch looks like the others.** Semble ships the same approach: embeddings plus BM25 plus heuristics, an MCP
  server, agent installers and a public benchmark. grepai, claude-context, osgrep, mgrep and ColGrep do similar
  things. On Semble's benchmark, csearch's "improved local" setup scores in Semble's range, not clearly above it. Your
  success test is "real people choose it", and a seventh look-alike tool does not pass that.
- **The human-CLI vision is dead.** Someone typing a question into a terminal needs the first result to be right.
  Local top-1 is 49–58%, and the only way you found to fix ordering was an LLM. That breaks "offline, no AI" and adds
  about 4 s per search. Meanwhile that same person already has an agent open that answers correctly in about 6 s.
- **Only one question is still open.** Does an agent that has csearch spend noticeably fewer tokens or less time on
  real tasks, without getting worse, and does it actually pick the tool? You haven't measured this, and it is the
  only thing that would justify continuing.

## 2. Your two criteria

**Criterion 1: top-1 ≥ 90%.** This is the right bar for a human using the CLI, and the wrong bar for an agent.

- An agent can read 10 short candidates in a single tool call and pick the right one itself. **The agent is the
  re-ranker, and it's free**, because it is already running. For an agent, the number that matters is: "is the right
  code in the first ~10 results, shown compactly enough that the agent doesn't need to open many files?" Local top-30
  coverage is already 91–98% and top-5 is 75–78%, so this bar is much closer.
- Top-1 ≥ 90% without an LLM is not reachable with what you've tried. Small local re-rankers added about 0, the big
  one took over 30 s per search, and descriptions added about 8 points. Haiku gets close (86–90%), but then the tool
  needs a login, costs money per search and takes about 4 s. At that point it is a slower, weaker version of asking
  the agent.
- Recommendation: drop top-1 ≥ 90% unless you go back to the human-CLI product, which I advise against. Replace it
  with **"right answer in the top 10 ≥ 95%, in under 2,000 tokens of output."**

**Criterion 2: significantly fewer tokens than the agent searching itself.** This is the right bar, but it is
measured in the wrong place.

- The $0.10–0.13 per question was measured in *fresh* sessions, and much of that is the fixed system prompt. Inside a
  working session, the extra cost of a grep-and-read search is probably much smaller. The real saving could be modest.
- Published claims vary widely, and none are independent (all unverified):
  - grepai's own benchmark: 97% fewer input tokens and 27.5% lower cost.
  - The claude-context author's evaluation: 39% fewer tokens with the *same* accuracy (F1 0.40 vs 0.40).
  - Semble: "98% fewer", from a modeled comparison.
  - One independent blogger found that tuned grep beat an MCP code-intelligence server.

  The careful studies point to roughly 30–60% fewer tokens with no accuracy gain. The 90%+ figures are marketing.
- Two things the criterion leaves out:
  - **(a) Agents have to actually choose the tool.** Agents fall back to grep out of habit. A skill that isn't called
    saves nothing.
  - **(b) The tool must never send the agent the wrong way.** A confident wrong answer that the agent trusts costs
    more than the grep it replaced. "Very reliable" should mean "fails safely": say plainly when nothing matched well,
    and the agent falls back to grep.
- Is it reachable? Maybe 30–50% fewer search tokens inside a session. "Significantly fewer, so agents prefer it" is
  unproven for *everyone* in this space, which is exactly why the test below decides things.

## 3. The decisive tests (run in this order; stop at the first fail)

**Test A: Can the agent pick the right answer from csearch's list? (1–2 days)**

- csearch returns the top 10–15 results in a compact form: file:line, the function's first line, and 3 lines of code.
  Total under about 2,000 tokens.
- Give that list and the question to Sonnet, with no other tools allowed. Score whether it names the right function.
- Use the 59 held-out questions.
- **Pass:** at least 95% correct, at a median of 2,000 tokens or less.
- **Fail:** below 90%. If so, the local results aren't good enough for agents either. Stop.

**Test B: Is csearch better than Semble? (about 1 day)**

- Run Semble on your 59 blind held-out questions. You haven't done this yet.
- **Pass:** csearch's top-5 (or the Test A score) beats Semble by at least 5 points, or csearch is the clear winner on
  TypeScript, where Semble's own published numbers are weakest (0.735).
- **Fail:** within 5 points. If so, there's no reason for csearch to exist separately. Tell people to use Semble, or
  contribute your TypeScript parser fix to it.

**Test C: Does an agent with csearch actually save anything on real work? (4–6 days; this is the real verdict)**

- Pick 20–30 *real* tasks across 3 repos, such as bug fixes or small features. Plain "where is X" questions are not
  enough.
- Run Claude Code with the csearch skill installed and without it, 3 runs each, with the same model and settings.
- Measure: total tokens, wall time, whether the task succeeded, and whether the agent called csearch without being
  told to.
- **Pass, all three required:**
  - median total tokens at least 30% lower;
  - success rate no lower (at most 1 task worse);
  - the agent calls csearch on its own in at least 70% of tasks where searching makes sense.
- **Fail:** savings under 15%, or the agent ignores the tool. If so, stop.
- Publish the result whichever way it goes, including how you ran it.

Total: about 2 weeks. If all three pass, keep going, with "the best TypeScript code search for agents, with real
in-session measurements" as the message.

## 4. If you stop: alternative ideas

**Idea 1 (my top pick): an independent benchmark of code-search tools for agents.**

- **The pain:** every tool here publishes its own flattering number (97%, 98%, 39%, "tuned grep wins"), and the
  numbers don't agree. Agent users can't tell what actually saves tokens. Tool makers lack a neutral, end-to-end test.
- **What you already have that others don't:**
  - blind questions written without seeing the code, labeled separately and checked by a judge;
  - an agent baseline;
  - a test that the labels agree with an independent judge;
  - a test-design habit (settings fixed before scoring).
- **The product:** an open harness plus a public leaderboard that runs grep, Semble, grepai, claude-context, csearch
  and LSP-based tools inside real agent sessions (Test C, generalized). It scores tokens, time and task success.
- **Competition:** each vendor's own benchmark (Semble's, grepai's) and academic code-retrieval benchmarks (CoIR,
  CodeSearchNet). Those test retrieval on its own, not inside an agent session (my belief, partly unverified). I
  found no neutral, in-session, multi-tool leaderboard.
- **Who uses it:** tool builders, who want to be listed, and power users choosing a tool. It's a small audience, but
  a real one. And it gets "used" in the sense you care about: people cite it and submit their tools.

**Idea 2: a per-task breakdown of where an agent session's tokens went.**

- **The pain:** usage-limit and cost complaints from Claude Code and Codex users are constant and widely reported
  (I did not quantify them).
- **The product:** a tool that reads the session logs and shows which tool calls, file reads and searches used the
  tokens, plus "this session re-read the same 4 files 9 times."
- **Competition:** ccusage and similar tools already total up cost per session or day. Breaking the cost down by
  cause looks thinner (unverified).
- **Fit:** it reuses your measurement skills and needs no model.

**Idea 3: a checker for out-of-date agent instruction files.**

- **The pain:** AGENTS.md and CLAUDE.md files go stale, pointing at paths, commands and rules that no longer match
  the code, and agents follow them faithfully. I believe this is real, but I have not verified how common it is.
  This would need a prevalence study like the one you just ran for duplicates, and that study should come first.
- **Competition:** unclear. Some linting and "agent-ready" checker tools exist (unverified).

Do not pick the handoff idea: more than 10 tools already do it. Do not pick the duplicate guard either: AI-heavy repos
had *less* copy-paste, AI and human commits created copies at the same rate, and a precise warning still left a 50%
copy rate.

## 5. The single biggest risk

**The agent tools could make the whole category irrelevant.** Claude Code and Cursor control the search tools their
agents use. If Anthropic or Cursor makes built-in search cheaper, for example with "instant grep", built-in indexes
or better caching, every third-party search tool, csearch included, loses its reason to exist overnight. Idea 1, the
benchmark, survives that better than any tool, because someone still has to measure whether the built-in search is
any good. That is also why I'd rather put the owner's time into measurement than into another engine.

A second, smaller risk: the held-out labels were written by Claude, and Claude is also the 100% baseline. That may
flatter the agent baseline. The size of the gap (49% vs 100%) makes it unlikely to flip the conclusion.

## Sources (web, unverified vendor claims)
- [grepai vs grep on Claude Code](https://yoanbernabeu.github.io/grepai/blog/benchmark-grepai-vs-grep-claude-code)
- [Claude Context quantitative evaluation](https://zc277584121.github.io/ai-coding/2025/09/12/claude-context-evaluation-and-casestudy.html)
- [Benchmarked code retrieval for agents on 60 tasks (dev.to)](https://dev.to/nike-17/i-benchmarked-code-retrieval-for-ai-coding-agents-on-60-tasks-f9h)
- [LSP saves agents tokens vs grep (dev.to)](https://dev.to/daynablackwell/we-measured-it-lsp-saves-ai-agents-5-34x-tokens-vs-grep-427)
- [A/B test of an MCP server on Claude Code cost (dev.to)](https://dev.to/basilskywalk/i-ab-tested-an-mcp-server-that-cut-my-claude-code-token-cost-3egh)
