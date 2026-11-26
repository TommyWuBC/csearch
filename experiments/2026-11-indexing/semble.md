# How Semble indexes a repo in about 1 second

Source read: `/private/tmp/claude-501/-Users-bwu-Repositories-csearch/a662cd93-9497-4ac9-b90b-d1a61a54ef6e/scratchpad/ext/semble` (commit 24ce4eb, installed version 0.7.3). Paths below are relative to `src/semble/`.
README and benchmark claims are marked "(claimed)". Everything under "Measured" I ran myself.

## 1. Pipeline, step by step

1. **Cache check first** (`index/index.py:158`, `cache.py:131`). `get_validated_cache` walks the tree, stats every file and compares mtime_ns against the manifest in `metadata.json`.
   - If every file matches, the whole index is loaded from disk and nothing is rebuilt.
   - Cache key is sha256 of the resolved repo path (`cache.py:27`). The cache lives in the OS cache dir (`~/Library/Caches/semble` on macOS).
2. **File walk and filtering** (`index/file_walker.py`).
   - A hand-written recursive `os.scandir` walk that skips symlinks.
   - Hard-coded ignored dirs: `.git`, `node_modules`, `.venv`, `venv`, `dist`, `build`, `__pycache__`, `.next`, `.cache` and similar (`:15-35`).
   - Nested `.gitignore` plus `.sembleignore` files, applied per directory (`:38-50`).
   - Extension whitelist (`index/files.py`): about 270 extensions mapped to languages. Default content is CODE only. Docs, config and data (json, csv, yaml, md) are excluded unless requested. Anything unlisted is never read.
   - Files over 1 MB are skipped (`MAX_FILE_BYTES`, `files.py:8`). Files under 128 bytes that are blank are skipped (`:491`).
   - There is no minified/generated/lockfile heuristic beyond the extension list, the dir list and the 1 MB cap.
3. **Staleness filter** (`index/create.py:193-198`). Each file is stat'ed once (`_stat_files`). A file is "stale" only if it has no manifest entry or its `mtime_ns` differs. Only stale files are read, chunked, tokenized and embedded. There are no content hashes, only mtime.
4. **Chunking** (`chunking/chunking.py`, `chunking/core.py`). Tree-sitter, but only as a splitter.
   - Target is 750 characters per chunk (`_DESIRED_CHUNK_LENGTH_CHARS`, `chunking.py:12`). My measurement gives an average of about 550 chars (about 150 tokens), so most chunks are tiny.
   - Algorithm (`core.py:68-121`): recurse the parse tree. A node longer than 750 chars is split into its children. Consecutive small siblings are greedily packed up to 750 chars. A final pass merges adjacent chunks up to 750 (`:38-65`).
   - There is no symbol or name extraction, no docstring handling and no "one function per chunk" rule. A chunk is just a span of source, so it can start mid-class or hold several small functions.
   - Fallback: if the language has no grammar, it falls back to line-greedy packing at 750 chars (`chunk_lines`, `:124`).
   - Grammars come from the `semble-grammars` wheel (precompiled, about 270 languages).
   - Line numbers are computed by bisecting newline offsets (`chunking.py:27`).
5. **BM25 tokenization** (`tokens.py`, `index/sparse.py`).
   - A regex pulls out identifiers. Each is split on camelCase or snake_case, and the compound original is kept alongside its parts.
   - `enrich_for_bm25` appends the file stem twice plus the last 3 directory names to every chunk before tokenizing (`sparse.py:18-29`). This is cheap path-aware lexical matching.
6. **BM25 index** (`index/bm25.py`). A custom numpy CSR-style inverted index (postings sorted by term, `offsets/docs/tfs/doc_lengths` arrays).
   - Documents are buffered in a `Counter` per chunk, then `set_doc_order` builds all postings in one vectorised pass (`:49-78`).
   - It supports `add_document` and `remove_document`, so incremental updates just patch postings.
   - It is persisted as a single `index.npz`. K1=1.5, B=0.75.
7. **Embeddings** (`index/dense.py:52`, `index/create.py:226-229`).
   - New chunks are accumulated and embedded in batches of 1024 (`_EMBED_BATCH_SIZE`). The call is `model.encode(texts, use_multiprocessing=False, max_length=None)`.
   - There is no truncation, so the whole chunk is embedded.
   - Per chunk, model2vec does exactly this (`model2vec/model.py:457-484`):
     1. A Rust `tokenizers` WordPiece tokenize of the batch.
     2. A fancy-index lookup of each token id in a 62,500 x 256 table.
     3. A mean over tokens. For models with `weights`, a per-token scalar is applied before the mean.
     4. L2 normalize.
   - There is no attention, no positional encoding and no matmul against any weight matrix. Cost is tokenization plus a gather.
   - The int8 table is promoted to float32 on output (`:461`).
8. **Vector "index"** (`dense.py:61`). `SelectableBasicBackend` wraps the (N, 256) float32 matrix and does brute-force cosine: `query @ M.T`, then `argpartition`. There is no ANN structure and no HNSW. At 10k chunks this is about 1 ms.
9. **Storage** (`index/index.py:383-408`). Four files in `<cache>/<sha256(path)>/index/`:
   - `chunks.json`: chunk text, path and lines, written with orjson.
   - `bm25_index/index.npz`.
   - `semantic_index/vectors.npy`: a raw float32 matrix.
   - `metadata.json`: model name, chunk size, cache version, and the manifest `{path: {mtime_ns, start, count}}`.
   - On umami (10k chunks) this is 21 MB total: 7.1 MB chunks, 4.1 MB BM25, 10.3 MB vectors. The save took 18 ms.
   - A model name, chunk-size or cache-version mismatch forces a full rebuild (`cache.py:98-110`).
10. **Incremental re-index** (`create.py:200-247`, `cache.py:167-207`).
    - Load the previous chunks, vectors and BM25.
    - For unchanged files, slice their chunks and vector rows from the previous index (zero compute).
    - For changed files, remove the old postings (`_reindex_file`) and add the new ones, then re-embed only the new rows.
    - If the layout is unchanged it reuses the old vector matrix in place (`:239-241`). Deleted files have their postings removed.
11. **Parallelism**: minimal.
    - Only chunking plus BM25 tokenization (`_chunk_file`, `create.py:63`) can run in a `ProcessPoolExecutor` (spawn context).
    - It only activates with `SEMBLE_INDEX_WORKERS>0` and at least 200 stale files (`:40`). The CLI and MCP entry points set it to 4 (`cli.py:112`). The Python API leaves it at 0.
    - Results stream in order with at most 256 files in flight (`:42`, `:99-104`).
    - Embedding is single-process (`use_multiprocessing=False`). The BM25 merge is in the main process.
    - Walk, stat and read are serial.

## 2. Measured time per stage

Setup: Apple M5 (10 cores), single process, warm OS file cache, `HF_HUB_OFFLINE=1`.
- **Model caveat:** Semble's default `minishlab/blink-code-16M-int8` is not in the local HF cache, so I used `minishlab/potion-code-16M-v2`. Both are 16M-parameter, 256-dim static models, so the cost profile is identical in kind.
- **Method:** I called Semble's own functions stage by stage with `perf_counter`. The script is in the session scratchpad, not in the repo.

| Stage | fastify (301 files, 81k LOC, 4,218 chunks) | umami (1,585 files, 188k LOC, 10,036 chunks) |
|---|---|---|
| model load | 242 ms (first load) | 117 ms |
| walk | 13.5 ms | 59 ms |
| stat plus status | 3 ms | 12 ms |
| read files | 25 ms | 85 ms |
| tree-sitter chunking | 168 ms | 406 ms |
| BM25 tokenize | 89 ms | 208 ms |
| BM25 build | 44 ms | 117 ms |
| embed all chunks | 170 ms | 363 ms |
| vector matrix wrap | 1 ms | 5 ms |
| **Total, excluding model load** | **513 ms** | **1,256 ms** |

- Chunk sizes: 548 chars average on fastify, 565 on umami.
- The embed cost is about 36 to 40 microseconds per chunk.
- Embedding is only 28 to 33% of the total. Chunking is about 32 to 33%. BM25 tokenize plus build is about 25%. Python text work dominates, not the model.
- End-to-end via `SembleIndex.from_path` on a scratch copy of umami (10,036 chunks):
  - Cold build: 1,419 ms, plus 18 ms to save.
  - Warm cache hit: 63 ms to load, then a query in 1.1 ms (6.8 ms for the first query).
  - After touching 1 file: 81 ms to rebuild incrementally, plus 16 ms to save.
- Claimed in the README and benchmark (`benchmarks/README.md:16-28`): about 207 ms average index, 0.73 ms query p50, versus CodeRankEmbed at 116 s (137M-param transformer). That is about 560x faster.
- Context for our numbers: our 2 to 20 minutes for similar-sized repos is roughly 100 to 1000x slower than the 0.5 to 1.3 s I measured. That gap is nearly all the model, not the surrounding pipeline.

## 3. The model

- **Default:** `minishlab/blink-code-16M-int8` (`utils.py:8`). Overridable with `SEMBLE_MODEL_NAME`, which must be a Model2Vec-format model. It is downloaded once from the HF Hub, then cached.
- **Architecture** (HF model card, fetched): a single 62,500 x 256 token embedding table, 16.0M parameters, mean pooling, no transformer layers.
  - Size is about 16 MB in int8, 4x smaller than float32.
  - The card says int8 "scores almost the same" as float32. It gives no number.
  - Vocabulary is an uncased WordPiece tokenizer trained on 1.2M CornStack texts plus 4.1M CoIR train texts.
  - It has no practical sequence limit.
- **Training / distillation** (card; the earlier `potion-code-16M-v2` card in our local HF cache tells the same story):
  1. Distill the teacher `nomic-ai/CodeRankEmbed` (137M-param transformer) with Model2Vec: embed each vocab token through the teacher, PCA to 256 dims, SIF-weight.
  2. Tokenlearn: re-fit the table against 1.2M CornStack documents and queries as embedded by the teacher.
  3. Contrastive fine-tune: 3 epochs, batch 4096, lr 0.05, on 4.5M triplets (coir-train-hard-negatives 2.09M plus cornstack-hard-negatives 2.4M), with in-batch plus one hard negative. Test-overlap triplets were removed.
  4. Weight-average: 20% tokenlearn plus 80% contrastive.
- **Training languages:** CornStack covers 6 languages (Python, Java, JavaScript, Go, PHP, Ruby).
- **License:** the model is MIT, Semble is MIT, and CodeRankEmbed is MIT.
- **Cheap upgrade path:** the teacher is a distilled-from model, so Model2Vec could in principle distil from a different, stronger teacher. We should not need that to take the speed tricks.

## 4. Which tricks transfer to us, and which are purely the static model

### Purely from the static model (cannot be copied without it)
- The 36 microsecond per-chunk embed cost. Mean-of-lookups cannot be reproduced by any transformer. A 0.6B model needs roughly 10^8 to 10^9 FLOPs per chunk.
- Ignoring chunk length. Embed cost is linear and tiny, so Semble does not truncate and does not care about 150-token versus 500-token chunks. Our transformer pays quadratic attention and a 512 to 32k context limit.
- Brute-force cosine over a raw float32 matrix with no ANN. That works anywhere at this chunk count, with any model, so it is not model-specific.

### Copyable with any model (these are Semble's actual speed discipline)
1. **Skip by default, aggressively.**
   - Index CODE only. Docs, config and data are opt-in.
   - Extension whitelist, 1 MB file cap, blank-file skip, hard-coded junk dirs, gitignore and `.sembleignore`.
   - This directly shrinks the number of chunks we send to the transformer. Check what our walker admits versus theirs.
2. **mtime-based incremental, per file, with vector row reuse.**
   - The manifest stores `{mtime_ns, chunk start, count}` per file.
   - Reuse vectors by slicing. Re-embed only changed files' chunks.
   - The cache hit path costs a stat per file plus loading three arrays, about 63 ms at 10k chunks.
   - For us this is the single biggest win on re-runs, since a 20-minute cold index becomes a roughly 1 to 10 s update.
   - A content-hash tiebreaker could be added where mtime changes but bytes do not (git checkout); Semble does not.
3. **Persistent per-repo cache keyed by repo path plus model, chunk size and format version**, with a clean "settings changed, rebuild" rule (`cache.py:98-110`).
4. **Flat numpy persistence.** `vectors.npy`, BM25 `.npz` and orjson chunks, with no database. Loads in tens of ms. A float32 10k x 256 matrix is only 10 MB. Our 1024-dim Qwen vectors would be about 40 MB for the same repo, still fine.
5. **Chunk size is not a speed lever for Semble, but is for us.**
   - At 750 chars (about 550 average), Semble chunks are about 150 tokens.
   - For a transformer, cost is roughly proportional to total tokens (plus padding), so total corpus tokens matter. Fewer, larger chunks do not reduce total tokens, but they do cut per-chunk overhead and padding waste.
   - Length-sorted batching and bucketing matter much more for us.
6. **Batching and streaming.** Accumulate 1024 new chunks, then embed once (`create.py:226`). Model2Vec also buckets same-length id lists in numpy. We should sort chunks by token length before batching so padding is minimal.
7. **Parallelise the CPU-bound pre-embed work.** Chunking plus tokenization runs in 4 spawn processes with a bounded in-flight queue (`create.py:86-106`). That is about 65% of their non-embed time. For us the transformer dominates, so parallelising chunking matters less, but it can overlap with GPU or CPU embedding (pipeline the two).
8. **Lazy or deferred embedding.** Semble does not do this, but the architecture suggests it. BM25 is ready in under 1 s, so we could serve lexical results immediately and backfill dense vectors in a background process. This is our idea, not a Semble feature.
9. **Cheap lexical enrichment instead of heavy summaries.** Splitting identifiers (keeping the compound token) and appending file stem x2 plus the last 3 dir names to BM25 text costs nothing and helps path-style queries.
10. **MCP staleness cooldown** (`mcp.py:35`): do not re-validate sooner than 3x the last build's duration. This is relevant if we expose a long-lived server.

### Not copyable and we should not want
- Dropping tree-sitter-aware semantic units. Semble's chunks are size-driven spans, not functions. That is fast and simple, but it loses symbol boundaries. csearch's function-level chunks are likely better for jump-to-line, but produce more or uneven chunks.

## 5. What the ranking does to compensate for the weaker model

All in `search.py` and `ranking/`. The benchmark ablation (`benchmarks/README.md` ablations) shows the ranking stack is worth more than the model.

| Config | NDCG@10 raw | NDCG@10 with ranking |
|---|---|---|
| BM25 alone | 0.687 | 0.838 |
| blink-code-16M-int8 alone | 0.651 | 0.817 |
| hybrid (BM25 + blink) | n/a | **0.850** |

(`benchmarks/README.md` ablation table; claimed by the authors.)

Takeaways: the ranking layer adds about 0.15 to 0.17 NDCG to either retriever. The dense model adds only about 0.012 on top of BM25-plus-ranking.

Ranking signals, in pipeline order:
1. **Over-fetch** `top_k*5` candidates from each retriever (`search.py:96`).
2. **RRF** with k=60 on each list, then a weighted blend (`search.py:14-19`, `:104-109`).
3. **Adaptive alpha** (`ranking/boosting.py:81-82`, `:150`):
   - A regex classifies the query as a symbol (CamelCase, snake_case, `::`, `.`, leading `_`, starts uppercase) or natural language.
   - Symbol queries get alpha 0.3 (BM25-heavy). Natural language gets 0.5.
4. **Definition boost** (`:173-190`, `:~215-240`):
   - For symbol queries, any chunk containing `class|def|func|function|struct|trait|interface|fn|CREATE TABLE...  <Symbol>` gets +3x the top score. A file stem that matches the symbol gets another 1.5x.
   - Non-candidate chunks in stem-matching files are pulled in even if neither retriever returned them. That is a recall injection from a cheap regex scan of all chunks.
5. **Embedded-symbol boost for NL queries**: a camelCase or PascalCase token in a natural-language query triggers the same definition boost at half strength (`boosting.py:~245`).
6. **File-stem and parent-dir keyword boost** for NL queries (`_boost_stem_matches`, `:~290`). Stop words are dropped, and prefix overlap of 3+ chars is allowed. The boost is `max_score x match_ratio`.
7. **File coherence boost** (`boost_multi_chunk_files`, `:117`): the top chunk of each file gets +20% of the max score times that file's share of candidate mass.
8. **Path penalties** (`ranking/penalties.py`): tests and test dirs x0.3, compat/legacy x0.3, examples/docs_src x0.3, `__init__.py` x0.5, `.d.ts` x0.7. These are multiplicative and compound.
9. **File saturation decay**: the second and later chunks from one file are halved per extra chunk (`:~118`). This gives result diversity, so one file does not fill the top 5.
10. **Penalties skipped when alpha is 1.0** (pure semantic). This applies only to the explicit-alpha case.

## What Semble gives up (accuracy)

- **Headline claim:** NDCG@10 0.850 versus 0.839 for CodeRankEmbed (137M), averaged across 1,251 queries over 63 repos in 19 languages (`benchmarks/README.md:14-28`). Per language, CodeRankEmbed wins on 9 of 19, notably cpp, zig, javascript, kotlin and haskell. Semble wins big on go (0.902 vs 0.713) and rust (0.842 vs 0.754).
- **Caveats on that headline:**
  - The queries and relevance labels were generated by Claude Sonnet 4.6 and judged by the same model (benchmarks README, "Dataset"). The labels favor lexical and name-overlap-style evidence, which is exactly what BM25 plus path boosts exploit.
  - The set is dominated by queries that name concepts, with symbol queries at 16% and architecture queries at 27%. The weakest category for Semble is architecture (0.797 against 0.842 for semantic and 0.951 for symbol).
  - It compares against CodeRankEmbed with no BM25 or reranking (dense only), so the comparison is hybrid-plus-heuristics versus a bare dense model.
- **Raw model quality is weak** (model cards):
  - CoIR nDCG@10: blink-code-16M 46.8 versus CodeRankEmbed 59.1 (the potion v2 card). Even potion-v2 is below plain BM25 on several sub-tasks.
  - Raw blink alone: 0.651 on their benchmark, versus 0.687 for plain BM25 raw. The dense side is, by itself, no better than BM25.
  - The speed trade is therefore real: the semantic part is much weaker, and the ranking heuristics paper over it.
- **Specific gaps we should expect** (inferred from the code, not measured):
  - Pure vocabulary-gap queries, such as "where do we validate the checkout form" when the code says `checkFields()`, depend entirely on the 16M static table. Mean pooling is order-blind and has no cross-token context, and CornStack coverage is 6 languages (TypeScript and C# are absent from CornStack; the CoIR train split may cover some). Expect this class to be Semble's weak spot and where a real transformer still wins.
  - Chunks are size-cut spans without symbol names, so the result shows a code span, not "the function `checkCheckoutFields`".
  - Test files are pushed down by a x0.3 penalty even when the user is asking about tests.
  - No staleness detection beyond mtime, and no content hash.
- **I did not measure Semble's accuracy myself.** I only timed it. The numbers above are the authors' claims plus the model cards.

## Bottom line for csearch

The full pipeline costs about 0.5 to 1.3 s per 80k to 190k LOC. Embedding is about 30% of that. The rest is Python text work (chunking, BM25), which csearch also pays, so we cannot hope to go below roughly 1 s. The 100x to 1000x gap is the transformer.

Without changing models, the realistic wins are:
1. Per-file mtime plus vector-reuse incrementality, so a cold index happens once per repo.
2. A strict skip list (code-only, extension whitelist, 1 MB cap, junk dirs).
3. Length-sorted batching.
4. Overlapping chunking with embedding.
5. BM25-first serving with dense vectors backfilled.

A second lever worth testing is Semble's ranking stack on top of our hybrid. It is worth more in their ablation than the dense model, and it costs nothing at index time.
