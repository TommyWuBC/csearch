# How other local code-search tools make indexing fast

Read-only source survey, 2026-11-25. Clones are in
`/private/tmp/claude-501/-Users-bwu-Repositories-csearch/a662cd93-9497-4ac9-b90b-d1a61a54ef6e/scratchpad/ext/<tool>/`
(paths below are relative to that tool's dir). Nothing was run. Speed-up and accuracy-risk numbers in the
ranked list are my estimates from the code and general knowledge, not measurements. "Vendor claim" means a
number the project's own docs state and I could not verify.

## Summary table

| Tool | Model (runtime) | Chunking | Embeds tests? | Parallelism | Incremental | Vendor index-time numbers |
|---|---|---|---|---|---|---|
| ColGrep (next-plaid) | LateOn-Code-edge 17M, ColBERT multi-vector, ONNX (ort), INT8 by default off-CUDA | tree-sitter function/method/class units, doc length 300 tokens | yes, demoted at query time | N ONNX sessions on CPU (cores, max 16), batch 1 each; 1 session on GPU/CoreML | mtime+size gate, then xxh3 | none for this model |
| grepai | nomic-embed-text via Ollama, 768-d | fixed 512 tokens / 50 overlap (AST optional) | yes, score x0.5 at query time | Ollama: sequential requests of 64; parallel workers only for OpenAI | mtime gate + sha256, fsnotify watcher | none |
| ck | bge-small-en-v1.5 (384-d), fastembed + ort ONNX | tree-sitter, ~400 tokens / 80 overlap | yes | files embedded sequentially; lexical-only path is rayon-parallel | blake3 per chunk, reuses embeddings | "~1M LOC in under 2 minutes" (vendor claim, see below) |
| claude-context | remote API (OpenAI 1536-d, Voyage, Gemini, Ollama) + Milvus/Zilliz | AST, 2500 chars / 300 overlap | yes | sequential, batches of 100 | Merkle DAG of sha256 file hashes, optional 5-min background sync | none |
| cocoindex-code | sentence-transformers; default arctic-embed-xs 22M; LateOn-Code-edge recommended | RecursiveSplitter 1000 chars / 150 overlap | yes | batching decorator, max batch 64, MPS in a subprocess | memoized per file and per embed call | 231 vs 7 chunks/s (vendor claim) |
| osgrep | granite-embedding-30m (384-d) plus mxbai-edge-colbert 17M int8, both ONNX | tree-sitter, <=2000 chars / 75 lines | skips fixtures/testdata/snapshots dirs; tests demoted at query time | worker pool, up to 4, 1 thread each, batch 24 | mtime+size+hash cache, chokidar watcher | none |

## ColGrep / next-plaid (lightonai/next-plaid)

- Model. Default `lightonai/LateOn-Code-edge`, 17M parameters, late interaction: one vector per token, not one per chunk
  (`colgrep/src/model.rs:5`, `colgrep/README.md:672-674`). Stored dim is 48 per the settings docs
  (`colgrep/README.md:446`), 128 is the ONNX-side default (`next-plaid-onnx/src/lib.rs:634`). The big model
  `LateOn-Code` is 137M (README:26).
- Runtime. ONNX Runtime through the `ort` crate. Weights ship as `model.onnx` (FP32) and `model_int8.onnx`
  (`colgrep/src/model.rs:12-18`). Default precision is INT8 off CUDA, FP32 on CUDA (`colgrep/README.md:349-356`);
  INT8 is described as ~2x faster (`next-plaid-onnx/src/lib.rs:30`).
- Chunking. Tree-sitter units (functions, methods, classes, constants, leftover module code), each turned into a
  structured text with signature, calls, variables, imports, then path tokens (`colgrep/README.md:630-670`).
  Document length is capped at 300 tokens, query at 48 (`next-plaid-onnx/src/lib.rs:628-633`); text is also cut at 8 KB
  of characters before tokenizing (`colgrep/src/embed.rs:5-10`). Long functions are truncated, not sliced.
- Skipped. Dirs: node_modules, vendor, third_party, external, target, build, dist, out, bin, obj, venvs, caches
  (`colgrep/src/index/mod.rs:3128-3165`). Files over 512 KB (`index/mod.rs:43`). Tests are embedded but demoted at
  query time unless the query mentions "test" (`colgrep/README.md`, "Demote test functions" in the search pipeline).
- Batching and parallelism. CPU default is several independent ONNX sessions, one thread each, batch size 1
  (`colgrep/src/config.rs:23-25, 60-64, 94-101`; comment: "batch_size=1 gives best performance with parallel
  sessions on CPU"). GPU default is 1 session, batch 64 (`config.rs:27-29, 92`). CPU path batches in input order with
  padding to the longest in the batch (`next-plaid-onnx/src/lib.rs:1161-1186`). The GPU path sorts by length and
  buckets into 32-token shapes with a token budget (`lib.rs:1188-1215`). Indexing is a staged pipeline joined by
  bounded channels so memory stays flat (`colgrep/src/index/mod.rs:258-270, 399-`, README:390-420).
  On macOS the "auto" indexing provider deliberately avoids CoreML and uses CPU, because CoreML "retains
  substantial per-shape state during bulk document encoding" (`index/mod.rs:346-350`, test at 5113).
  CoreML is still used for query encoding, with a persistent compiled-model cache dir (`next-plaid-onnx/src/lib.rs:471-508`).
- Incremental. Per file: nanosecond mtime plus size as a cheap gate, then xxh3 content hash only if the gate trips
  (`colgrep/src/index/state.rs:76-95, 162-177`; test at `index/mod.rs:4910`). Every search checks and updates first
  (`README:97`). Only changed files are re-encoded.
- Index fast now, upgrade later. Not really. First search builds the index (blocking). The Claude Code hooks only
  advertise colgrep when an index exists or the repo has under 5,000 code blocks, counted in under a second
  (`README:577`). That is a size gate for blocking first-run indexing, not a tiered index.
- Published numbers. Accuracy only: NDCG@10 on Semble's benchmark, LateOn-Code 0.859, potion-code-16M (Semble's
  static model) 0.853, LateOn-Code-edge 0.846 (`README:26-39`, vendor claim, H100 FP32). That puts a 17M and a 137M
  model within 1.3 points of each other and of a static model on that benchmark. The BEIR docs/s table
  (`/README.md:300-308`, 41-105 docs/s on H100) is for a different, larger model (GTE-ModernColBERT), so it says
  nothing about code indexing time.

## grepai (yoanbernabeu/grepai)

- Model. Default `nomic-embed-text` through Ollama, 768-d (`embedder/ollama.go:17-18`; `config/config.go:23-24`).
  Ollama serves it as a llama.cpp GGUF, I believe F16 (my knowledge, not in this repo). Alternatives: LM Studio,
  OpenAI, OpenRouter, others (`config.go:107`).
- Chunking. Default `fixed`: 512 tokens, 50 overlap, estimated by characters (`indexer/chunker.go:11-13, 66`;
  `config.go:406-410`). `ast` strategy (cAST split-then-merge) is optional (`indexer/chunker_ast.go:30`).
- Skipped. Ignore list: .git, node_modules, vendor, bin, dist, __pycache__, venvs, target, IDE dirs
  (`config.go:494-510`), plus .gitignore and .grepaiignore, 1 MB cap, binary detection, `.min.js`
  (`indexer/scanner.go:16-21, 209, 283`). Tests are indexed and penalized x0.5 at query time (`_test.`, `.test.`,
  `.spec.`, `/tests/`, mocks x0.4, fixtures x0.4, generated x0.4; `config.go:437-455`).
- Batching and parallelism. Ollama `/api/embed` with 64 inputs per request, sent sequentially
  (`embedder/ollama_batch.go:14-15, 45-53`). The `Parallelism` setting (default 4) is only wired to OpenAI
  (`embedder/factory.go:45`, `config.go:45, 586`). File scan/hash decisions and chunk preparation run on an errgroup
  (`indexer/indexer.go:147-148, 350-351`). Cross-file batching exists (`FormBatches`, `embedder/batch.go`), limited
  by count and estimated tokens.
- Incremental. mtime fast path against last index time, then sha256 content hash
  (`indexer/indexer.go:263-299`). `grepai watch` daemon with fsnotify and 500 ms debounce (`config.go:423`,
  `watcher/watcher.go`). Crash-window and branch-switch handling in tests.
- Tiering. None. Published index times: none found.

## ck (BeaconBay/ck)

- Model. Default `BAAI/bge-small-en-v1.5`, 384-d, 512 tokens, via `fastembed` on `ort` ONNX (`ck-models/src/lib.rs:25-35`;
  `Cargo.toml:64, 83`). Non-quantized enum variants are used (`ck-embed/src/lib.rs:207-215`). Also offered: MiniLM,
  nomic-v1.5, jina-embeddings-v2-base-code (768-d, 8192 tokens), mxbai-embed-xsmall (384-d, 4k).
- Chunking. Tree-sitter, with the target size tied to the model: ~400 tokens / 80 overlap for small models,
  1024 / 200 for the large-context ones (`ck-chunk/src/lib.rs:15-37`). Big chunks are strided with overlap.
- Skipped. .git, target, build, dist, node_modules, bin, obj, venvs, IDE dirs, tmp/temp
  (`ck-core/src/lib.rs:434-470`), plus .gitignore and .ckignore. No test skipping found.
- Batching and parallelism. With embeddings on, files are processed one after another "for memory efficiency", and
  each file's chunks are embedded in one call (`ck-index/src/lib.rs:354-363, 531-532, 1402`). So batch size is
  "chunks in this file", small for small files. Without embeddings (regex/BM25 index) files are processed with rayon
  `par_iter` (`ck-index/src/lib.rs:402`).
- Incremental. Best of the group: a blake3 hash per chunk (text plus surrounding trivia, hash version 2). When a file
  changes, old embeddings are loaded and any chunk whose hash matches is reused, only new chunks are embedded
  (`ck-index/src/lib.rs:133-152, 1180-1190, 1273-1296, 1361-1402`; stats `chunks_reused`, line 1758). README claims 80-90%
  cache hits on typical edits (vendor claim, `README:138, 389`).
- Tiering. Closest to a two-tier design: lexical/regex search needs no embeddings (`compute_embeddings=false`
  path, `ck-index/src/lib.rs:294-310`), and semantic/hybrid search builds embeddings on the first semantic query
  (`README:136`). Embeddings are not built in the background though.
- Published numbers (vendor claim). "~1M LOC in under 2 minutes", "sub-500ms queries" (`README:383-391`). I do not
  trust this for the embedding path: it embeds file by file with a 33M-parameter model on CPU, and the sentence does not say which
  mode it measured. The lexical path is the one that is parallel.

## claude-context (zilliztech/claude-context)

- Model. None local. OpenAI (default `text-embedding-3-small`, 1536-d), VoyageAI, Gemini, or Ollama
  (`packages/core/src/embedding/*.ts`, `openai-embedding.ts:13-14`). Vectors go to Milvus / Zilliz Cloud with hybrid
  dense plus BM25 sparse (`vectordb/milvus-vectordb.ts:476`). Not directly comparable: its speed is network- and
  quota-bound.
- Chunking. `AstCodeSplitter(2500, 300)`: 2500 characters, 300 overlap, LangChain splitter as fallback
  (`context.ts:157`).
- Skipped. Default ignores: node_modules, build dirs, caches, `*.min.js`, `*.min.css` (`context.ts:67-117`). Tests are
  not excluded.
- Batching. `EMBEDDING_BATCH_SIZE` env, default 100, awaited one batch at a time while files are read in order
  (`context.ts:859, 870-905`). Hard stop at 450,000 chunks (`context.ts:860`).
- Incremental. A Merkle DAG over sha256 of every file's full content, re-hashed on each sync, with the diff driving
  re-indexing (`sync/merkle.ts`, `sync/synchronizer.ts:35-42, 141`). Background sync is optional, default every
  5 minutes (`packages/mcp/src/sync.ts:10`, `config.ts:282`). No mtime gate, so a sync reads every file.
- Published numbers. "~40% token reduction at equal retrieval quality" (`README:515`, vendor claim). That is an agent
  token-use result, not index time.

## cocoindex-code and CocoIndex's code_embedding example (cocoindex-io)

- Model. Local sentence-transformers. Default `Snowflake/arctic-embed-xs` (22M, 384-d). Recommended tiers in
  `EMBEDDINGS.md`: LateOn-Code-edge 17M ("Crazy Fast, 231 cps"), LateOn-Code 149M ("7 cps"), CodeSearch-ModernBERT-Crow-Plus
  152M, harrier-oss-v1-270m (decoder, "3-10x slower per chunk on CPU"). The cps figures are vendor claims with no
  hardware or chunk size stated (the 33x gap for ~9x the parameters also suggests different conditions). The example
  uses `all-MiniLM-L6-v2` (`cocoindex/examples/code_embedding/main.py:44`).
- This is the closest match to csearch's stack: `model.encode` through sentence-transformers on Apple MPS
  (`cocoindex/python/cocoindex/ops/sentence_transformers.py`). Defaults: fp32, no max-length override, ST's own
  length sorting. Notable engineering:
  - Concurrent single-text calls are auto-grouped into batches of up to 64 (`@coco.fn.as_async(batching=True, runner=coco.GPU, max_batch_size=64)`).
  - On OOM it empties the accelerator cache and retries with half the batch (`RetryWithSmallerBatch`).
  - On Apple Silicon the model runs in an isolated GPU subprocess, with an MPS allocator low/high watermark of
    40% / 50% of the recommended working set, and the cache is released at the end of each index run
    (`EMBEDDINGS.md`, "CPU vs. GPU and Architecture"; `src/cocoindex_code/settings.py`, `EmbeddingSettings`).
- Chunking. `RecursiveSplitter`, language-aware, 1000 chars, min 250, overlap 150 (~300 tokens)
  (`src/cocoindex_code/indexer.py:22-24`). Smaller chunks than csearch by a wide margin.
- Skipped. Excludes: hidden dirs, `__pycache__`, node_modules, target, `build/assets`, dist, vendor
  (`settings.py` `DEFAULT_EXCLUDED_PATTERNS`), plus .gitignore and a `max_file_size`. Tests are included.
- Incremental. `process_file` is `@coco.fn(memo=True)`, so unchanged files are skipped, and `embed` is also memoized
  (`memo=True`) so identical text is not re-embedded. Daemon with a 180-minute idle timeout and keep-alive while an
  MCP client is connected (`settings.py` `DaemonSettings`).
- Tiering. None.

## osgrep (Ryandonofrio3/osgrep, public)

- Model. Two ONNX models run at index time on every chunk: `granite-embedding-30m-english` (384-d dense) and
  `mxbai-edge-colbert-v0-17m` int8 (48-d multi-vector, pooled 48-d copy stored)
  (`src/config.ts:5-6, 14-15`; `src/lib/workers/orchestrator.ts:112-118, 261-269`).
- Runtime. onnxruntime on CPU, 1 intra-op thread per worker (`workers/embeddings/granite.ts:11`, `colbert.ts:8`),
  tokens truncated at 256 (`granite.ts:121-122`), batch padded to longest in batch.
- Chunking. Tree-sitter, `MAX_CHUNK_CHARS` 2000, `MAX_CHUNK_LINES` 75 (`config.ts:16-17`).
- Skipped. Files with no grammar are skipped unless `--allow-fallback` ("Want faster indexing? Keep fallback disabled",
  `README:316`). Ignore list includes `**/fixtures/**`, `**/benchmark/**`, `**/testdata/**`, `__snapshots__`,
  lockfiles (`src/lib/index/ignore-patterns.ts:22-35`). Test/spec paths are downweighted at query time
  (`README:262`). 2 MB file cap (`config.ts`).
- Parallelism. Worker pool, `min(4, cores)` (`config.ts:9-15`), `EMBED_BATCH_SIZE` 24 (`config.ts:19`), file results
  flushed to LanceDB in batches (`syncer.ts:129-163`).
- Incremental. Per-file meta cache of hash, mtime, size (`src/lib/store/meta-cache.ts:7-9`). `osgrep serve` keeps the
  models and LanceDB in RAM and re-indexes on chokidar events (`README:154-160`). First search auto-indexes
  (`README:51`).
- Published numbers. None for indexing. README claims ~20% fewer LLM tokens and 30% speedup for agents (`README:65`,
  vendor claim).

## Cross-tool patterns

1. Nobody ships "static model now, transformer later". The nearest things are ck's lexical-only index (usable
   immediately, embeddings built on first semantic query), warm daemons (osgrep serve, cocoindex-code daemon, grepai
   watch), and ColGrep's size gate for blocking first-run indexing.
2. Everyone else uses a model of 17-137M parameters, truncates to 256-512 tokens (ColGrep 300, osgrep 256, ck 512,
   cocoindex ~300 tokens per chunk, grepai 512), and runs ONNX int8 or fp32 on CPU. csearch's 600M model at 1024
   tokens is 5-35x more parameters and 2-4x more tokens per chunk.
3. Tests are almost never dropped from the index. They are embedded and demoted at query time (ColGrep, grepai x0.5,
   osgrep). Only osgrep drops fixtures/testdata/snapshots. csearch can do better than all of them by not embedding them eagerly.
4. Incremental update has three levels: file mtime+size gate (ColGrep, osgrep, grepai), file content hash
   (all), chunk-level hash with embedding reuse (ck, cocoindex memoized `embed`). Only the chunk level makes a
   mass edit, branch switch, or rename cheap. claude-context re-reads every file every sync.
5. Parallelism is "N small ONNX sessions on CPU cores" (ColGrep, osgrep). For one GPU they all use a single session
   with big batches (ColGrep 64 with length bucketing, cocoindex 64 with OOM-halving). None of them uses
   batch 8 on a GPU.
6. On macOS, ColGrep avoids CoreML for bulk indexing and cocoindex isolates MPS in a subprocess. Both cite memory
   growth, so a long indexing run on the GPU path needs memory care.

## Ranked speed techniques for csearch

Speed-up is for cold indexing wall time, in my estimate, relative to today's fp32 / batch 8 / max length 1024 with
slices. Accuracy risk is relative to today's retrieval quality. All need to be measured with the existing eval; none of
these numbers come from csearch runs.

1. Do not embed test files eagerly (keep them in the lexical index, embed lazily). Speed-up 1.3-2x
   depending on how much of the repo is tests (typical repos are 25-50% test chunks; check yours). Accuracy risk:
   low for "where is X implemented" questions, high for "where is X tested". Mitigation: tests stay in FTS; embed
   them on first query that mentions test, or in the background. Precedent: everyone demotes tests, osgrep skips
   fixtures dirs. Likely the single best ratio of gain to risk.
2. Chunk-level embedding cache keyed on hash of (model id, template, chunk text), as in ck and cocoindex
   `embed(memo=True)`. Cold index: 0x (but also dedupes vendored or copied code, ~1.0-1.1x). Re-index after edits,
   branch switch, or reindex of a second checkout: 5-50x, near zero for unchanged repos. Accuracy risk: none if the key includes
   the prompt template and model version. This is the biggest win for "indexing takes minutes" in daily use.
3. fp16 (or bf16) on MPS. Estimate 1.3-2x for a 0.6B model on an M-series GPU (not in any surveyed tool; cocoindex
   and ColGrep keep fp32 on GPU). Accuracy risk: very low; check cosine of fp16 vs fp32 vectors above ~0.999 and
   run the eval once. Qwen3-Embedding uses a last-token pooling, so check padding side with fp16. (The sibling
   `speed.py` is already measuring this.)
4. Larger batches with length-sorted token-budget batching. Estimate 1.2-1.6x going from batch 8 to 32-64 (GPU
   under-occupied at 8). Precedent: ColGrep GPU batch 64 with 32-token shape buckets (`next-plaid-onnx/src/lib.rs:1188-1215`),
   cocoindex max batch 64 with halve-on-OOM. Accuracy risk: none (padding is masked). Use a token budget
   (e.g. batch x padded length) instead of a fixed count, and keep the OOM-halving retry.
5. Two-tier: instant lexical (FTS/BM25, already built) plus optionally a static embedding model (Semble's
   potion-code-16M is the reference point; ColGrep's README reports 0.853 vs 0.859 NDCG@10 against the 137M
   model on Semble's benchmark, vendor claim, and that benchmark is not your plain-English set), with the
   transformer filling in behind. Perceived speed-up: first usable search in seconds instead of 2-20 min.
   Total compute: slightly higher. Accuracy risk: only during the window before the transformer finishes; the
   user's 20-point lead would not be there yet. Needs "index state" plumbing (which chunks have transformer vectors,
   fall back per chunk) and a background worker; ck's lexical-only index shows the lexical half is easy. Best
   when combined with 1 and 2: embed non-test implementation chunks first, in order of query-likelihood, tests last.
6. Cut the work per chunk: lower max length (1024 to 512) and limit the 20-line slices to functions longer than
   some threshold, or slice instead of embedding the full body. Estimate 1.2-1.8x depending on the token
   distribution (attention is a small part at these lengths, so cost is roughly proportional to tokens). Everyone
   else truncates to 256-512 tokens. Accuracy risk: medium for long functions, which is exactly what slices are for.
   Measure on the long-function subset of the eval before shipping.
7. Smaller model, either everywhere or as a first tier. 17M (LateOn-Code-edge), 30M (granite), 33M (bge-small), 137-161M
   (nomic, jina-code) would be 5-30x less compute, but ColGrep's one is multi-vector, so it needs its own index and
   scoring code (a big change). Dense small models (bge-small, granite) are a drop-in. Accuracy risk: high and
   unknown; the 20-point lead over Semble suggests the model matters on plain-English questions. Test on your eval
   before deciding; use as tier 1 in the two-tier design rather than as a replacement.
8. int8 quantization / ONNX / CoreML for the 0.6B model. Estimate 0.8-1.5x vs fp16 MPS, with lots of engineering.
   Tools use ONNX int8 because their models are tiny and run on CPU. ColGrep avoids CoreML for bulk indexing on macOS
   because of memory growth (`colgrep/src/index/mod.rs:346-350`). Dynamic int8 on a decoder-style 0.6B model
   typically costs accuracy. Skip unless 3 and 4 fall short.
9. Overlap the stages: parse and chunk files on CPU workers while the GPU embeds (ColGrep's bounded-channel pipeline,
   grepai's errgroup, osgrep's pool). Estimate 1.05-1.2x, only if chunking is not already negligible next to the
   embedding. Accuracy risk: none. Keep queues bounded.
10. Memory hygiene on MPS: empty the cache on OOM and between runs, optionally run the model in a subprocess
    (cocoindex). Not a speed-up by itself; it prevents slowdowns and crashes on long runs at larger batch sizes.

Not worth it: Matryoshka dimension truncation (reduces storage and search cost, not encoding cost), ColGrep's
embedding pooling (also post-encode), a client-side thread pool on one GPU (ColGrep uses 1 session on GPU for this reason).

Suggested order: 1 and 2 first (no accuracy risk, the first measurable gain), then 3 and 4 together (one afternoon of
measurement), then 5 if cold-start time still matters, then 6 only after checking the long-function eval subset.

## Not checked

- No tool was run, so every throughput number above is either a vendor claim or my estimate.
- I did not read ColGrep's pooling/PLAID code, grepai's RPG feature, or each tool's search side beyond test demotion.
- Hugging Face model cards (LateOn-Code-edge ONNX config, nomic GGUF quantization in Ollama) were not fetched; the
  Ollama F16 point is from memory.
