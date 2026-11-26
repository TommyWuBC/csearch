# Brief: answer key for the held-out search questions (delegated 2026-11-25)

60 questions were written blind (from user docs / README only, no code) for 4 repos:
`.work/heldout/questions.json` (umami, httpie, fastify, apptrack; each has `query`, `intent`, `plain_words`).

**Task.** For each question, find the implementation function(s) that answer it, using grep/read only (no
semantic search, don't run csearch, don't look at search results), so the key is independent of the engine.

- Repos (read-only): umami → `/Users/bwu/Repositories/umami-software-umami`, httpie → `/Users/bwu/Repositories/httpie-cli`,
  fastify → `/Users/bwu/Repositories/fastify-fastify`, apptrack → `/Users/bwu/Repositories/apptrack` (private, local only).
- Target = function / method / class / component / route handler in implementation code (not tests, docs, config,
  generated files, type-only declarations, CSS). Primary first, ≤2 more only if equally valid.
- Span = first line of the definition (incl. decorators / `export`) to its last line. Paths relative to repo root.
- Drop questions with no reasonable implementation; record why.
- Tag `vocab_gap` only if the question's key content words (incl. plural/-ing/-ed variants) appear nowhere in the
  primary target's name or body; check with grep and record the words.

**Output.** `.work/suites/heldout/<project>.yaml`, written as each project is finished, JSON shaped:
`{"suite": "umami", "repo": "<abs path>", "commit": "<sha>", "queries": [{"id", "query", "expected": [{"file",
"start_line", "end_line"}], "tags": ["umami", "vocab_gap"?]}]}`; notes in `.work/heldout/label_notes.md`
(the original run writes notes to the scratchpad `heldout/label_notes.md`; copy them over).
