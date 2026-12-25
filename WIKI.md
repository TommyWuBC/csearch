# csearch Wiki — How the Project Works Through T9 and the T10 Hardening Pass

> **Status, 2026-12-25.** This walkthrough covers the core engine (`index` and `query`) and was written in
> mid-2026. Some parts are out of date:
>
> - `csearch ask`, the Claude-assisted search, isn't covered here. See the README and `src/csearch/ask.py`.
> - The quality gate G1 now has its full dataset: 52 queries over Flask and Requests, and a literal ripgrep
>   baseline. Hybrid search beats ripgrep overall (62% vs 19% right code in the top five), but the gate still
>   fails on its 14 vocabulary-gap queries. See `evals/REPORT_G1.md`.
> - Short queries no longer start PyTorch, and TypeScript and JavaScript chunks now use byte spans. The README
>   describes both.
> - The benchmark on real developer questions from GitHub is in `experiments/RESEARCH_RECORD.md`.

Last updated: 2026-07-09. This document explains the project as it exists after tickets T1–T7.1. It is written as a beginner-friendly technical tour: if you know basic programming but are new to Python packaging, Pydantic, SQLite FTS, embeddings, retrieval evaluation, or CLI design, start here.

## 1. What csearch is trying to build

`csearch` is meant to become “natural-language Ctrl+F” for a codebase. Instead of only searching exact text like `grep`, the end goal is:

```powershell
csearch query "where do we validate the checkout form" --repo path/to/repo --json
```

and getting back structured JSON pointing to the right file, line range, symbol, snippet, explanation, and eventually related code locations.

Through T7.1, the project has the first complete M1-shaped loop:

1. A stable JSON result schema.
2. A Python source chunker.
3. A SQLite index store with lexical and vector tables.
4. An `index` CLI that stores Python chunks incrementally.
5. A lexical BM25 retrieval leg that can find a function from split identifiers, docstrings, and comments.
6. A `query` CLI that combines lexical and dense retrieval with reciprocal rank fusion.
7. An eval harness that measures retrieval quality and writes `evals/REPORT.md`.

The important caveat is Gate G1: the current committed eval set is a starter smoke set, not a full official gate. `evals/REPORT.md` correctly says `G1 Verdict: INELIGIBLE` because the dataset requirements are not met yet.

## 2. Repository layout

The source code uses the standard Python `src/` layout:

```text
src/csearch/
  cli/                  # User-facing command-line interface
  core/                 # Headless engine/library code
    chunker/            # Source-code chunking
    index/              # SQLite store, embedders, lexical search
    search/             # Dense + lexical candidate retrieval and ranking fusion
    config.py           # Explicit repository/index paths
    engine.py           # Index/status/query facade
    schema.py           # Frozen output JSON models
    walk.py             # Repository file discovery
evals/
  queries/              # Labeled retrieval queries
  run_eval.py           # Retrieval eval harness
tests/
  fixture_repo/         # Small fake repo used by index/lexical tests
  fixtures/             # Golden JSON + chunker fixtures
```

The most important boundary is `core/` versus `cli/`.

- `core/` is the engine. It should be reusable by a CLI, a future skill, and a future VS Code extension. It does not print to stdout, read CLI arguments, or assume the current working directory.
- `cli/` owns human interaction: parsing arguments, resolving cwd defaults, configuring logging, printing status, and returning exit codes.

This boundary matters because the future VS Code extension and agent skill need clean machine-readable behavior. If debug logs or human prose leak into engine output, JSON consumers break.

## 3. Python project tooling: uv, pytest, ruff, and CI

The project is managed with `uv`, a modern Python package/dependency manager. The important files are:

- `pyproject.toml`: declares package metadata, runtime dependencies, dev dependencies, CLI entrypoints, and tool settings.
- `uv.lock`: records exact resolved dependency versions for reproducible installs.
- `.python-version`: pins the intended Python baseline to 3.11.
- `.github/workflows/ci.yml`: runs CI checks with uv.

Runtime dependencies currently include:

- `pydantic`: typed validation/serialization for the result schema.
- `typer`: CLI framework.
- `sentence-transformers`: local embedding model loader.
- `sqlite-vec`: SQLite vector-search extension.

Dev dependencies include:

- `pytest`: test runner.
- `ruff`: fast Python linter.

The normal verification commands are:

```powershell
uv sync --locked --dev
uv run ruff check .
uv run pytest
```

There is one slow model-loading test marked `slow`. It is skipped by default unless `CSEARCH_RUN_SLOW=1` is set, so plain `uv run pytest` stays practical and CI-safe.

## 4. The frozen result schema

The public output contract lives in `src/csearch/core/schema.py`. It uses Pydantic models:

- `QueryResult`
- `ResultItem`
- `RelatedItem`
- `IndexMeta`
- `OpenCommands`

Pydantic gives the project two useful things:

1. Python objects with clear typed fields.
2. Reliable JSON serialization and validation.

The top-level schema has:

```text
schema_version = "1.0"
query
index_meta
results[]
no_confident_match
```

Each result has file path, line range, symbol, score, explanation, snippet, open commands, and related locations.

The golden fixture is `tests/fixtures/result_v1.json`. The test in `tests/test_schema.py` constructs a full `QueryResult`, serializes it, and compares it exactly to that fixture. That test is a guard against silent schema drift.

Why this matters: once a CLI, agent skill, and VS Code extension consume this JSON, renaming a field or changing a shape breaks users. Versioning from day one keeps the contract honest.

## 5. Chunking Python code

Search works better on meaningful code units than on whole files. The chunker turns a Python file into `Chunk` objects defined in `src/csearch/core/chunker/base.py`.

A `Chunk` contains:

```text
file_path
start_line
end_line
kind
name
text
docstring
identifiers
content_hash
```

The Python implementation is in `src/csearch/core/chunker/python.py`. It currently uses Python’s built-in `ast` module. `ast` parses Python source into a syntax tree, so the chunker can find definitions structurally instead of by fragile regexes.

The chunker emits:

- one module chunk containing the module docstring and imports;
- function chunks;
- async function chunks;
- class chunks;
- method chunks;
- nested function chunks.

Line numbers are 1-based because editors and humans use 1-based lines. Decorator lines are included in the span, so this:

```python
@decorator
def f():
    ...
```

starts on the decorator line, not the `def` line. That matters for jump-to-code behavior later.

Names are qualified for nested definitions:

```text
Outer.Inner.collide
Outer.helper.nested
Alpha.collide
Beta.collide
```

Qualified names solve the “same method name in multiple classes” problem.

Large chunks can be split by an approximate token counter with overlap. The split remains line-based, so every piece still has a valid start and end line.

The chunker tests use `tests/fixtures/python/nasty.py`, which intentionally contains decorators, async functions, nested classes, nested functions, and same-name methods. The tests assert exact spans and stable hashes. This is important because off-by-one line spans would poison every later feature.

## 6. Explicit repository configuration

`src/csearch/core/config.py` defines `RepoConfig`, which is just explicit path configuration:

```text
repo_root
db_path = repo_root / ".csearch" / "csearch.db"
```

`core` does not decide what “the current repo” is. That decision belongs to `cli/main.py`, because cwd is a human-interface concern. The CLI resolves `--repo` or auto-detects the git root from cwd, then passes an explicit `RepoConfig` into the engine.

That separation keeps the engine deterministic: paths in, objects/results out.

## 7. Walking the repository

`src/csearch/core/walk.py` contains `RepoWalker`. Its job is to find Python files that should be indexed.

It currently:

- walks `*.py` files;
- skips `.git`, `.venv`, caches, `.csearch`, `graphify-out`, and similar generated folders;
- reads simple `.gitignore` patterns;
- yields absolute file paths in sorted order.

The walker is intentionally small. Broader generated-code filtering comes later, but T4 needed enough walking behavior to index a Python fixture repo safely and idempotently.

## 8. Embedders: Fake versus local

Embeddings turn text into numeric vectors. Later, semantic search will compare the query vector to chunk vectors.

The interface lives in `src/csearch/core/index/embedder.py`:

```python
class Embedder(Protocol):
    model_id: str
    dims: int
    def embed_texts(self, texts: Sequence[str]) -> list[Embedding]: ...
```

There are two current implementations:

### FakeEmbedder

`FakeEmbedder` is deterministic and needs no model download. It hashes text with SHA-256 and turns the bytes into a normalized vector. This is not semantically meaningful, but it is perfect for tests because:

- it is fast;
- it is reproducible;
- it works offline;
- changing `model_id` changes vectors;
- dimensions are configurable.

### LocalEmbedder

`LocalEmbedder` lazily loads `jinaai/jina-embeddings-v2-base-code` through `sentence-transformers`. “Lazily” means creating the object does not download or load the model; the model loads only when `embed_texts()` is called.

The real model test is intentionally slow and skipped unless explicitly enabled:

```powershell
$env:CSEARCH_RUN_SLOW = "1"
uv run pytest -m slow
```

This keeps the default test suite keyless and practical.

## 9. SQLite as the index database

The persistent index lives in one SQLite database:

```text
<repo>/.csearch/csearch.db
```

SQLite is an embedded database: there is no server process. The Python code opens a file, runs SQL, and closes it.

`src/csearch/core/index/store.py` owns all SQL and migrations. That is deliberate: AGENTS.md says SQL/table layout has one owner.

Current tables:

```text
files       one row per indexed file
chunks      one row per chunk
chunks_fts  SQLite FTS5 virtual table for lexical search
vectors     sqlite-vec virtual table for vector search
meta        small key/value table for model id, dimensions, repo root, timestamps
```

### files

Stores:

- `file_path`
- `content_hash`
- `indexed_at`

The content hash lets indexing skip unchanged files.

### chunks

Stores the chunk data from the chunker:

- file path
- start/end line
- kind
- name
- text
- docstring
- identifiers as JSON
- content hash

### chunks_fts

`chunks_fts` is an FTS5 virtual table. FTS means “full-text search.” SQLite FTS5 builds a text index that can rank matches with BM25.

The FTS table stores:

- split symbol name tokens;
- split identifier tokens;
- docstring text;
- extracted comments.

It does not index the full raw source body. That was an intentional T5 design choice: raw code bodies can drown out the more useful semantic hints in names, docstrings, and comments.

### vectors

`vectors` is a sqlite-vec virtual table:

```sql
CREATE VIRTUAL TABLE vectors USING vec0(embedding float[N])
```

The dimension `N` comes from the embedder. A fake 6-dimensional embedder creates `float[6]`; the real local model creates `float[768]`.

sqlite-vec lets SQLite perform nearest-neighbor vector search. The query path now uses it for the dense retrieval leg, then fuses dense results with lexical BM25 results.

### meta

Stores things like:

- `embedding_model`
- `embedding_dims`
- `repo_root`
- `indexed_at`

The model identity is important. If an index was built with one model, querying with a different model would compare incompatible vectors. The engine already raises an embedder mismatch error for that case.

## 10. Indexing flow

The indexing facade is `src/csearch/core/engine.py`.

At a high level:

```text
RepoConfig + Embedder
  -> walk Python files
  -> hash each file
  -> skip unchanged files
  -> chunk changed files
  -> embed chunk text
  -> replace that file's rows in SQLite
  -> remove rows for deleted files
  -> update metadata
  -> return IndexStats
```

The key function is:

```python
index_repository(config, embedder, force=False) -> IndexStats
```

`IndexStats` reports:

- files scanned;
- files indexed;
- files skipped;
- files removed;
- chunks embedded.

The idempotency behavior is important. If you run index twice without changing files, the second run should embed zero chunks. That proves the content-hash skip path works.

Deleted files are handled too. The engine records which files it saw during the current walk. After indexing, it removes database rows for indexed files that no longer exist on disk.

## 11. Status flow

The other T4 engine function is:

```python
get_index_status(config) -> IndexStatus
```

It reports:

- repo root;
- whether the DB exists;
- DB path;
- indexed file count;
- chunk count;
- embedding model;
- embedding dimensions;
- last indexed timestamp;
- stale file count.

Staleness is computed by comparing stored file hashes to current on-disk file hashes. If a file was edited after indexing, `stale_files` increases.

## 12. The CLI layer

`src/csearch/cli/main.py` uses Typer. Typer turns annotated Python functions into CLI commands.

Current commands:

```powershell
csearch index  --repo PATH [--force] [--embedder local|api:NAME]
csearch status --repo PATH [--json]
```

The CLI owns:

- argument parsing;
- cwd/git-root detection when `--repo` is omitted;
- logging setup;
- stdout/stderr behavior;
- exit codes.

`index` logs progress to stderr and keeps stdout empty. This is crucial because stdout is reserved for machine-readable output in commands that emit JSON.

`status --json` prints a JSON object. Without `--json`, it prints human-readable lines.

Exit behavior currently includes:

- exit `1` for config/usage errors;
- exit `4` for embedder mismatch.

## 13. Lexical retrieval

T5 added `src/csearch/core/index/lexical.py`.

Lexical search means search based on text tokens, not embeddings. It is the “smart grep” half of the future hybrid search.

The key problem: code identifiers are often compressed:

```text
checkCheckoutFields
parse_configuration_from_environment
HTTPResponse
parse-config-v2
```

Humans ask questions with spaces:

```text
checkout form
parse configuration from environment
```

So lexical search needs identifier splitting.

`split_identifier()` handles:

- camelCase;
- PascalCase;
- acronym boundaries;
- snake_case;
- kebab-case;
- digit boundaries.

Examples:

```text
checkCheckoutFields        -> check, checkout, fields
check_checkout_fields      -> check, checkout, fields
HTTPResponse               -> http, response
XMLHttpRequest             -> xml, http, request
parse-config-v2            -> parse, config, v, 2
```

`build_fts_document()` builds the text inserted into FTS:

- split name tokens;
- split identifiers;
- docstring;
- extracted `#` comments.

`prepare_fts_query()` turns a natural-language query into an FTS5 `MATCH` expression. T7.1 made this intentionally less brittle:

```text
where is the checkout form -> checkout OR form
```

The function removes common stopwords such as `where`, `is`, and `the`, then uses OR-style matching. This matters because code search queries often contain helpful words and vague words mixed together. A strict `AND` over every token can accidentally require terms that never appear in the code chunk, causing lexical retrieval to miss obvious matches.

`search_bm25()` runs the FTS query and returns `LexicalHit` rows ordered by BM25 score.

BM25 is a classic ranking algorithm used by search engines. You do not need to know the formula to use it; the important idea is that it ranks documents higher when query terms appear in useful frequencies.

The fixture `tests/fixture_repo/checkout.py` proves the point: the query `"checkout form"` ranks `checkCheckoutFields` first without using embeddings.

## 14. Hybrid query retrieval

T6 added the first real `csearch query` path. The user-facing command lives in `src/csearch/cli/main.py`, while the reusable logic lives in `src/csearch/core/engine.py` and `src/csearch/core/search/`.

The query flow is:

```text
query text
  -> embed the query with the same embedder model used at index time
  -> retrieve dense vector candidates from SQLite
  -> retrieve lexical BM25 candidates from SQLite FTS5
  -> fuse both ranked lists with reciprocal rank fusion
  -> assemble a QueryResult object
  -> CLI prints JSON or minimal pretty text
```

Dense retrieval and lexical retrieval solve different problems:

- Dense retrieval is useful when the words differ but the meaning is close. For example, “environment settings” might point at code named `parse_configuration_from_environment`.
- Lexical retrieval is useful when names, comments, or docstrings share exact or split terms with the query. For example, “checkout form” should find `checkCheckoutFields`.

`src/csearch/core/search/retrieve.py` coordinates the two candidate lists. `src/csearch/core/search/fuse.py` implements reciprocal rank fusion, usually shortened to RRF.

RRF is a simple ranking trick: instead of trusting one score scale, it rewards items that appear near the top of either ranked list. That is helpful because dense similarity scores and BM25 scores are not directly comparable numbers. RRF asks a safer question: “Did this chunk rank highly in one or both systems?”

The result is serialized using the frozen schema from `schema.py`. That means the query command produces predictable fields such as:

- `schema_version`
- `query`
- `index_meta`
- `results`
- `no_confident_match`

Each result includes file location, symbol, score, matched route, snippet, explanation placeholder, and open commands.

Exit codes matter too:

- exit `0`: confident results were found;
- exit `2`: no confident match;
- exit `3`: no index exists;
- exit `4`: index/embedder mismatch;
- exit `1`: general usage/config errors.

This keeps CLI behavior scriptable. A shell script can branch on the exit code without scraping human prose.

## 15. Retrieval evaluation

T7 added a small eval harness in `evals/run_eval.py`. An eval harness is a repeatable way to ask: “Did our retrieval change actually make search better?”

The labeled query files live under `evals/queries/`. They are JSON-compatible YAML, which means the project can keep human-readable query files without adding a YAML parser dependency.

Each query label says roughly:

```text
query: what the user asks
expected: which file/line range should appear
tags: categories such as checkout, config, inventory, vocab_gap
```

The harness runs multiple retrieval strategies:

- `token_baseline`: deterministic token-overlap baseline, not literal ripgrep;
- `lexical`: BM25/FTS retrieval;
- `dense`: vector retrieval;
- `hybrid`: dense + lexical fused with RRF.

It reports:

- `recall@1`: did the correct answer appear first?
- `recall@5`: did the correct answer appear anywhere in the top five?
- `MRR`: mean reciprocal rank, which rewards putting correct answers higher.

`evals/REPORT.md` is generated by the harness. It should not be hand-edited. If code or labels change, regenerate it:

```powershell
uv run python evals/run_eval.py
```

### Why G1 is currently ineligible

AGENTS.md defines a stricter official gate called G1. The current starter set is useful, but it is too small for that gate:

- it has 12 queries, not at least 30;
- it uses 1 repository, not at least 2;
- it has 5 `vocab_gap` queries, not at least 10.

So the report correctly separates two ideas:

- `G1 Verdict: INELIGIBLE`
- `Starter smoke result: FAIL` or `PASS`

That wording matters. “FAIL” would imply the official gate ran and failed. “INELIGIBLE” means the current data is not enough to make the official decision.

## 16. Testing strategy

The test suite is doing a lot of architectural work.

### Schema tests

`tests/test_schema.py` checks that the Pydantic output models still match `tests/fixtures/result_v1.json`.

### Chunker tests

`tests/test_python_chunker.py` checks exact spans, qualified names, docstrings, identifiers, stable hashes, splitting, and language registry behavior.

### Store tests

`tests/test_store.py` checks:

- migrations create expected tables;
- embedder metadata is recorded;
- chunks round-trip through SQLite;
- vectors round-trip through sqlite-vec;
- sqlite-vec nearest-neighbor search works;
- FTS is populated;
- replacement cleans old chunk/FTS/vector rows.

### Embedder tests

`tests/test_embedder.py` checks deterministic fake embeddings and default local embedder identity without forcing a model download.

### Engine and CLI tests

`tests/test_engine.py` checks:

- ignored directories are skipped;
- indexing is idempotent;
- deleted files are removed from the DB;
- status reports counts/staleness;
- embedder mismatch raises correctly;
- CLI `index` keeps stdout empty;
- second CLI index run embeds zero chunks;
- CLI `status --json` reports expected model/counts.

The CLI tests copy `tests/fixture_repo` to a temp directory before indexing. This prevents generated `.csearch/` indexes from leaking into committed fixtures.

### Lexical tests

`tests/test_lexical.py` checks identifier splitting, comment extraction, FTS document construction, FTS query preparation, and end-to-end lexical retrieval.

### Query tests

`tests/test_query.py` checks candidate retrieval, RRF fusion, JSON output, no-match exit behavior, missing-index behavior, and schema-shaped query results.

### Eval harness tests

`tests/test_eval_harness.py` checks that the eval harness computes metrics and writes the report structure expected by the project.

## 17. What is intentionally not built yet

The project is now functionally through T9, with most of T10 implemented. Important
remaining pieces include:

- G1 now has an eligible dataset and a literal ripgrep baseline, but it fails on the vocabulary-gap subset
  (`evals/REPORT_G1.md`);
- the real local-model cold-index benchmark still exceeds the M2 limit;
- no product Graphify adapter.

The product Graphify adapter is explicitly gated until Gate G1 passes. The `graphify-out/` folder in this repo is only a coding-assistant navigation aid, not a product dependency.

## 18. How to run the project today

Install/sync dependencies:

```powershell
uv sync --locked --dev
```

Run tests:

```powershell
uv run pytest
```

Run lint:

```powershell
uv run ruff check .
```

Index a small repo:

```powershell
uv run csearch index --repo tests/fixture_repo -v
```

Check status:

```powershell
uv run csearch status --repo tests/fixture_repo --json
```

Run environment diagnostics:

```powershell
uv run csearch doctor
uv run csearch doctor --json
```

Run a query:

```powershell
uv run csearch query "where do we validate the checkout form" --repo tests/fixture_repo
uv run csearch query "where do we validate the checkout form" --repo tests/fixture_repo --json
```

The default human output is intentionally tiny in v1: one `file_path:start_line-end_line`
span per result. Use `--json` only when an agent, script, or future editor integration needs
the full schema with snippets, scores, explanations, and open commands.

Regenerate the eval report:

```powershell
uv run python evals/run_eval.py
```

If you want to run the slow local model smoke test:

```powershell
$env:CSEARCH_RUN_SLOW = "1"
uv run pytest -m slow
```

Expect that to download/load a sentence-transformers model if it is not already cached.

## 19. Function map: where the important behavior lives

Here is a practical map of the functions/classes you are most likely to discuss in a technical interview.

### Schema

- `QueryResult`, `ResultItem`, `RelatedItem`, `IndexMeta`, `OpenCommands` in `src/csearch/core/schema.py`: define the public JSON contract.

### Chunking

- `Chunk` in `src/csearch/core/chunker/base.py`: the internal unit of searchable code.
- `chunk_python_file()` in `src/csearch/core/chunker/python.py`: turns Python source text into chunks.
- `chunk_typescript_source()` in `src/csearch/core/chunker/typescript.py`: uses Tree-sitter
  for TypeScript, TSX, JavaScript, and JSX.
- `chunk_file()`, `language_for_path()`, and registry helpers: dispatch a source file by
  its registered extension.

### Indexing and status

- `RepoConfig` in `src/csearch/core/config.py`: carries explicit repo/index paths.
- `RepoWalker` in `src/csearch/core/walk.py`: finds files while respecting ignore rules.
- `index_repository()` in `src/csearch/core/engine.py`: top-level indexing operation.
- `get_index_status()` and `count_stale_files()` in `engine.py`: report index health and drift.
- `IndexStore` in `src/csearch/core/index/store.py`: owns SQLite schema, migrations, chunk rows, FTS rows, vector rows, and metadata.

### Embeddings

- `Embedder` protocol in `src/csearch/core/index/embedder.py`: interface for anything that turns text into vectors.
- `FakeEmbedder`: deterministic, test-safe embedder.
- `LocalEmbedder`: real local sentence-transformers embedder.
- `create_embedder()`: factory for choosing an embedder provider.
- `LocalEmbedder._batch_size_for()` chooses an initial width from source length and checks
  Granite's padded token count when that width could make the attention mask too large.

### Lexical search

- `split_identifier()` in `src/csearch/core/index/lexical.py`: splits code names into searchable words.
- `extract_comments()` and `build_fts_document()`: decide what text gets indexed into FTS.
- `prepare_fts_query()`: stopword-removing OR-style query preparation.
- `search_bm25()`: lexical ranked retrieval.

### Hybrid query

- `retrieve_candidates()` in `src/csearch/core/search/retrieve.py`: gets lexical and dense candidates.
- `reciprocal_rank_fuse()` in `src/csearch/core/search/fuse.py`: combines ranked lists.
- `query_repository()` in `src/csearch/core/engine.py`: top-level query operation that returns schema objects.
- `explain_match()` in `src/csearch/core/search/explain.py`: converts retrieval provenance
  into deterministic, non-LLM English.

### CLI

- `app`, `index`, `status`, `query`, and `doctor` in `src/csearch/cli/main.py`: Typer
  commands that call the core engine and manage stdout/stderr/exit codes.
- `_doctor_checks()`: coordinates Python, sqlite-vec, model-cache, index, and opt-in API-key
  diagnostics at the environment-aware CLI boundary.

### Evaluation

- `load_suites()` in `evals/run_eval.py`: reads labeled query files.
- `run_evaluation()`: executes all runners and computes metrics.
- `_run_token_baseline()`, `_run_lexical()`, `_run_dense()`, `_run_hybrid()`: strategy-specific retrieval runners.
- `write_report()`: writes `evals/REPORT.md`.
- `measure_performance()` in `evals/run_performance.py`: measures real cold indexing and
  warm-query p50 against M2's explicit limits.

## 20. The mental model so far

Here is the current architecture in one flow:

```text
CLI resolves repo path
  -> core receives explicit RepoConfig
  -> RepoWalker finds registered Python/TS/TSX/JS/JSX files
  -> chunk_file dispatches each file to its language parser
  -> Embedder turns chunk text into vectors
  -> IndexStore writes:
       files       for incremental hashes
       chunks      for source spans
       chunks_fts  for BM25 lexical lookup
       vectors     for sqlite-vec search
       meta        for model/repo/index identity
  -> status reads counts and staleness from the same DB
```

Querying uses the same index:

```text
query text
  -> query_repository validates the index/model identity
  -> top-k dense vector hits from sqlite-vec
  -> top-k lexical BM25 hits from FTS5
  -> fuse rankings
  -> assemble QueryResult schema JSON
```

That is the point where csearch starts becoming the natural-language code search tool described in AGENTS.md.

## 21. How to test pieces yourself

Use these as a “developer workout” when you want to understand or demo the project.

### Full safety check

```powershell
uv run ruff check .
uv run pytest
uv run python evals/run_eval.py
```

### Inspect CLI help

```powershell
uv run csearch --help
uv run csearch index --help
uv run csearch query --help
uv run csearch status --help
```

### Index and query the fixture repo

```powershell
uv run csearch index --repo tests/fixture_repo -v
uv run csearch status --repo tests/fixture_repo --json
uv run csearch query "checkout form" --repo tests/fixture_repo --json
uv run csearch doctor
```

For a v1 human-facing smoke test, omit `--json`:

```powershell
uv run csearch query "checkout form" --repo tests/fixture_repo -n 1
```

Expected output:

```text
checkout.py:6-15
```

The default CLI embedder is local. If the model is not cached, the first real index/query run may download/load a sentence-transformers model. The automated tests avoid that by using `FakeEmbedder`.

### Run focused tests while learning

```powershell
uv run pytest tests/test_python_chunker.py
uv run pytest tests/test_typescript_chunker.py
uv run pytest tests/test_store.py
uv run pytest tests/test_embedder.py
uv run pytest tests/test_lexical.py
uv run pytest tests/test_query.py
uv run pytest tests/test_doctor.py tests/test_explain.py
uv run pytest tests/test_performance.py
uv run pytest tests/test_eval_harness.py
```

Each test file corresponds to a layer of the architecture. Reading the test next to the implementation is the fastest way to learn this codebase.

### Interview-style explanation prompt

If someone asks “how does csearch work?”, a good short answer is:

> csearch chunks source code into meaningful symbols, stores those chunks in SQLite with both full-text and vector indexes, then answers natural-language queries by combining BM25 lexical hits with dense vector hits using reciprocal rank fusion. The CLI prints a stable Pydantic JSON schema, and retrieval changes are measured by a small eval harness before product integrations are allowed.

## 22. Why the design works

The design is intentionally boring in the right places:

- one local SQLite file instead of a service;
- explicit schema models instead of ad-hoc dicts;
- deterministic fake embeddings for tests;
- local embeddings by default, no API keys;
- stdout reserved for data;
- core logic isolated from CLI concerns;
- tests covering exact spans and index invariants.

Those choices make the later semantic-search work safer. Retrieval quality can be hard to tune, but the storage, schema, and CLI contracts should not be mysterious. This project is being built so that when search quality is evaluated later, the measurements are about retrieval behavior — not about hidden state, unstable output, or fragile infrastructure.

## 23. T8: how multi-language parsing works

Python ships with its own `ast` parser, but Python's AST cannot understand TypeScript or
JavaScript. T8 therefore added two runtime libraries:

- `tree-sitter`: a general incremental parsing engine;
- `tree-sitter-language-pack`: compiled grammars for languages such as TypeScript, TSX,
  and JavaScript.

A grammar is a formal description of a programming language's syntax. It tells the parser
that something such as:

```typescript
export const calculateCartTotal = (lines: CartLine[]): number => {
  return lines.reduce((total, line) => total + line.quantity * line.unitPrice, 0);
};
```

contains a lexical declaration, a variable declarator named `calculateCartTotal`, and an
arrow function. The parser returns a tree of nodes with exact byte offsets and line/column
points. csearch walks that tree and creates a `Chunk` covering lines 1 through 3 of this
example.

The TypeScript-family chunker recognizes:

- normal function declarations;
- generator functions;
- arrow functions assigned to constants;
- classes;
- methods, qualified as `ClassName.methodName`;
- exported declarations;
- generic TypeScript and TSX syntax;
- JSX elements inside React components.

The module also creates a module-level chunk from imports. This gives queries a place to
match module names and dependencies without embedding the whole file as one giant block.

### Why a suffix registry exists

The shared registry in `chunker/base.py` maps:

```text
.py   -> python
.ts   -> typescript
.tsx  -> tsx
.js   -> javascript
.jsx  -> javascript
```

`RepoWalker` asks the registry which suffixes are supported. `chunk_file()` then reads the
file and dispatches it to the appropriate parser. This avoids duplicating extension rules
in the walker, engine, and CLI.

The result schema's `language` value is inferred from the stored file path. No database
migration or schema field was needed, which is important because the public v1 schema is
frozen.

### Exact spans matter

Tree-sitter reports zero-based rows, while editors and the csearch API use one-based line
numbers. The chunker deliberately converts with `row + 1` and includes an outer
`export_statement` when present. Tests assert complete lists of expected spans for React,
generics, arrows, classes, and methods. An off-by-one error here would make every editor
jump unreliable, even if ranking were perfect.

## 24. T9: explanations, terminal output, and doctor

### Deterministic explanations

Query results already contained a `matched_via` list such as:

```json
["vector", "lexical"]
```

That is machine-readable provenance: the vector retriever and lexical retriever both found
the chunk. `explain_match()` turns it into a short sentence:

```text
Matched by matching identifiers or documentation terms and semantic similarity.
```

This is template generation, not an LLM call. It is fast, free, testable, and deterministic.
The explanation module also understands future provenance labels such as `identifier`,
`docstring`, and `graph`, but it does not activate any graph functionality.

### Why terminal and JSON output differ

Humans usually want a location they can open:

```text
checkout.py:6-15
```

Agents and editor integrations need the complete schema. Therefore:

- normal `csearch query` prints one cyan `file:start-end` span per line;
- `csearch query --json` prints ranks, symbols, snippets, scores, explanations, editor
  commands, model metadata, and related results.

Color is owned by the CLI. Tests invoke the command both with and without terminal color
and verify that color never adds extra prose or corrupts JSON.

### What `doctor` actually checks

`csearch doctor` is an installation and environment diagnostic:

1. Python must be 3.11 or newer.
2. sqlite-vec must load successfully into an in-memory SQLite database.
3. It reports whether the default local embedding model is already cached.
4. It looks for an index in the current detected repository.
5. It checks an API key only when index metadata says the user explicitly chose an
   `api:` embedder.

A missing model cache is a warning because the first index operation can download it. A
missing index is also a warning because the fix is simply to run `csearch index`. Missing
Python/sqlite-vec—or a missing key required by an explicitly API-built index—is a failure.

Environment inspection remains in `cli/main.py`. This is intentional: `core/` is forbidden
from reading cwd or environment variables, so the reusable engine remains deterministic.

Try it:

```powershell
uv run csearch doctor
uv run csearch doctor --json
```

## 25. T10: robustness, staleness, and performance

### Generated-code filtering

Repositories commonly contain code that should not be searched:

- `node_modules/`: downloaded JavaScript dependencies;
- `dist/` and `build/`: generated bundles;
- `coverage/`: generated test reports;
- `*.min.js`: minified files, often one enormous unreadable line;
- lockfiles: dependency-resolution data rather than application logic.

Indexing those files wastes time, duplicates source symbols, and can cause irrelevant
dependencies to outrank the developer's own code. `RepoWalker` rejects them before parsing.
Tests construct a miniature repository containing real source plus vendor/generated files
and assert that only the real source is returned.

### Query-time staleness

An index is a snapshot. If a developer edits a source file afterward, stored chunks and
vectors may no longer match disk.

`query_repository()` samples up to 64 indexed file paths. The sample is deterministic and
evenly distributed across the sorted path list. For each sampled file, csearch checks:

```text
stored SHA-256 hash == current file SHA-256 hash?
```

Changed or missing files increment `index_meta.stale_files`. The engine emits a warning
through Python logging:

```text
index may be stale ... run `csearch index --repo ...`
```

Logging is configured by the CLI, so the warning goes to stderr. JSON stays clean on
stdout and remains parseable. `status` still performs the complete staleness count; query
uses a bounded sample to protect warm latency on large repositories.

### The performance harness

`evals/run_performance.py` measures:

1. Supported source-file count and source-line count.
2. A cold index with the real local embedder.
3. One warm-up query.
4. Five timed warm queries.
5. Median warm-query latency (`p50`).

It enforces:

```text
source lines >= 50,000
cold index < 900 seconds
warm query p50 < 500 milliseconds
```

The scheduled CI job uses a pinned FastAPI tag so the corpus does not silently change from
week to week.

### What the real benchmark discovered

The first local benchmark used 67,448 lines from the installed public Transformers 4.57.6
source. It exceeded 15 minutes. Combining all changed chunks into one model call then
revealed a more serious memory issue: SentenceTransformers' default batch of 32 grouped
long 8k-context chunks and attempted an approximately 103 GB CPU allocation.

The default indexer starts with these upper bounds by source length.

```text
short text (<= 2,000 characters)  -> batch up to 16
medium text (<= 6,000 characters) -> batch up to 4
long text (> 6,000 characters)    -> batch 1
```

Granite pads each batch to its longest input. One Next.js chunk of 1,575 characters became
4,222 tokens, making a single float32 attention mask for 16 rows cost 1.06 GiB. For Granite,
csearch now limits a multi-row mask to 16,777,216 cells (64 MiB at four bytes per cell).
ASCII text needs at most one token per byte plus two special tokens. When that bound fits,
no extra tokenization is needed. Otherwise the model supplies the token count. A default
batch can shrink from 16 to 4 or 1. Single inputs keep the model's full context window.
The limit applies to one mask. Total memory also includes model weights, other working
arrays, source and vectors. See `experiments/RESEARCH_RECORD.md` for measurements.

This removed the OOM failure, but a deterministic 55,112-line Transformers snapshot still
did not complete cold indexing under 15 minutes on this machine. The corpus contained:

```text
300 files
2,132 chunks
1,622 short chunks
316 medium chunks
194 long chunks
```

The full warm query path did pass: `100.263 ms` p50 over five measured queries. Therefore
T10 is not marked done and M2 is not declared complete. T10.1 in `TICKETS.md` owns cold
index remediation. This is an important engineering lesson: a feature can be functionally
correct and still fail its non-functional performance requirement.

## 26. Tomorrow's labeling exercise: why you must supply the answers

The next retrieval gate needs at least 30 questions across at least two real repositories,
including at least 10 vocabulary-gap questions. Each label contains:

```json
{
  "id": "session-expiration",
  "query": "where are expired login sessions rejected",
  "expected": [
    {
      "file": "src/auth/session.py",
      "start_line": 40,
      "end_line": 61
    }
  ],
  "tags": ["auth", "vocab_gap"]
}
```

You supply these labels because an agent must not run search, inspect its preferred answer,
and then declare that answer correct. That would leak the system's output into its exam.
The human-defined span is the ground truth.

After labels are frozen, the harness calculates:

- `recall@1`: did the first result hit an accepted span?
- `recall@5`: did any of the first five results hit?
- `MRR`: how early did the first correct result appear?

If hybrid search fails, those fixed labels let us distinguish a chunking problem from a
lexical, dense, or fusion problem. Labels should not be moved merely because csearch missed.

## 27. Interview questions you should now be able to answer

### “Why use both BM25 and embeddings?”

BM25 is precise when query words overlap identifiers or documentation. Embeddings can
bridge vocabulary gaps. Reciprocal rank fusion combines their rankings without pretending
their raw score scales are comparable.

### “Why use SQLite instead of a vector service?”

The expected index is local and modest in size. SQLite, FTS5, and sqlite-vec keep text,
vectors, hashes, and metadata in one portable file with no server or daemon.

### “How is incremental indexing implemented?”

Every file gets a SHA-256 content hash. If the current hash equals the stored hash, the
file's chunks are skipped and no embeddings are computed. Changed files replace their
chunk/FTS/vector rows; deleted paths are removed.

### “How did you prevent model batching from crashing a laptop?”

Attention memory grows with the square of the padded sequence length. csearch groups inputs
by size, checks potentially expensive batches using Granite's tokenizer, and encodes long
inputs individually. Tests verify that the vectors return to their original order.

### “What is the difference between functional and non-functional requirements?”

Functional requirements describe behavior: index files, return results, warn on stale
data. Non-functional requirements describe qualities such as latency and memory. T10's
features work, but cold indexing currently misses the performance requirement, so the
ticket correctly remains incomplete.
