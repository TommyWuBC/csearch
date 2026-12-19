# Hand labels: what evidence would each holdout miss have needed?

Claude Code, 2026-11-29. A fixed random sample of holdout misses for the Sonnet-finalist pipeline (H5):
- Drawn by `sample_misses.py n=24`, in sha1(id) order within each outcome, proportional to outcome counts.
- 21 of the 24 were read; the display cut off the last 3 order misses.
- One labeller (Claude), who read the request, the real diff and the finalist's first choice. The labels are
  judgements, not measurements.

Categories (from Codex's review):
- **A, more of the same function.** The answer's relevant code sits below what the pick saw, and the full function
  would reveal it.
- **B, another location.** Finding the answer needs a further search: an exhaustive lookup of an identifier, or
  the other side of a frontend/backend split.
- **C, judgement.** The evidence was visible, and the choice was wrong.
- **D, not in the request.** The request is too vague, the labelled edit is incidental, or there are several
  defensible places.

| Question | Outcome | Label | Why |
|---|---|---|---|
| wagtail-0fa3e22f13 "Render page metadata in the checks panel" | pool | B | The answer is a TS controller; the finalist stayed on the Python side panel |
| vitest-c119be0162 "correct return value in `toMatchAriaSnapshot`" | pool | B | The fix is in a 95-line `.d.ts` interface; an identifier grep finds it, the ranker did not |
| playwright-858526b31d "add --update-snapshots=missing that passes tests" | pool | D | The only labelled edit is an incidental UI default |
| streamlit-5001ad9845 "AI-assisted Python test coverage improvements" | pool | D | Vague; `# pragma: no cover` edits |
| streamlit-93e4420a2e "AI-assisted flaky E2E test fixes" | pool | D | Vague |
| streamlit-d3beab1546 "AI-assisted flaky E2E test fixes" | pool | D | Vague |
| nuxt-2cb5a37063 "only add the diagnostics dev reporter in the browser" | select | D | Labelled edit is a test config; the finalist's choice looks like the real place |
| vitest-80aa13dd6d "run tests that import a deleted file" | select | A | Import-walking code is mid-method; the finalist chose the same file's class |
| ansible-e9e67d2b82 "restore failed_when support for missing src file" | select | D | Stripped prefix "template:" was the deciding word; copy vs template is ambiguous without it |
| playwright-8db8731cc5 "re-apply touch emulation after screenshot beyond viewport" | select | A | `captureBeyondViewport` sits at line ~18 of the Chromium method |
| nuxt-e864f3f0aa "reject cross-site requests to the dev server" | select | A | The existing check is mid-body of one of several dev servers |
| vitest-67ef7a19bd "bind stdio's early in case overriden" | select | A | `flush(process.stdout)` is at the end of `flushStdio` |
| nuxt-a493692606 "respect `sensitive` when matching server route rules" | select | D | Real logic is new code; the labelled edit is the wiring site in a 153-line function |
| playwright-6e8015ac68 "use ToolbarButton for Show all and the console badge" | select | A | "Show all" markup is deep in `ActionList`; the finalist chose a callback inside it |
| wagtail-f43d5d8a79 "Fix Page import in admin/userbar.py" | select | A | The `Page` use is ~60 lines into `get_context_data` |
| playwright-bc5a72bbe2 "validate device names and preserve device descriptors" | select | A | Device handling is ~30 lines into the MCP config; the CLI validator is a decoy |
| vitest-3c967a7b75 "avoid leaking the context expect" | select | C | `JestExtend` is 5 lines, fully visible; needs knowing that `chai.use` is permanent |
| playwright-b79c59928e "pass custom headers to route.fulfill when mocking response" | select | C | Chose the API (which already takes headers) over the tool that omits them |
| nuxt-0bd4c54ac7 "improve types for nitro v2 server code in legacy mode" | select | D | Vague; a giant orchestration function |
| wagtail-775873a29a "Add filtering to the API token admin list view" | order | D | Viewset vs index view: both defensible |
| playwright-0116d08ff0 "fall back for filenames in unsuitable workspaces" | order | C | Answer at rank 2, with visible code |

**Tally (21):** A 7, B 2, C 3, D 9.
- **Pool misses (6):** D 4, B 2. This is why the nearby and history checks found almost nothing for them: most
  are unanswerable.
- **Selection misses (13):** A 7 (54%), D 4, C 2. This matches the hidden-evidence dose-response in
  `diagnose.py`.
- **Order misses (2):** D 1, C 1.

**Rough extrapolation to all 104 holdout misses (wide uncertainty: 21 labels, one labeller):**
- About 45 (15% of the holdout) are D, so a strict ceiling is near 85%.
- About 30 (10%) are A: the target of better excerpts.
- About 15 are C, and about 10 are B.

**Benchmark note.**
- For 130 of 303 holdout requests, the mining rules stripped a conventional-commit scope ("fix(mcp):",
  "template:").
- In 93 of those, the scope names part of the answer's path or name. Those 93 score lower: 61% right first vs 66%.
- Stripping is the conservative choice, because the author wrote the scope knowing the location. It makes the
  benchmark harder than a user who names the component.
- Reproduce: count `raw_subject` prefixes in `.work/bench/holdout.jsonl` (LOG.md, 2026-11-29).
