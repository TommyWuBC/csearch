<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/assets/banner-dark.svg">
  <img alt="csearch — natural-language search for local codebases" src=".github/assets/banner-light.svg" width="100%">
</picture>

**csearch** is a local, natural-language search tool for code. You ask
"where do we validate the checkout form" and it answers with a file and a line range,
not a wall of grep hits.

It chunks Python and TypeScript/JavaScript into functions, classes and methods, indexes
each chunk twice (once for keywords with BM25, once as an embedding), and merges the two
rankings with reciprocal rank fusion. Everything lives in one SQLite file under
`.csearch/` inside the repo you index. No server and no API key; the default embedding
model runs locally.

```console
$ csearch query "checkout form" --repo tests/fixture_repo -n 1
checkout.py:6-15
```

That span is `checkCheckoutFields`, found through its split identifier
(`check checkout fields`), its docstring and its comments.

## Why hybrid

Code search fails in two opposite ways.

- **Keywords miss synonyms.** One of the eval queries is "decide whether a feature switch
  is enabled"; the answer is `coerce_boolean_flag`. Embeddings are supposed to bridge
  that vocabulary gap.
- **Embeddings blur exact names.** Ask for a specific function by name and a pure vector
  search may hand you three things that are merely *about* the same topic. BM25 over split identifiers,
  docstrings and comments is sharp exactly where embeddings are soft.

csearch runs both and fuses by **rank**, not score. BM25 scores and cosine distances are on
unrelated scales, so adding them is meaningless. Reciprocal rank fusion
(`score = Σ 1 / (60 + rank)` over both lists) only asks whether a chunk ranked near the
top of either list, and rewards chunks that rank well in both. Scores are then normalized
to the best hit, and a raw-score floor decides when to print `No confident match.`
instead of pretending.

That's the design argument. Whether it wins on real repositories is not settled yet;
see [evals](#evals) below, which are honest about that.

## How it works

```mermaid
flowchart LR
    W["walk<br/>.gitignore + vendor filters"] --> C["chunk<br/>ast / tree-sitter"]
    C --> L["FTS5 table<br/>path, name and every code word"]
    C --> E["embed<br/>granite-embedding-small-english-r2"]
    E --> V["sqlite-vec table"]
    Q(["query"]) --> BM["BM25 top 40"]
    Q --> VS["vector top 40"]
    L --> BM
    V --> VS
    BM --> F["reciprocal rank fusion<br/>k = 60, path prior"]
    VS --> F
    F --> X["explain + JSON schema v1.0"]
```

| Stage | What actually happens | Where |
|---|---|---|
| Walk | Supported suffixes only (`.py .ts .tsx .js .jsx`). Honors `.gitignore`; always skips `node_modules/`, `dist/`, `build/`, `coverage/`, `.venv/`, lockfiles and `*.min.js`. | `core/walk.py` |
| Chunk | Python via the stdlib `ast`; TS/TSX/JS via tree-sitter. One module chunk per file plus one chunk per function, class and method. Long definitions are split at 1,500 tokens with 150 tokens of overlap. | `core/chunker/` |
| Index | SHA-256 per file; unchanged files are skipped, changed files have their chunk, FTS and vector rows replaced, deleted files are removed. The embedding model name and dimension are recorded, and a mismatched query is refused. | `core/engine.py`, `core/index/store.py` |
| Lexical | One FTS5 column per chunk holding its path, name, docstring and every code word with its counts: whole compound words plus their camelCase / snake_case parts, lowercased and lightly stemmed. Queries go through the same tokenizer, drop stopwords and question filler, and are OR-joined so filler words don't zero out results. | `core/index/lexical.py` |
| Dense | `ibm-granite/granite-embedding-small-english-r2` (47M parameters, 384 dimensions, revision pinned). SentenceTransformers batches index inputs by length. Short queries can use the same cached weights through NumPy. | `core/index/embedder.py` |
| Fuse | RRF over the top 40 from each leg, then a path prior: tests, examples, docs and generated code ×0.3, `__init__.py` / `index.ts` / `.d.ts` re-export files ×0.6. | `core/search/fuse.py` |
| Explain | Deterministic, not generated: "Matched by matching identifiers or documentation terms and semantic similarity." | `core/search/explain.py` |

`core/` is headless: it never prints, reads argv or assumes a working directory. The CLI is
a thin Typer layer on top, so the same engine can back an editor extension or an agent
tool later.

## Run it

The project uses [uv](https://docs.astral.sh/uv/) and Python 3.11+ (pinned in
`.python-version`).

```bash
uv sync --locked --dev

uv run csearch index  --repo tests/fixture_repo -v
uv run csearch status --repo tests/fixture_repo
uv run csearch query "where do we validate the checkout form" --repo tests/fixture_repo
uv run csearch doctor
```

The first `index` downloads the embedding model from Hugging Face. After that, `index` and
`query` work offline. The optional `ask` command uses Claude. The default for `--repo` is
the git root of the current directory.

After upgrading, run `csearch index` once to refresh existing JS, JSX, TS and TSX files. Search
now indexes the individual definitions on a shared line. Unchanged Python files stay cached.
SQLite retains freed space for future writes. If a large bundled file inflated an old database,
`csearch index --force` builds a compact replacement and re-embeds the entire repository.

Each new CLI process can search without starting PyTorch. For a short question, csearch
verifies the cached Granite tokenizer and weights by SHA-256, then runs the encoder on the
CPU with NumPy and SciPy. This uses the existing index and needs no new model download.
Inputs above 4,096 characters or 512 tokens, unrecognized snapshots, missing acceleration
libraries and already loaded models use the standard SentenceTransformers path.
Small floating-point differences can affect near ties. To compare full CLI responses with
the loaded reference on the labeled repositories, run
`uv run python experiments/2026-12-lookup/cold_query.py`.

### Commands

| Command | Flags | Does |
|---|---|---|
| `csearch index` | `--repo PATH`, `--force` (re-embed everything), `--embedder local`, `-v` / `-vv` | Build or incrementally update `.csearch/csearch.db` |
| `csearch query TEXT` | `--repo PATH`, `-n N` (default 5), `--json`, `--embedder local`, `-v` | Hybrid search; prints one `file:start-end` per line |
| `csearch ask TEXT` | `--repo PATH`, `-n N` (1–5, default 5), `--json`, `--embedder local`, `-v` | Opt-in: Claude picks and orders the best of `query`'s top 100 (needs the `claude` CLI; falls back to plain `query` results without it) |
| `csearch status` | `--repo PATH`, `--json` | File and chunk counts, model, `indexed_at`, stale-file count |
| `csearch doctor` | `--json` | Checks Python version, sqlite-vec, the model cache and the current repo's index |

`--embedder` also accepts an `api:NAME` spec, which currently raises "not implemented".
`query` also accepts `--no-graph`, which is reserved and does nothing yet.

Exit codes are meant for scripts: `0` success, `1` usage/config error (and `doctor` failures),
`2` no index found, `4` the index was built with a different embedder. Logs and stale-index
warnings go to stderr, so `--json` stdout stays parseable.

### JSON output

The default output is deliberately tiny. `--json` returns the full, versioned contract
defined in `core/schema.py` (abridged):

```json
{
  "schema_version": "1.0",
  "query": "where do we validate the checkout form",
  "index_meta": { "embedding_model": "ibm-granite/granite-embedding-small-english-r2", "stale_files": 0, "...": "..." },
  "results": [
    {
      "rank": 1,
      "file_path": "checkout.py",
      "start_line": 6,
      "end_line": 15,
      "kind": "function",
      "symbol": "checkCheckoutFields",
      "language": "python",
      "score": 1.0,
      "matched_via": ["vector", "lexical"],
      "explanation": "Matched by matching identifiers or documentation terms and semantic similarity.",
      "snippet": "def checkCheckoutFields(...)...",
      "open": { "vscode": "code -g <repo>/checkout.py:6", "generic": "<repo>/checkout.py:6" },
      "related": []
    }
  ],
  "no_confident_match": false
}
```

`score` is relative to the best hit in that result set, so rank 1 is always `1.0`.

## Evals

`evals/run_eval.py` runs four retrievers over labeled queries and regenerates
[`evals/REPORT.md`](evals/REPORT.md). CI runs it on every push. Current numbers, verbatim
from the report:

| runner | n | recall@1 | recall@5 | MRR |
|---|---:|---:|---:|---:|
| token_baseline | 12 | 0.917 | 1.000 | 0.944 |
| lexical | 12 | 0.917 | 0.917 | 0.917 |
| dense | 12 | 0.667 | 0.917 | 0.767 |
| hybrid | 12 | 0.917 | 0.917 | 0.917 |

On the five `vocab_gap` queries: token_baseline 0.800 / 1.000 / 0.867, hybrid
0.800 / 0.800 / 0.800 (recall@1 / recall@5 / MRR).

How to read this:

- **This is a smoke test, not a verdict.** 12 queries, 1 toy repository, 5
  vocabulary-gap queries. On a set this small, hybrid ties lexical and doesn't yet pull
  ahead of the token-overlap baseline, and the starter smoke check in the report says so.
- **The real gate is bigger on purpose.** The project's quality gate (G1) needs at least
  30 queries across at least 2 real repos, with at least 10 vocab-gap queries, before it
  will call a result. That labeled dataset is the next ticket.
- **The CI "dense" leg is not the real model.** To stay key-free and download-free, CI
  embeds with `eval-token-hashing-v1`, a deterministic token-hashing embedder. The dense
  and hybrid rows measure the plumbing, not the real model's semantic quality.
- The baseline is token overlap, not literal ripgrep. A ripgrep baseline and a
  human-labeled dataset are the next open ticket.

### Performance

`evals/run_performance.py` enforces the M2 budget on a repo of at least 50,000 source lines:
cold index under 900 s, warm query p50 under 500 ms. A scheduled CI job runs it against a
pinned FastAPI tag (`0.115.12`).

Status, from the project's own log: warm queries clear the budget comfortably, with a p50 of
100.263 ms on a 55,112-line, 2,132-chunk Transformers snapshot. Cold indexing on CPU doesn't
meet the 15-minute budget yet. That's an open ticket, which is why no
`evals/performance.json` has been committed.

```bash
uv run python evals/run_eval.py
uv run python evals/run_performance.py --repo /path/to/50k-line-repo
```

## Tests

```bash
uv run pytest                              # fast suite, uses a deterministic FakeEmbedder
CSEARCH_RUN_SLOW=1 uv run pytest -m slow   # loads the real local model
uv run ruff check .
```

## Repository layout

```text
src/csearch/
  cli/main.py            Typer commands: index, query, status, doctor
  core/
    walk.py              file discovery, .gitignore + vendor/generated filters
    chunker/             ast (Python) and tree-sitter (TS/TSX/JS) chunkers, suffix registry
    index/               SQLite store (FTS5 + sqlite-vec), embedders, BM25 leg
    search/              retrieval legs, reciprocal rank fusion, explanations
    engine.py            index / status / query facade
    schema.py            frozen JSON contract, v1.0
evals/
  queries/               labeled queries (JSON-compatible YAML)
  repos/starter_shop/    the toy repo the starter queries run against
  run_eval.py            recall@k / MRR harness, writes REPORT.md
  run_performance.py     cold-index + warm-query benchmark
tests/                   unit + CLI tests, fixture repos, golden schema JSON
AGENTS.md, CLAUDE.md     architecture invariants and gates for coding agents
TICKETS.md               ticket queue (T1–T10.1)
HANDOFF.md, DEVLOG.md    current state and append-only history between agent sessions
WIKI.md                  long-form walkthrough of every component
```

The planning files sit at the root on purpose: the agent workflow in `AGENTS.md` and
`.agent-rules/` reads and updates them by path. [`WIKI.md`](WIKI.md) is the best place to
go deeper.

## Limitations

- Python, TypeScript, TSX, JavaScript and JSX only. Other files are ignored. A file the parser cannot read (for
  example Python 3.12+ syntax when csearch runs on 3.11) is indexed empty, with a warning.
- `ask` sends the question and code excerpts of up to 100 candidates to Claude through your `claude` CLI (two calls:
  Haiku picks five, Sonnet orders them). `index` and `query` use only the local embedding model.
- Local embeddings only; the `api:` embedder spec is a stub.
- Cold indexing of large repos on CPU is currently too slow (see above). Incremental
  re-indexing is cheap because unchanged files are skipped by hash.
- `.gitignore` support is basic: root file only, no negation (`!`) patterns.
- Retrieval quality is not yet proven against a baseline on real repositories. The
  evaluation harness exists precisely so that claim can't be made without evidence.
- The `related` field and `--no-graph` are placeholders for a code-graph layer that is
  intentionally blocked until retrieval passes its gate.
