# ltest pooled judging notes (Claude, 2026-12-05)

Procedure: LOG.md 2026-12-05 predeclaration. Cards are blind (system hidden). One line per non-obvious decision;
plain rejects (wrappers, consumers, unrelated code) are not listed. Applying rule (a): full source was read whenever
the unseen lines could contain the asked-about behaviour; a rejection that rests on the unit's kind or component
(type declaration, other client/server side, other backend) does not depend on unseen lines.

- Uncertain = the candidate holds the same mechanism on the other side of a pair the title does not distinguish
  (aiohttp client vs server WebSocket receive; Haystack in-memory vs Elasticsearch store), or it is the code the
  asker already read when the maintainer placed the answer elsewhere.

## Batch 1
- accept textual ScrollBar._on_mouse_move: implements the drag that moves the scrollbar.
- accept aiohttp ClientWebSocketResponse (class of gold method receive); astropy UnitBase (class of gold _hash).
- accept aiohttp ClientRequest.update_content_encoding: decides what `compress` values mean (True -> deflate, str).
- accept haystack EmbeddingRetriever._preprocess_documents: same class as gold; concatenates embed_meta_fields.
- uncertain aiohttp client receive (gold server receive) and server receive (gold client receive): same autoping /
  heartbeat-reset mechanism, other side.
- uncertain haystack InMemoryDocumentStore.__init__: has bm25_parameters (k1, b); maintainer says it depends on the
  store and answers for Elasticsearch.
- uncertain directus sanitizeQuery: literally the QUERY_LIMIT_* handling when sanitizing; maintainer says the
  default is applied in getDBQuery instead.
- reject astropy Table.add_index (passes unique through; full source read), astropy _get_download_cache_loc
  (download cache dir creation, not the custom-path check; full source read), UnitBase.__hash__ (returns _hash),
  angular ToSignalOptions (type declaration).

## Batch 2
- Classes: accepted only when the gold is one of their methods (2026-12-01 clause). A class that merely contains an
  acceptable non-gold method is rejected (eslint LintResultCache, MistralAttention), a strict reading.
- accept eslint needsReprocessing (mirrors lintFile's reprocessing under --fix) and
  LintResultCache.setCachedLintResults (results with fixes applied are not cached; everything else is).
- accept accelerate PartialState: defines `_shared_state = SharedDict()` and fills it in __init__ (full source read).
- accept diffusers _convert_ip_adapter_attn_to_diffusers: single-stream blocks keep their plain processor, only
  double-stream blocks get the IP-adapter processor (full source read).
- accept diffusers AttentionBlock.forward (method of gold class; the float32 softmax line).
- accept peft fsdp_auto_wrap_policy.lambda_policy_fn (nested inside the gold; the requires_grad check).
- accept transformers AttentionMaskConverter._make_causal_mask (method of gold class); MistralModel (class of gold
  method); SinkCache (class of gold method); SinkCache.update (does the rerotation, calls the gold).
- accept transformers MistralAttention.forward: passes `sliding_window` to the attention kernel ("main diff with
  Llama"; full source read).
- accept transformers Trainer.evaluation_loop: gathers predictions per step with gather_for_metrics, half of the
  maintainer's answer (full source read).
- uncertain eslint translateOptions (shows how configLookup is used; the asker wanted where its value is set),
  diffusers FluxIPAdapterMixin (its loader converts only double_blocks keys, but the processor decision is
  elsewhere), diffusers Transformer2DModel.forward (generic meaning of encoder_hidden_states; the DiT pipeline does
  not pass it), transformers CLIPEncoder.forward (holds the comment asked about; the conversion is upstream).
- reject Trainer.predict (calls evaluation_loop; full source read), llama _make_causal_mask (deprecated shim in
  another model), FlaxAttentionBlock and Attention.get_attention_scores (other components).

## Batch 3
- accept kedro _ProjectLogging (class of gold method; hard-coded conf/logging.yml visible).
- accept mitmproxy DownloadButton: the download opens the content URL in a new tab (same feature as the gold
  FlowContent.get; explains the empty network tab). Reject DumpFlows (the separate "save all flows" export).
- accept seaborn _DistributionPlotter._quantile_to_level: converts isoproportion levels to density levels (same
  class as the gold plot_bivariate_density).
- uncertain transformers LlamaRotaryEmbedding.forward: holds the torch.cat asked about; the explanation is in
  rotate_half. mitmproxy MapLocal.request: map_local rules applied in order; the maintainer answered for
  map_remote. three.js WebGLBackend.init: shows MSAA support in general, not the PassNode exception.
- reject mitmproxy Options.__init__ (option declarations; full source read), three.js WebGPURenderer (option docs
  only; full source read), nuxt prehydrateTransformPlugin (no window/define handling; full source read), mlflow
  TraceMetadataKey (the metadata key the maintainer says is not read from span attributes).

## Batch 4
- accept optuna VSBXCrossover (class of gold method); prettier getLanguageByFileName (the filename/extension ->
  language match inside infer-parser.js, which inferParser wraps); pytest import_path (its importlib branch calls
  the gold resolve_pkg_root_and_module_name and imports by spec; full source read).
- uncertain optuna SBXCrossover.crossover (title names SBX and vSBX; the fix is in vSBX); outline
  defaultRateLimiter (generic limiter; the asker hit the export endpoint's 5/min limit); preact compat
  handleDomVNode (overwrites option `selected` from the select's value/defaultValue, a plausible cause; the
  maintainer pointed at core setProperty; full source read); pytest _import_module_using_spec (low-level import
  by spec; module naming is in the gold); ray _resolve_memory_resources (core object store sizing; the 40 GB is Ray
  Data's 50% cap).
- reject outline env Environment (settings holder), payload Thumbnail/PreviewSizes/types (the hard-coded size is
  in the caller), prettier attachComments (passes ast.comments to the gold attach), pylint _is_name_ignored
  (generic helper not used by _check_globals), pytest Session.collect/import_path for the hy question (the rewrite
  decision is in rewrite.py), reflex State (not the gold's class).

## Batch 5
- accept remix vite/node/adapter.ts createRequest: the dev server builds the Request without the AbortController
  (the maintainer says PR 8130 removed that part from the dev adapter; express keeps it), so this is where the
  signal is never wired. accept sklearn _logistic_regression_path: the solver code LogisticRegression.fit runs.
- uncertain react-router relative() (resolves files to absolute paths; the ID rule is in walk), sklearn
  RandomForestClassifier (documents `verbose`, default 0; the print condition is in _parallel_build_trees; full
  source read), sklearn scale (functional twin of StandardScaler, not the class asked for), sqlalchemy
  _EvaluatorCompiler.process (ORM in-Python evaluation; the maintainer answered operator overloading).
- reject remix-architect createRemixRequest (other adapter), react-router flatRoutesUniversal (fs-routes, not the
  routes.ts config), sqlalchemy echo_property (setter calls instance_logger; full source read) and
  _add_default_handler (helper; the duplicate-handler condition is in the gold), socket.io Client.connect (namespace
  lookup; middleware order is in Namespace._add), Handshake interface (type declaration), SQLite _get_column_info
  (other dialect), _EvaluatorCompiler class (not the gold's class).

## Batch 6
- Enclosing units: a function that contains the gold as a nested function is treated like the class of a gold
  method (same 2026-12-01 clause; counted in the sensitivity variant).
- accept sqlalchemy DefaultExecutionContext._setup_dml_or_text_result: holds the `cursor_description is None ->
  _NO_CURSOR_DML` conditional; the maintainer's fourth link (default.py#L1879) points into it (full source read).
- accept tailwind processTailwindFeatures.registerDependency (nested in the gold; pushes the dependency messages
  runners watch) and setupTrackingContext (registers content files and config as dependencies; full source read).
- accept tailwind colors.js warn (emits the rename warning). accept tailwind resolveValueFunction: bare values
  limited to number/integer/ratio/percentage, arbitrary values go through inferDataType (full source read).
- accept tldraw dotcom local-file MainMenu: the dotcom app adds the download group itself.
- accept next.js createPatchedFetcher, patched, result: all enclose the gold doOriginalFetch with its
  `res.status === 200` cache condition (full source read).
- uncertain sqlalchemy CursorResult.returns_rows (reads _metadata; the asker's starting point),
  CursorResultMetaData / _NoResultMetaData (class attributes returns_rows = True/False; which one is used is decided
  elsewhere), tldraw DefaultMainMenuContent (the default menu simply lacks Download), next.js createDedupeFetch
  (answers the "memoized" half: any response is memoized per render; full source read).
- reject tailwind createCssUtility (API comments, no type list; full source read), next.js headers() (returns
  exotic headers; the warning is emitted elsewhere; full source read), corePlugins (values come from the config),
  FileSystemCache/use-cache/prerenderToStream (the log line is in IncrementalCache.set), vercel ai Mistral model and
  extract-reasoning middleware (other provider/mechanism), PrivateCacheEntry (type for "use cache").

## Batch 7
- accept next.js fetchServerResponse: makes the flight request to the server on navigation (the maintainer only
  offered navigateReducer as a debugging start). Reject both linkClicked handlers (dispatch navigation only).
- accept vite clientInjectionsPlugin and its transform: the plugin whose transform rewrites the /@vite/client
  module (id === client entry), i.e. how Vite itself amends that response.
- accept vite tryResolveRealFileWithExtensions and tryCleanFsResolve: where extensions are tried during
  resolution, which importAnalysis then writes into the import. Reject tryFsResolve (postfix wrapper).
- accept vitest SuiteHooks: declares the beforeAll listener's parameter as Readonly<Suite | File> (a type question,
  so the type declaration is the answer). uncertain vitest beforeAll (typed as SuiteHooks['beforeAll'][0]; the
  asker's starting point).
- accept vitest SnapshotState.match: its comments and condition spell out when snapshots are (not) written on CI
  (full source read). Reject the SnapshotState class (not the gold's class).
- accept yarn Cache.getChecksumFilename: the zip name's hash part is the first 10 characters of the content checksum.
- reject vite definePlugin/transform (the node_modules answer is the optimizer's esbuild define),
  getProcessingDepsCacheDir/runOptimizeDeps (name and creation of deps_temp, not why it lands in the project
  directory), yarn checksumFile (generic sha512 helper).
