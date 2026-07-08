# CLAUDE.md — Semantic Context Search for Codebases (working name: `csearch`)
# AGENTS.md is the authority

Read AGENTS.md first — it's the project backbone. Everything else follows from it.

---

## Background (reference only):

Project context for AI coding sessions. This document is the plan of record. When a coding
session conflicts with this document, flag the conflict instead of silently diverging.

**One-line pitch:** natural-language Ctrl+F for your own codebase. You type "where do we
validate the checkout form", you get ranked file:line locations with a reason for each match
and links to related code — even when the word "validate" never appears in the source.

**Constraints that shape every decision below:** solo CS student, 2–3 months, built with AI
agents, target audience is vibecoders using coding agents, primary goal is a recruiting-grade
flagship project. Optimize for demo quality, measurable results, and shipping. Reject anything
that needs a server, a paid dependency, or an ops story.

---

## 0. Corrections to the prompt's assumptions (read first)

You asked for pressure-testing. Three of your framing assumptions need updating, and they
change the plan materially:

**0.1 — Graphify's code graph is free.** You framed the BYOK problem as "how does the
extension pay for the LLM calls needed to build the graph." For code, Graphify makes zero LLM
calls: extraction is a deterministic tree-sitter AST pass, fully local, and a code-only corpus
needs no API key at all (their README is explicit about this; LLMs are only used for docs,
PDFs, and media). So graph construction is not the cost center you thought it was. The real
LLM cost questions are (a) embedding computation and (b) optional per-chunk summaries — both
addressed in §5.

**0.2 — Graphify has no semantic search. That's your product.** Graphify's README says it
outright: "Not a vector index. No embeddings, no vector store." Its `query` command does
lexical/name matching plus graph scoping. That means your motivating query — "where do we
validate the checkout form" when the code says `checkFields()` — is precisely the case
Graphify cannot handle and you can. This sharpens the positioning from "Graphify but for
humans" to "the semantic retrieval layer Graphify deliberately doesn't have, with human-facing
ranked results." That's a much better recruiting story: you're filling a documented gap in an
80k-star OSS tool, not re-skinning it.

**0.3 — Graphify's graph is not sufficient as your index.** Its node schema is
`{id, label, source_file, source_location: "L42"}` — one line number, no end line, no code
body. You cannot embed what you cannot read, and you cannot render `start_line`/`end_line` in
your result schema from an "L42". Consequence: you need your own tree-sitter chunking pass
regardless of what you do with Graphify. This is the single most important architectural fact
in this document. It means Graphify supplies *edges and node identity*, while your engine owns
*chunks, spans, text, and embeddings* — and the two are joined by (file, symbol, line
containment).

Everything below follows from these three facts.

---

## 1. Architecture overview

### 1.1 The retrieval strategy decision (your options 1–5, resolved)

Recommendation: **option 4 — hybrid search first, graph second — with the graph sourced from
Graphify rather than built from scratch.** Concretely:

- **Primary retrieval = hybrid lexical + dense.** BM25 over identifiers, docstrings, and
  comments (SQLite FTS5) fused with vector similarity over code chunks (local embedding
  model), combined with Reciprocal Rank Fusion. This is where 80% of result quality comes
  from, and it's testable in week 2.
- **Graph = re-ranking and expansion, never the entry point.** After hybrid retrieval produces
  candidate chunks, the graph answers two questions: "what code is *related* to these hits"
  (callers, callees, imports → the `related` field in the result schema) and "do multiple
  high-scoring hits cluster in one graph neighborhood" (a modest score boost for structural
  coherence). Graph traversal as *primary* retrieval is rejected: mapping a natural-language
  query to an entry node is itself a retrieval problem, so you'd need embeddings or lexical
  matching first anyway — at which point the graph is a second-stage tool by construction.
- **Option 2 (LLM summaries + embeddings) is held in reserve, behind a flag.** Modern
  code-specific embedding models are trained on NL→code pairs specifically to bridge the
  vocabulary gap. Whether they bridge it *well enough* on your codebases is an empirical
  question the eval harness (§7) answers in week 2. If dense retrieval fails the
  vocabulary-gap query set, enable per-chunk LLM summaries ("semantic cards") as an index-time
  enrichment. Do not build this before the eval demands it.
- **Option 1 alone (no graph ever)** is the fallback if §7's graph A/B shows expansion adds
  noise instead of value. The engine must degrade gracefully to this: graph features are
  additive, not load-bearing.

### 1.2 Index pipeline (how the index is built)

```
repo ──► chunker (tree-sitter) ──► chunks: {file, start_line, end_line, kind,
   │                                        name, text, docstring, hash}
   │
   ├──► lexical index (SQLite FTS5 over name + split identifiers + docstring + comments)
   ├──► dense index   (local embedding model → sqlite-vec, one vector per chunk)
   │
   └──► graphify-out/graph.json ──► GraphAdapter ──► edges table
                                     (calls / imports / inherits / references,
                                      + community id, + EXTRACTED/INFERRED confidence)
                                     joined to chunks by (file, name, line containment)
```

- **Chunk unit:** one chunk per top-level function, method, or class; oversized bodies split
  at ~1,500 tokens with overlap; a per-file "module chunk" holds imports + module docstring +
  top-level constants. Function/class granularity is what makes "jump to the exact spot" work.
- **Identifier splitting:** `checkCheckoutFields` → `check checkout fields` in the FTS index.
  Cheap, and it closes a surprising fraction of the vocabulary gap before embeddings even run.
- **Incremental by default:** per-file content hash stored in the index. `csearch index` diffs
  hashes, re-chunks and re-embeds only changed files, deletes chunks of removed files.
  Full-rebuild is `--force`. No file watcher in v1 — re-index runs at query time if staleness
  is detected (hash check on a repo is fast) or explicitly. Graphify side: run
  `graphify update` (or rely on its post-commit hook) and re-ingest graph.json; the adapter
  upserts by node id.

### 1.3 Query pipeline (input → results)

```
"where do we validate the checkout form"
   │
   ├─► embed query locally (~50–150 ms CPU) ─► top-40 by cosine (sqlite-vec)
   ├─► FTS5 BM25 over split identifiers/docstrings ─► top-40 lexical
   │
   ├─► Reciprocal Rank Fusion (k=60) ─► fused top-20 candidates
   ├─► graph boost: +δ to candidates sharing a community / 1-hop link with
   │                other top candidates (skipped if no graph present)
   ├─► take top-N (default 5); for each, pull 1-hop neighbors from edges
   │   table ─► `related` entries (callers, callees, imports)
   └─► explanation builder (template, no LLM): which signals matched —
       name match, docstring term, vector similarity, graph neighbor of #1
   ─► JSON per schema (§2) ─► CLI pretty-print / skill / extension
```

**No LLM anywhere in the query path.** This is a hard design rule, not an optimization — it is
what makes the future extension viable without BYOK (§5) and keeps query latency in the
hundreds of milliseconds.

**Ranking justification.** RRF over score-mixing because BM25 and cosine scores live on
incomparable scales; RRF needs no tuning, is robust, and is the standard first choice for
hybrid fusion. Graph boost is deliberately a small additive term applied *after* fusion so it
can be A/B-tested and removed without touching the retrieval core. Confidence in the output
schema = normalized fused score, labeled honestly as *relative* relevance (top result of a bad
query still scores high — the explanation field is what tells the user whether to trust it).

### 1.4 Why not [rejected alternatives]

- **LLM-at-query-time (RAG-style answer synthesis):** wrong product. The user wants to be
  *taken to the code*, not told about it. Also reintroduces BYOK, latency, and
  non-determinism. The agent wrapping the skill can synthesize prose on top of your JSON if
  the user wants prose — that's the agent's job, for free.
- **Building graph construction from scratch:** rejected for v1; see §0.2/§0.3 and §3.4.
- **Full git-history semantic search in v1:** cut. See §6.

---

## 2. Query result schema (the contract everything depends on)

This schema is versioned and is the *only* interface between engine and any front end (CLI,
skill, extension). Changing it is a breaking change; bump `schema_version`.

```json
{
  "schema_version": "1.0",
  "query": "where do we validate the checkout form",
  "index_meta": {
    "repo_root": "/abs/path",
    "indexed_at": "2026-07-08T19:04:11Z",
    "embedding_model": "jinaai/jina-embeddings-v2-base-code",
    "graph_source": "graphify@0.9.9 | none",
    "stale_files": 0
  },
  "results": [
    {
      "rank": 1,
      "file_path": "src/checkout/form.ts",
      "start_line": 41,
      "end_line": 87,
      "kind": "function",
      "symbol": "checkCheckoutFields",
      "language": "typescript",
      "score": 0.91,
      "matched_via": ["vector", "identifier:checkout", "docstring:form"],
      "explanation": "Strong semantic match to the query; identifier contains 'checkout'; docstring mentions form fields.",
      "snippet": "export function checkCheckoutFields(form: CheckoutForm) { ...",
      "open": {
        "vscode": "code -g src/checkout/form.ts:41",
        "generic": "src/checkout/form.ts:41"
      },
      "related": [
        {
          "relation": "called_by",
          "file_path": "src/routes/checkout.ts",
          "line": 112,
          "symbol": "postCheckout",
          "edge_confidence": "EXTRACTED"
        },
        {
          "relation": "imports",
          "file_path": "src/checkout/rules.ts",
          "line": 1,
          "symbol": "rules",
          "edge_confidence": "EXTRACTED"
        }
      ]
    }
  ],
  "no_confident_match": false
}
```

Notes:
- `matched_via` is machine-readable; `explanation` is the human sentence rendered from it.
- `edge_confidence` passes through Graphify's EXTRACTED/INFERRED/AMBIGUOUS labels — honest
  provenance for free, and it demos well.
- `no_confident_match: true` + empty-ish results when fused scores fall below a floor. Saying
  "nothing matched well" beats hallucinating relevance; grep never admits this, you can.
- `open.vscode` gives the CLI/skill a click-free jump today and is exactly what the extension
  will consume tomorrow. Add editors by adding keys, never by changing existing ones.

---

## 3. Graph schema and the Graphify decision

### 3.1 Internal store (SQLite tables, not a graph DB)

```
chunks(id PK, file_path, start_line, end_line, kind, name, language,
       docstring, text_hash, embedded_at)
chunks_fts(FTS5: name_split, identifiers_split, docstring, comments)
vectors(chunk_id → sqlite-vec embedding)
edges(src_chunk_id, dst_chunk_id, relation, confidence, source)   -- source: 'graphify'|'own'
communities(chunk_id, community_id)                               -- from Graphify's Leiden pass
files(path PK, content_hash, last_indexed_at)
meta(key, value)                                                  -- schema_version, model id, etc.
```

Node types are implicit in `kind`: `function | method | class | module`. Edge relations in
v1: `calls`, `called_by` (derived), `imports`, `inherits`, `contains` (module→symbol). Ignore
Graphify's doc/PDF/media node types entirely — code-only ingest.

### 3.2 Why a flat store with adjacency, not a real graph DB

The graph operations this product performs are: 1-hop neighbor lookup, community membership
lookup, and occasionally 2-hop expansion — on graphs of 10³–10⁵ nodes. That is a single
indexed SQL query. Neo4j/FalkorDB add a server process, a driver, and an ops story to a tool
whose whole pitch is "zero-setup skill"; they earn their keep at deep traversals on millions
of nodes, which this is not. Graphify itself runs on NetworkX in memory and a JSON file — take
the hint. **Everything lives in one `csearch.db` file** in the repo (gitignored, or committed
like `graphify-out/` for teams — decide later). One file also makes "delete the index" and
"the index is stale" trivially reasoned about.

### 3.3 The Graphify join (the one genuinely fiddly part)

Graphify nodes carry `(source_file, label, "L42")`. Your chunks carry
`(file, name, start_line, end_line)`. Join rule: same file, node line within chunk span,
prefer exact `label == name`, tie-break by smallest enclosing span (handles same-name methods
in different classes). Expect ~90%+ clean joins on Python/TS; unjoined Graphify nodes are
dropped with a count logged. **Validation point V3 (§7) measures this before week 4 builds on
it.**

### 3.4 Build on Graphify vs. parallel pipeline — the ruling

**Build on it, through an adapter, with a contained escape hatch.**

For: 36 languages of cross-file `calls`/`imports`/`inherits` resolution, incremental updates,
git hooks, and community detection — all deterministic, local, free, and maintained by a
funded team. Rebuilding cross-file call resolution alone is 2+ weeks of your 12, for a
component that is not your thesis. And the narrative writes itself: "the embedding layer for
graphify" is legible to every recruiter who has seen the repo trending.

Against (and mitigations): it's pre-1.0 with 155 releases — the graph.json schema *will*
drift. Mitigations: (a) pin a version in docs and CI, (b) all graph.json parsing lives in one
module, `core/graph/graphify_adapter.py`, behind a `GraphProvider` interface — schema drift is
a one-file fix; (c) the escape hatch: your chunker already walks the AST, so a
`TreeSitterProvider` emitting `imports` + same-file `calls` edges for Python/TS is a ~2-day
build if Graphify ever becomes a blocker. Do not build the escape hatch preemptively.

What you take from Graphify: edges, confidence labels, communities, its update/hook machinery.
What you do NOT take: its `query` command (you're replacing it), its report, its HTML viz, its
doc/media pipeline. Your tool should *detect* `graphify-out/graph.json` and use it if present;
absent, it runs pure-hybrid with `related` limited to same-module chunks. Graph = progressive
enhancement.

---

## 4. Tech stack

| Layer | Choice | Why (and what was rejected) |
|---|---|---|
| Language | Python 3.11+, managed with `uv` | tree-sitter, sentence-transformers, sqlite-vec are all first-class; Graphify is Python (easy to read its source when the adapter breaks); agents write Python reliably. Rejected: TypeScript engine — tempting for the extension pivot, but the extension talks to the engine over a spawned CLI + JSON regardless of language (§4.1), so engine language is irrelevant to the pivot, and Python gets you to a working index a week faster. |
| Parsing | `tree-sitter` + `tree-sitter-language-pack` | Same foundation Graphify uses. v1 grammars: Python, TypeScript/TSX, JavaScript. |
| Lexical index | SQLite **FTS5** (built-in BM25) | Zero dependencies, battle-tested, lives in the same file as everything else. |
| Vector index | **sqlite-vec** | Brute-force-with-SIMD is plenty at 10³–10⁵ vectors; keeps the one-file story. Rejected: FAISS/Qdrant/Chroma — extra moving parts for zero benefit at this scale. |
| Embeddings | Pluggable `Embedder` interface. Default: a small **local code-trained model** via sentence-transformers. Bake-off candidates (§7-V5): `jina-embeddings-v2-base-code` (161M, fast on CPU, the safe default), `Qwen3-Embedding-0.6B` (stronger, slower, MRL dims), and one open code-specialist (e.g. zembed-1, open-weight but CC-BY-NC — fine for a student project, check before any commercial turn). Optional API embedders (voyage-code-3, text-embedding-3-small) behind env keys, for the quality-ceiling comparison only. | The eval harness picks the winner; do not pick by vibes. Store the model id in `meta` and refuse to query an index built with a different model. |
| Fusion / ranking | RRF (k=60) + additive graph boost | §1.3. |
| Graph source | Graphify `graph.json` via adapter | §3.4. |
| CLI | `typer` (or argparse if agents fight typer), `--json` on every command | The CLI **is** the API. `csearch index [PATH]`, `csearch query "..." [-n N] [--json]`, `csearch status`, `csearch doctor`. |
| Packaging | PyPI package, installed via `uv tool install` / `pipx` | Copy Graphify's install playbook wholesale — their README is a documented graveyard of PATH/uvx/pip footguns you get to skip. |

### 4.1 The three interfaces, concretely

**Skill (v1, ships).** A SKILL.md (+ `csearch skill install` writing it to
`~/.claude/skills/csearch/` and friends) that tells the agent: when the user asks
where/how/whether something exists in the codebase, run `csearch query "<question>" --json`,
then present `file_path:start_line`, the explanation, and `related` — and offer the
`open.vscode` command. The agent renders your JSON; you never format prose for humans in the
skill path. Skill piggybacks on nothing API-wise because the engine needs no key (§5).

**CLI (v1, ships, it's the same binary).** Pretty output for direct terminal use: ranked
results, colorized `file:line`, one-line explanations. This is your demo surface — record the
GIF here.

**VS Code extension (deferred, weekend-scale — claim verified with caveats).** Extension =
TypeScript that spawns `csearch query ... --json`, renders results in a panel, and calls
`vscode.window.showTextDocument` with the range from `start_line`. Your decoupling instinct is
right, and the pivot stays weekend-scale **iff** three things hold: (1) the JSON schema is
stable and versioned from day one (§2), (2) the engine is installable as a single `uv tool
install csearch` (the extension's real risk is "user doesn't have the engine," not code — plan
a `doctor` command and a clear install error message), (3) query latency stays sub-second so
the panel feels live. None of these happen by accident; all three are cheap if enforced from
week 1. What would silently break the weekend estimate: schema churn, engine state that
assumes cwd = repo root (always take an explicit `--repo` flag), or print-to-stdout debug noise
corrupting the JSON stream (log to stderr only).

---

## 5. BYOK / LLM-cost tradeoff — resolved

Design rule: **the core product requires zero API keys, at index time and at query time.**
LLMs are an optional enrichment, never a dependency. This dissolves your BYOK dilemma rather
than answering it.

| Stage | Baseline (no key, always works) | Optional enrichment (needs a model) |
|---|---|---|
| Chunking + spans | tree-sitter, local | — |
| Graph | Graphify AST pass, local, LLM-free for code | — |
| Embeddings | local model, one-time ~0.3–1.3 GB download, CPU-fine | API embedder for higher ceiling |
| Chunk summaries | none (identifier splitting + code-trained embeddings carry the load) | LLM "semantic card" per chunk, index-time only, behind `--enrich` |
| Query | local embed + FTS + RRF, no LLM ever | (post-v1) `--llm-rerank` |
| Explanations | template from `matched_via` | — (an LLM here adds latency and BYOK for a sentence a template writes fine) |

**How enrichment sources its LLM, per context:**
- **Skill context:** the SKILL.md can instruct the *agent* to generate the summaries itself
  during indexing (batch chunks, ask for one-line "what/why" cards, feed back via
  `csearch enrich --from-file`). This piggybacks on the session's existing model exactly the
  way Graphify handles docs — zero key setup, which was your original reason for
  skill-first. Alternatively `ANTHROPIC_API_KEY`/`OPENAI_API_KEY` env if present.
- **Extension context (future):** enrichment is the *only* BYOK feature, clearly labeled
  optional. Core search works out of the box, which is a materially better answer than
  Cursor-style mandatory BYOK.
- **Cost reality check:** 50k LOC ≈ 2–4k chunks; a one-line summary per chunk with a small
  model is on the order of a million tokens total — single-digit dollars, once, incremental
  thereafter. If the eval says summaries matter, this cost is trivial; the reason to gate it
  is complexity, not money.

**Flagged tradeoff you asked for, explicitly:** whether an LLM is needed at query time — no,
by design, and this is load-bearing for the extension. Whether one is needed at *index* time —
unknown until eval V2 (§7); the architecture treats "yes" as a flag flip, not a redesign.

---

## 6. MVP scope

**v1 (the skill release, end of ~week 8):**
- Languages: Python, TypeScript/TSX, JavaScript. (Adding a tree-sitter grammar is a ticket,
  not a milestone — but each one needs eval queries, so cap at three.)
- `csearch index` (incremental, hash-based), `query` (hybrid + graph boost + related +
  explanations, `--json` and pretty), `status`, `doctor`, `skill install`.
- Graphify adapter with graceful absence.
- Eval harness + published numbers in the README (recall@5 / MRR vs. ripgrep baseline). This
  is a feature, not a chore — Graphify's BENCHMARKS.md is a big part of why it reads as
  serious, and "I measured it" is your best interview line.
- PyPI release, README with demo GIF.

**Explicitly deferred:**
- **Git history search — cut from v1, and mostly cut from v1.5.** Pressure-test verdict:
  this is a *different product*. Temporal retrieval over diffs multiplies index size by
  history length, has its own ranking problem (which version of a chunk is "the" answer?),
  and its demo value is lower than jump-to-code. v1.5 compromise if you still want it: embed
  commit messages + per-commit changed-symbol lists only ("when did pricing logic change" →
  candidate commits), no diff-content indexing. Anything more is a semester by itself.
- VS Code extension (phase 2; §4.1 defines its readiness conditions).
- LLM query-time re-rank; `--enrich` summaries unless eval V2 forces them into v1.
- Watch mode / daemon; multi-repo global index; non-code files (Graphify already does docs —
  don't compete there).

---

## 7. Key unknowns / validation points (do these before building on them)

- **V1 (week 1–2, GO/NO-GO): does semantic beat grep at all?** Build the eval harness before
  the engine is pretty: 30–50 real natural-language queries against 2–3 of your actual
  vibecoded repos, each labeled with the ground-truth file+span. Measure recall@5 and MRR for
  (a) ripgrep baseline, (b) dense-only, (c) hybrid. If hybrid doesn't clearly beat ripgrep on
  concept-phrased queries, the product premise is wrong and you've spent two weeks, not
  twelve. This is the project's most important artifact after the tool itself.
- **V2 (week 2): the vocabulary-gap subset.** ≥10 eval queries where the query's key noun/verb
  genuinely never appears in the target code. This subset alone decides whether `--enrich`
  summaries are needed in v1. Keep it as a separate reported number forever.
- **V3 (week 3–4): Graphify join fidelity.** Run Graphify on the eval repos, measure % of its
  code nodes that join cleanly to your chunks (§3.3). Below ~85%, fix the join rule before
  building `related` on it.
- **V4 (week 4–5): does the graph actually help?** A/B the graph boost and the `related`
  quality on the eval set. Ship whichever configuration measures better; be prepared to
  demote the graph to `related`-only. Honest negative results here are still resume material.
- **V5 (week 2 + week 7): embedding bake-off.** Same harness, 2–3 local models + one API
  model. Also measure index throughput (chunks/sec on your laptop CPU) and query latency —
  targets: full index of 50k LOC under ~15 min cold, query under 500 ms warm.
- **V6 (week 6): skill ergonomics.** Watch a real agent session use the skill on a repo it
  hasn't seen. Agents misuse CLIs in predictable ways (wrong cwd, ignoring `--json`); fix the
  SKILL.md wording, add `--repo`, and make error messages agent-legible.

---

## 8. Phased roadmap (12 weeks, solo + agents)

| Week | Deliverable |
|---|---|
| 1 | Repo scaffold, result schema + tests, Python chunker, eval harness skeleton with ripgrep baseline. |
| 2 | SQLite store (FTS5 + sqlite-vec), local embedder, `index`/`query` end-to-end for Python. **Run V1/V2/V5 → GO/NO-GO.** |
| 3 | TS/JS chunking, identifier splitting, RRF tuning, snippets, template explanations, pretty CLI. |
| 4 | Graphify adapter + join (V3), `related`, graph boost, A/B (V4). |
| 5 | Incremental indexing, staleness detection, `status`/`doctor`, big-repo robustness (ignore rules, generated-code filters). |
| 6 | Skill packaging + installer, dogfood on your own repos daily (V6), fix what annoys you. |
| 7 | Embedding bake-off final (V5); `--enrich` only if V2 demanded it. |
| 8 | Polish, README + benchmark table + GIF, PyPI release. **v1 done.** |
| 9–10 | Buffer (something above will slip), then writeup: blog post with eval methodology + numbers. This is the recruiting artifact. |
| 11–12 | VS Code extension spike per §4.1 readiness conditions — only if v1 actually shipped. |

Rule for agent sessions: every week's work lands as reviewed diffs against tickets; no ticket
larger than one session. If a week slips, cut scope (languages, graph boost) — never cut the
eval harness or the schema stability.

---

## 9. Code structure

```
csearch/
├── pyproject.toml            # uv-managed; console_script: csearch
├── CLAUDE.md                 # this file
├── src/csearch/
│   ├── core/                 # THE ENGINE — must never import cli/ or skill/
│   │   ├── schema.py         # versioned pydantic result models (§2); golden-file tested
│   │   ├── config.py         # repo root, model id, paths; explicit, no cwd magic
│   │   ├── chunker/
│   │   │   ├── base.py       # Chunk dataclass + language registry
│   │   │   ├── python.py     # tree-sitter walkers per language
│   │   │   └── typescript.py
│   │   ├── index/
│   │   │   ├── store.py      # SQLite: tables in §3.1, migrations, meta
│   │   │   ├── embedder.py   # Embedder interface + local/API implementations
│   │   │   └── lexical.py    # FTS5 population, identifier splitting
│   │   ├── graph/
│   │   │   ├── provider.py   # GraphProvider interface (edges(), communities())
│   │   │   └── graphify_adapter.py   # ALL graph.json knowledge lives here
│   │   ├── search/
│   │   │   ├── retrieve.py   # dense + lexical candidate generation
│   │   │   ├── fuse.py       # RRF + graph boost
│   │   │   ├── expand.py     # related-locations from edges
│   │   │   └── explain.py    # matched_via → sentence templates
│   │   └── engine.py         # facade: index(repo), query(text) -> QueryResult
│   ├── cli/                  # thin typer app → core.engine; stdout=JSON/pretty, logs→stderr
│   └── skill/                # SKILL.md template + installer
├── evals/
│   ├── queries/              # per-repo YAML: {query, expected: [file, line_range], tags: [vocab_gap,...]}
│   ├── run_eval.py           # recall@k / MRR across engines incl. ripgrep baseline
│   └── REPORT.md             # generated; committed so progress is visible in git history
└── tests/
```

The one rule that protects the extension pivot: **`core/` has no I/O with humans.** It takes
paths and strings, returns schema objects. If a PR makes `core/` print, reject it.

---

## 10. First 5 implementation tickets (hand these to Claude Code / Codex verbatim)

**T1 — Scaffold + result schema.** Create the repo per §9 with uv, empty modules, CI running
pytest. Implement `core/schema.py`: `QueryResult`, `ResultItem`, `RelatedItem`, `IndexMeta`
pydantic models matching §2 exactly, with `schema_version="1.0"`. Add a golden-file test that
serializes a fully-populated `QueryResult` and compares against `tests/fixtures/result_v1.json`.
*Done when:* `uv run pytest` green; the fixture JSON validates against the §2 example shape.

**T2 — Python chunker.** `core/chunker/python.py`: tree-sitter parse → list of
`Chunk(file_path, start_line, end_line, kind, name, text, docstring, identifiers, content_hash)`
for functions, methods, classes, plus one module chunk (imports + module docstring). Split
chunks over ~1,500 tokens. Fixture: a deliberately nasty Python file (nested classes,
decorators, async, same-name methods in two classes) with exact expected spans asserted.
*Done when:* spans are exact (off-by-one here poisons everything downstream), hashes stable
across runs.

**T3 — Store + `csearch index`.** `core/index/store.py` creating the §3.1 tables (FTS5 +
sqlite-vec + meta), `core/index/embedder.py` with a `LocalEmbedder`
(sentence-transformers, model id recorded in meta) and a `FakeEmbedder` for tests.
`csearch index <path>` for Python files: chunk → embed → store, idempotent on re-run
(hash-based skip). Logs to stderr only. *Done when:* indexing the fixture repo twice embeds
zero chunks the second time; `csearch status` prints chunk/file counts.

**T4 — `csearch query --json`.** `core/search/retrieve.py` + `fuse.py`: embed query, top-40
cosine via sqlite-vec, top-40 FTS5 BM25 over split identifiers, RRF(k=60), top-5 →
`QueryResult` per schema with `matched_via`, template `explanation`, snippet (first 3 lines),
`open.vscode`. `related` empty for now; `no_confident_match` when best fused score < floor.
Pretty printer for humans, `--json` for machines. *Done when:* end-to-end on the fixture repo
returns schema-valid JSON and a natural-language query with no keyword overlap still surfaces
the right function via the vector leg (add this as a test with FakeEmbedder rigged, plus one
real-model smoke test marked slow).

**T5 — Eval harness.** `evals/run_eval.py`: reads `evals/queries/<repo>.yaml`
(`query`, `expected` file+line-range list, `tags`), runs ripgrep baseline / dense-only /
lexical-only / hybrid, computes recall@1/@5 and MRR overall and per-tag (`vocab_gap` tag
mandatory), writes `evals/REPORT.md` as a markdown table. Include one starter YAML with 10
queries against a public repo (e.g. a mid-size FastAPI app) so the harness runs in CI.
*Done when:* `uv run python evals/run_eval.py` produces the report; numbers land in the
README later, methodology lands here now.

---

## Appendix: positioning line for the README / resume

"Graphify turns your repo into a knowledge graph for agents — deterministically, with no
embeddings. csearch adds the layer it deliberately leaves out: local semantic retrieval with
ranked, explainable, jump-to-line results for the human who wrote (or vibecoded) the code.
No API key required. Benchmarked against grep, and it wins — here are the numbers."

## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

Rules:
- For codebase questions, first run `graphify query "<question>"` when graphify-out/graph.json exists. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).
