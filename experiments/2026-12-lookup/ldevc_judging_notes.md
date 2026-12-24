# ldevc pooled judging notes (Claude, 2026-12-06)

C1 (LOG 2026-12-06): new top-1s of the context variant, judged blind with the 2026-12-05 procedure (30-line previews,
full source before rejecting a truncated unit, uncertain kept separate). Units already judged for the same title
question are inherited (`pool.judged`). One line per non-obvious decision.

## Batch 1
- accept httpx ByteStream (the bytes path: whole body yielded at once, vs IteratorByteStream's chunks); httpx
  BaseClient (class of gold _merge_url); trl RLOOTrainer (class of gold __init__); fastapi get_dependant (routes each
  parameter: special types via add_non_field_param_to_dependency, otherwise it becomes a query/body field, which is
  why an unannotated websocket parameter fails; full source read).
- uncertain trl GRPOTrainer._compute_loss and gspo_token GRPOTrainer._compute_loss: same per-token k3 estimator in
  another trainer; the asker's link (removed) and the gold point at PPO.
- reject trl GRPOTrainer.__init__ (sets up colocate TP groups; the weight gather/load is in _move_model_to_vllm;
  full source read), hono Hono/this[method] (routes registered as given; the 404 comes from compose dispatch),
  tanstack QueryObserverOptions (type declaration), unwrap_model_for_generation (generic helper).

## Batch 2
- accept autogen GroupChat and llama_index RagDatasetGenerator (classes of gold methods); xarray
  calculate_dimensions (ds.dims order = first appearance across variables, which is why transpose leaves it).
- reject xarray Variable (no attrs override; the None -> {} getter is in NamedArray; full source read), xarray
  open_dataset (per-file chunking is visible only in open_mfdataset), poetry BuildHandler (calls the gold
  isolated_builder), zustand devtoolsImpl/setStateFromDevtools (pass replace through), llama_index
  MetadataAwareTextSplitter/TextNode (splitting and templates; the all-keys choice is in the generator).

## Batch 3
- accept llama_index CondenseQuestionChatEngine.chat (always condenses via the gold, then queries with the condensed
  question), CitationQueryEngine._query (citation nodes, then synthesis; sync twin of the gold path),
  HuggingFaceEmbedding._get_query_embedding (embeds with prompt_name="query", the query_instruction set in the gold).
- uncertain llama_index Ollama.metadata (shows why Ollama reports is_chat_model=True; the meaning lives in
  LlamaCPP.chat), OpenAI._get_client (the asker's own starting point; the answer is the Groq wrapper).
- reject vllm SpecDecodeWorker and RejectionSampler (produce, not remove, -1 tokens; full source read), sympy
  horner (expression rewriting, not Poly evaluation), llama_index Workflow (not the gold's class), supabase
  AvatarDropdown (another app), sphinx Field (generic doc-field class).

## Batch 4
- accept vllm MLACommonBackend.get_kv_cache_shape (one latent cache, no K/V split) and MLACommonImpl.forward
  ("write the latent and rope to kv cache"; full source read); CuMemAllocator (class of gold sleep);
  Qwen2VLProcessingInfo.get_max_image_tokens (tokens for the image size with most features: the 16384);
  Scheduler._schedule_prefills (emits both "prompt too long" limits, incl. the block_manager capacity case the
  maintainer explains; full source read); InputMetadata.__init__ (BlockDiagonalCausalMask from prompt lengths, the
  splitting the maintainer describes); UniformTypeKVCacheSpecs.page_size_bytes (method of gold class; sums all
  layers); Scheduler.schedule (assembles each step's batch); _prepare_seq_groups (per-request seeded generator: the
  request-level half of the answer, as with Trainer.evaluation_loop on ltest); _sample_with_torch (RANDOM_SEED passes
  per-group generators, RANDOM does not; full source read).
- reject vllm Worker.sleep (calls the allocator), MultiModalProfiler (generic profiler; the question is Qwen2-VL),
  get_max_tokens_per_item (pass-through to get_max_image_tokens), Scheduler class (not the gold's class), LLM class
  (seed docstring only).

## Fairness re-judgment of the title variant (not blind: these are U's 13 rejected title-only answers)
Written to `pooled_ldev_rejudge_2026-12-06.jsonl` (original `pooled.jsonl` untouched). Same procedure as above.
- now accept vllm DeepseekV2MLAAttention (comment about the compressed latent cache ~100 lines into the class: the
  Codex audit case 16), poetry IsolatedBuildBackendError.generate_message (captured output is shown only when the
  build fails: half of the maintainer's answer).
- now uncertain hatch `new` (the asker's starting point; the bug is in migrate), vllm v1 FlashAttentionImpl.forward
  (v1 vs the asker's v0), vllm MultiModalProfiler.get_mm_max_tokens (generic profiler for a Qwen2-VL question),
  vllm Scheduler.__init__ (defines prompt_limit, the other limit; the maintainer explains the block-manager one).
- still reject the other seven.
- Not re-judged: title-side answers that were accepted under the old procedure; some (e.g. llama_index OpenAI._chat,
  the asker's own starting point) might be uncertain under the new one, which would lower the title-side score
  (widening the gap); the context side inherits the same old judgments for shared units, so the net effect is unknown.

## O3b (offline local pick) new ldev top-1s (2026-12-07, same procedure)
- accept httpx BaseClient, fastapi ModelField, immich MediaService, vllm CacheEngine (classes of gold methods);
  vllm set_random_seed (system-level half of the seed question, like _prepare_seq_groups for the other half).
- uncertain vue-query useBaseQuery suspense (Vue integration; the maintainer answers for React).
- reject the rest (other classes/backends/components, callers, config and data holders).

## D1 (offline first stage, AI picks) new ldev/ldevc top-1s (2026-12-08, same procedure)
- title: accept trl GRPOTrainer (class of gold), vllm FlashAttentionImpl.forward (passes the one fa_version to both
  prefill and decode calls; full source scanned); uncertain httpx multipart DataField.__init__ (the other form
  encoding), pydantic mypy plugin add_initializer (another way to expose __init__ to a type checker), hatch
  Project.initialize (the other `--init` branch), llama_index Triton StreamingResponseGenerator.__next__ (another
  provider); reject test, _requires_isolated_build, base_env_name (pass-through), TextNode.get_metadata_str (as
  before), generic token generator, Worker.max_model_len.
- full question: accept MultiStepOutputProcessor (class of gold), Qwen2VLProcessingInfo.get_image_size_with_most_features
  (the image size behind the 16384, like get_max_image_tokens), PagedAttention.multi_query_kv_attention (applies
  the per-prompt attn_bias: the splitting); reject EditableBuilder._setup_build, EnvManager.get (caller; full
  sources scanned), DocFieldTransformer.

## R90 F1/F2 new ldevc top-1s (2026-12-19, same procedure)
- accept xarray _chunk_ds (applies `chunks` to one opened file's dataset: why open_mfdataset chunks per file; full
  source read), llama_index OpenAI (class of gold _prepare_chat_with_tools).
- uncertain axios defaults.transformRequest (an isFormData(data) check on request data, but serialization, not the
  let-the-browser-set-Content-Type logic the maintainer links; the asker's screenshot is missing); trl
  DPOTrainer.concatenated_forward (IRPO is DPO's rpo_alpha, so it is the asked component, but the maintainer and the
  asker's variable name point at ORPO).
- reject axios utils export object (data listing), xarray DatasetCoordinates.dims (accessor), poetry
  IsolatedEnv.install (buffers installer output; the build hooks run with quiet_subprocess_runner in the gold; full
  sources read), sphinx DocFieldTransformer._transform_step_1 (generic field processing).

## R90 G1/G2 new ldevc top-1s (2026-12-21)
- accept httpx ByteStream.__iter__ (the yield of the accepted ByteStream). uncertain zustand useStore overload
  signature (sits on the gold, no body: as jotai useAtomValue). reject Hono.constructor (registers routes; the 404
  comes from compose's dispatch), llama_index MetadataAwareTextSplitter._get_metadata_str (splitter helper, not where
  the generator adds metadata).
- reject vllm SamplingParams.from_optional (E1; constructor that stores the seed; neither use of the seed).
- R90 O1 (2026-12-24): reject xarray Variable.encoding (the sibling property for encoding, not attrs).
