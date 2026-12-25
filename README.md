<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/assets/banner-dark.svg">
  <img alt="csearch: two real searches, a plain-English question typed and answered with the exact lines highlighted in the file" src=".github/assets/banner-light.svg" width="100%">
</picture>

[![CI](https://github.com/TommyWuBC/csearch/actions/workflows/ci.yml/badge.svg)](https://github.com/TommyWuBC/csearch/actions/workflows/ci.yml)

**csearch** finds code by what it does. Ask "where do we validate the checkout form" and you get back
`checkout.py:6-15`, the function `checkCheckoutFields`, instead of every line that mentions "checkout".

There are two ways to use it:

- **`csearch query`** runs entirely on your machine: keyword search plus a small embedding model, stored in one
  SQLite file inside the repo. No API key, no server, and a fresh search takes about 0.3 s.
- **`csearch ask`** runs the same search, then has Claude narrow it down to the five best places. It uses your
  Claude Code login and costs about 5 cents a search.

```console
$ csearch query "where do we validate the checkout form" --repo tests/fixture_repo -n 3
checkout.py:6-15
checkout.py:1-3
checkout.py:18-21

$ csearch ask "where do we split identifiers like checkCheckoutFields into words for the keyword index"
src/csearch/core/index/lexical.py:90-102
src/csearch/core/index/lexical.py:67-87
src/csearch/core/index/lexical.py:112-115
```

## How well it works

The benchmark uses real developer questions, not ones written for the test. Each question comes from a GitHub
issue or discussion where a maintainer answered by linking the code. The asker's whole message is the query, and
the function the maintainer linked is the expected answer.

The latest test set had 73 questions from 36 repositories that no part of csearch had been tuned on. The
benchmark was fixed in advance, and each answer was judged blind, without knowing which system gave it. An answer
next to the right one, such as the class around it or a function that calls it, counts as wrong.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/assets/results-dark.svg">
  <img alt="csearch ask vs Claude Code with grep: right code in the top five 86% vs 84%, ranked first 62% vs 56%, median time 9 s vs 8 s, cost per search $0.048 vs $0.109" src=".github/assets/results-light.svg" width="100%">
</picture>

<details>
<summary>The same numbers as a table</summary>

| | Right code in the top five | Right code first | Median time | Cost per search |
|---|---|---|---|---|
| `csearch ask` | **63 of 73 (86%)** | 45 (62%) | 9.0 s | $0.048 |
| Claude Code searching with grep (Sonnet) | 61 of 73 (84%) | 41 (56%) | 8 s | $0.109 |

</details>

- `ask` is at least as accurate as letting Claude Code grep through the repo itself, at less than half the cost.
  The 2-point lead is within noise.
- The 9.0 s median was measured before search start-up got faster. Search itself now takes about 0.2 s instead of
  2 s, so expect `ask` to answer in about 7 s.
- An earlier version of `ask`, without the search agent described below, scored 84% on an earlier unseen set of
  131 questions; Sonnet grep scored 85%.
- The project target is 90%, and `ask` doesn't reach it yet. Of its 10 misses, 5 have a debatable expected
  answer, 3 returned the code directly around the right function, and 2 are real misses.

Plain `csearch query` is weaker on these long, conversational questions. Its top five contain the linked
function on about half of them (77 of 148, scored automatically). Its wider candidate list contains it on 84% (124 of
148), which is why `ask` exists. On short, direct queries, the offline quality gate in
[`evals/REPORT_G1.md`](evals/REPORT_G1.md) has hybrid search finding the right code in the top five on 62% of 52
labeled queries over Flask and Requests, against 19% for ripgrep.

Every number above comes from the research log. [`experiments/RESEARCH_RECORD.md`](experiments/RESEARCH_RECORD.md)
has the plain-language history, and `experiments/2026-11-research/LOG.md` has the full detail, including the rules
for each test, written before it ran.

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/assets/how-dark.svg">
  <img alt="How csearch answers a question: query runs a keyword index and a vector index on your machine and fuses them into the top 5; ask adds Claude, where Haiku picks 5 of the top 100 and Sonnet orders them while a Claude Code agent searches the repo, and a vote puts places both found first" src=".github/assets/how-light.svg" width="100%">
</picture>

**Search (`query`, fully local).** Every Python, TypeScript and JavaScript file is split into functions, classes,
methods and a module header. Each piece is indexed twice: once for keywords (SQLite FTS5 with BM25, over the path,
name, docstring and every code word with its camelCase and snake_case parts) and once as an embedding. The two
rankings are merged by rank rather than score, because BM25 scores and cosine distances are on unrelated scales.
Tests, examples, docs and generated code are down-weighted, so the real implementation comes first.

**Ask (`ask`, uses Claude).** Two things run at the same time:

- csearch takes the top 100 candidates from its own search. Claude Haiku picks the five most likely, and Claude
  Sonnet puts them in order.
- A small Claude Code agent searches the repo itself with read-only tools. It runs with a short system prompt and
  no user settings or plugins, and is stopped after 30 seconds.

The two lists are merged by vote: places both found come first. If Claude is unavailable, or the agent fails,
`ask` falls back to whatever part still works, down to the plain search results.

| Stage | What happens | Where |
|---|---|---|
| Walk | Supported suffixes only (`.py .ts .tsx .js .jsx`). Honors `.gitignore`; always skips `node_modules/`, `dist/`, `build/`, `coverage/`, `.venv/`, lockfiles and `*.min.js`. | `core/walk.py` |
| Chunk | Python via the stdlib `ast`; TS/TSX/JS via tree-sitter, on byte boundaries so definitions sharing a line stay separate. Long definitions are split at 1,500 tokens with overlap. | `core/chunker/` |
| Index | SHA-256 per file; unchanged files are skipped, changed files are re-chunked and re-embedded, deleted files are removed. The embedding model is recorded, and a mismatched query is refused. | `core/engine.py`, `core/index/store.py` |
| Embed | `ibm-granite/granite-embedding-small-english-r2` (47M parameters, 384 dimensions, revision pinned). A single short query runs on NumPy straight from the cached weights after a SHA-256 check, so a new process doesn't start PyTorch. | `core/index/embedder.py` |
| Fuse | Reciprocal rank fusion (k = 60), then a path prior: tests, examples, docs and generated code ×0.3, re-export files ×0.6. | `core/search/fuse.py` |
| Ask | Candidate pick and order, the search agent, and the vote. Lives outside `core/`, which never calls a model. | `ask.py` |

### Built with

| Part | Tool |
|---|---|
| Language and packaging | Python 3.11+, [uv](https://docs.astral.sh/uv/) |
| Parsing | Python's `ast`; [tree-sitter](https://tree-sitter.github.io/) for TypeScript and JavaScript |
| Keyword index | SQLite [FTS5](https://www.sqlite.org/fts5.html) (BM25) |
| Vector index | [sqlite-vec](https://github.com/asg017/sqlite-vec), in the same SQLite file |
| Embeddings | [IBM Granite Embedding Small English R2](https://huggingface.co/ibm-granite/granite-embedding-small-english-r2), run locally (Apache 2.0) |
| CLI and output | [Typer](https://typer.tiangolo.com/), [pydantic](https://docs.pydantic.dev/) for the JSON schema |
| `ask` only | [Claude Code](https://docs.claude.com/en/docs/claude-code) CLI: Claude Haiku and Sonnet |

## Run it

The project uses [uv](https://docs.astral.sh/uv/) and Python 3.11+.

```bash
git clone https://github.com/TommyWuBC/csearch && cd csearch
uv sync --locked --dev

uv run csearch index  --repo /path/to/your/repo   # first run downloads the embedding model
uv run csearch query  "where do we retry failed uploads" --repo /path/to/your/repo
uv run csearch ask    "why does the upload retry three times and then stop?" --repo /path/to/your/repo
```

After the first download, `index` and `query` work offline. `ask` needs the `claude` CLI (Claude Code), logged
in. `--repo` defaults to the git root of the current directory. Pass `ask` the whole question; the
extra context helps.

| Command | Flags | Does |
|---|---|---|
| `csearch index` | `--repo PATH`, `--force`, `-v` | Build or incrementally update `.csearch/csearch.db` |
| `csearch query TEXT` | `--repo PATH`, `-n N` (default 5), `--json`, `-v` | Local hybrid search; prints one `file:start-end` per line |
| `csearch ask TEXT` | `--repo PATH`, `-n N` (1–5), `--json`, `-v` | Search plus Claude, as described above |
| `csearch status` | `--repo PATH`, `--json` | File and chunk counts, model, index time, stale files |
| `csearch doctor` | `--json` | Checks Python, sqlite-vec, the model cache and the current repo's index |

Exit codes: `0` success, `1` usage or config error, `2` no index found, `4` the index was built with a different
embedding model. Logs go to stderr, so `--json` output stays parseable. `-v` on `ask` logs each step's time and
cost.

### JSON output

`--json` returns the versioned contract in `core/schema.py` (abridged):

```json
{
  "schema_version": "1.0",
  "query": "where do we validate the checkout form",
  "results": [
    {
      "rank": 1,
      "file_path": "checkout.py",
      "start_line": 6,
      "end_line": 15,
      "kind": "function",
      "symbol": "checkCheckoutFields",
      "matched_via": ["vector", "lexical"],
      "explanation": "Matched by matching identifiers or documentation terms and semantic similarity.",
      "open": { "vscode": "code -g <repo>/checkout.py:6" }
    }
  ],
  "no_confident_match": false
}
```

`ask` uses the same schema. Its results are tagged `ai_pick` or `ai_agent` in `matched_via`.

## Development

```bash
uv run pytest                              # fast suite, deterministic fake embedder
CSEARCH_RUN_SLOW=1 uv run pytest -m slow   # loads the real local model
uv run ruff check .
uv run python evals/run_eval.py            # offline retrieval report
```

```text
src/csearch/
  cli/main.py      Typer commands: index, query, ask, status, doctor
  ask.py           Claude-assisted pick, search agent and vote (outside core/)
  core/            the engine: never prints, never calls a model
    walk.py        file discovery and filters
    chunker/       Python (ast) and TS/TSX/JS (tree-sitter) chunkers
    index/         SQLite store (FTS5 + sqlite-vec), embedder, keyword leg
    search/        retrieval, rank fusion, explanations
    engine.py      index / status / query facade
    schema.py      JSON contract, v1.0
evals/             labeled queries, eval and performance harnesses, reports
experiments/       research code and logs behind the numbers above
scripts/readme/    regenerates the animated images on this page
tests/             unit and CLI tests, fixture repos, golden schema JSON
```

`AGENTS.md`, `HANDOFF.md`, `DEVLOG.md` and `TICKETS.md` are the working files for the coding agents that build this
project; [`WIKI.md`](WIKI.md) walks through every component.

## Limitations

- Python, TypeScript, TSX, JavaScript and JSX only. A file the parser can't read is indexed empty, with a warning.
- `ask` sends your question, code excerpts from up to 100 candidates, and whatever files its agent opens to Claude
  through your `claude` CLI. `index` and `query` never leave your machine.
- Indexing a very large repo the first time is slow and memory-hungry. Next.js took about 20 minutes and peaked
  at 11.5 GB. After that, re-indexing only touches changed files.
- `.gitignore` support is basic: root file only, no `!` patterns.
- The `related` field and `--no-graph` flag are placeholders for a code-graph layer that isn't built yet.

## License

[MIT](LICENSE)
