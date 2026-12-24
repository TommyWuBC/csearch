# Fresh-set pooled judging notes (Claude, 2026-12-07)

Predeclared in LOG 2026-12-07: one blind pass `pool.py cards lfresh+lfreshc` (295 candidates, 79 questions), each unit
judged under the title question; `~c` inherits. 2026-12-05 procedure. One line per non-obvious decision.
Totals: 60 acceptable, 67 uncertain, 168 not; pooled.jsonl sha256 89a1dfb4… after recording (scored once).

## Batch 1 (lm-evaluation-harness, manim)
- accept sample_stddev (the std dev inside mean_stderr); MultipleChoiceTask.process_results and
  ConfigurableTask.process_results for "how are perplexity and accuracy computed" (acc/acc_norm: the accuracy half;
  full source read); ConfigurableTask.process_results for "why are per-sample perplexity values negative" (stores the
  loglikelihood as `perplexity`: the reason); manim Camera.get_cairo_context (cairo surface created over pixel_array's
  memory: how drawing updates it; full source read).
- uncertain PerplexityTask.process_results for the general question (per-doc word/byte counts; gold is the Lambada
  aggregation); ConfigurableTask.process_results for "what does perplexity paired with loglikelihood mean in the task
  code" (the asker's starting point); winogrande doc_to_choice/doc_to_target (the asker's file, siblings of the gold);
  exact_match_hf_evaluate (generic exact match; the title does not name hendrycks_math).
- reject callers/dispatchers (CairoRenderer.update_frame, Camera.capture_mobjects; full source read), other tasks
  (lingoly, crows_pairs, truthfulqa, wikitext), classes not of the gold, is_greedy consumers, pass-through metric.

Truncated candidates are rejected only after their full source was scanned for the asked-about terms (`scan.sh`:
pool.py inspect + grep) and read where the terms appear; classes whose method is not the gold, other tasks/components
and type declarations are rejected by rule without that scan.

## Batch 2 (OpenRLHF, TanStack router, typedoc, axolotl, toga, dagster, DRF, fabric, lerobot)
- accept OpenRLHF setup_distributed (accumulated_gradient = train_batch_size // micro // world: the ratio the
  maintainer cites); PromptDataset class and PromptDataset.__len__ (len x n_samples_per_prompt: a use);
  PPORayActorGroup, async_fit_actor_model (wires critic/reference/reward actor handles into each actor) and
  RemoteExperienceMaker.make_experience (forward.remote calls between the models), all on the Ray connection path;
  typedoc convertClassOrInterface (reads extends/implements from the TS heritage clauses) and TypePlugin.resolve
  (builds extendedBy/implementedBy), both halves of the hierarchy data; axolotl CausalLMBenchEvalCallback and
  ChatTemplateStrategy (classes of gold methods); dagster build_dlt_asset_specs (named by the maintainer) and
  DagsterDltResource.run (the resource half of the question); DRF SerializerMetaclass (class of gold); fabric
  getCachedTexture, clearWebGLCaches and WebGLFilterBackend (the texture cache itself; class of gold).
- uncertain LLMRayActor/create_vllm_engines (vLLM engines as Ray actors: same mechanism, not the models asked
  about); router Match/MatchInner (where route components render; the maintainer answers the asker's re-render
  cause in useNavigate); DRF Field/Field.__init__ (the asker's starting point); FabricImage.applyFilters (removes a
  cached texture; caller of the gold).
- reject backward pass-through, trainer loops, dataset __init__ that only stores the option, other hooks, type
  declarations, theme consumers, perplexity metric classes, config holders, pretraining-only shuffle, toga
  Font.measure, pi0 config and stats helpers.

## Batch 3 (lerobot, smolagents, jax, maplibre, mikro-orm)
- accept smolagents evaluate_ast (MAX_OPERATIONS cap "maybe there is an infinite loop": the second safeguard the
  maintainer names); run_gaia answer_single_question (`token_counts_manager = agent.monitor...`: the maintainer
  places the logic error in run_gaia.py); maplibre Style.update (applies queued style changes in one batch: the
  batching half); mikro-orm CommitOrderCalculator, its sort, UnitOfWork.getCommitOrder (named by the maintainer as
  where the order is computed); EntityTransformer.toObject (the shared implementation; `raw` is the difference);
  AbstractSqlDriver.resolveConnectionType (decides read vs write connection: whether reads use replicas).
- uncertain smolagents Monitor/update_metrics (the counting mechanism; the bug is the reset in run) and
  MultiStepAgent.__call__ (calls run with the default reset); jax backward_pass3/deflinear (generic transpose
  machinery for an op-specific question; the maintainer points at the JVP rule); maplibre setFilter/
  setPaintProperty/setLayoutProperty in Map and Style (the functions the asker names); BaseEntity.toObject/toPOJO
  (named in the title; pass-throughs).
- reject pi05 processor (the title names pi0), accessors and data classes, test utils, api.vjp wrapper (full source
  scanned), classes not of the gold (EntityTransformer, MikroORM, Migrator, StyleLayer), Migrator.getSchemaDiff
  (passes the options through), config type, replica creation, migration storage.

## Batch 4 (mikro-orm, luxon, pdf.js, netbox, open-webui, whisper, paperless)
- accept PostgreSqlPlatform.indexForeignKeys (the override the maintainer names) and MetadataDiscovery.initIndexes
  (sets index for ManyToOne when the platform says so); Migrator (class of gold); luxon hackyOffset (parses
  Intl-formatted output to get the offset: the "abuse"); pdf.js downloadOrSave (the handler bound to "download")
  and PDFViewerApplication (encloses the gold bindEvents; full source scanned); open-webui
  query_doc_with_hybrid_search (k / k_reranker cut of what is returned; full source scanned) and
  merge_and_sort_query_results (named by the maintainer).
- uncertain luxon makeDTF (builds the formatter the hack parses); pdf.js Toolbar.constructor, Toolbar.#bindListeners,
  SecondaryToolbar.#bindListeners, GeckoView Toolbar (toolbar-side click -> event wiring; the maintainer points at
  the app-side handler); netbox ProviderFilterSet.search (quick-search fields of another model; the title names no
  model); open-webui get_sources_from_items (turns results into citations; caller of the gold) and query_doc
  (non-hybrid path); whisper cli (help text states ~/.cache/whisper; the default is set in load_model).
- reject QueryBuilder.getKnexQuery and MariaDB paginate wrapper (no group-by condition), MikroORM, option types,
  other Intl helpers, Settings, netbox UI handlers and generic search backend, VectorSearchRetriever,
  process_chat_payload, ollama /v1 route (another endpoint), Whisper.__init__, paperless task/handler/model
  (no schedule; full sources scanned).

## Batch 5 (paperless, jotai, valtio, postcss, psycopg, pydantic-ai, PyInstaller, Pillow, PTB)
- accept paperless TitleContentFilter (class of gold); psycopg AsyncConnectionPool._shrink_pool and async ShrinkPool
  (the async twin of the gold; psycopg's sync pool is generated from it; precedent CitationQueryEngine._query),
  BasePool.__init__ (holds the `_nconns_min` lines L85-90 the maintainer links; full source read),
  Connection.__init__ (creates the lock that serializes access), AsyncCursor.execute (async twin of the gold; the
  title asks about tasks and threads); PTB CallbackDataCache.process_message/__process_message (replace the uuid
  with the cached object; the gold calls them).
- uncertain paperless full-text search (DelayedFullTextQuery and _get_query: the other search path); jotai
  useAtomValue overload signature (sits on the gold, no body); useAtom overloads other than the maintainer's;
  postcss Processor.normalize (named in the title) and markTreeDirty (the renamed function asked about);
  AsyncConnectionPool (class of the twin); pydantic-ai XaiModel._map_user_prompt (same mapping, another provider;
  the title names none) and UserPromptPart (named in the title); PyInstaller collect_submodules (also imports
  packages at build time, but not the reason the maintainer gives); ZlibArchiveWriter and its _write_entry
  (marshal + zlib in the PYZ archive, the maintainer describes the PKG/CArchive entries).
- reject auto-matching, autocomplete, views and UI setters; jotai store helpers and pass-throughs; valtio
  newProxy/snapshot/internal-state accessor/type; Processor constructor and class; connection classes and connect;
  pool run_task; telemetry and Bedrock mapping; EXE/build/analysis (build executes the spec file, not modules;
  full sources scanned); PYZ/Analysis; Pillow ImageWin Dib pass-throughs; CallbackDataCache class (gold is in
  ExtBot).

## Batch 6-7 (redis-py, sglang, reanimated, alembic, bullmq, ultralytics, darts, webdriverio)
- accept torchao MXInferenceLinear, sglang TokenizerManager, alembic AlterColumnOp, ultralytics DetectionValidator,
  Tuner, BaseDataset, v8OBBLoss, LetterBox, darts _LikelihoodMixin (classes of gold methods); sglang
  TokenizerManager.__init__ (creates the multimodal processor / image-processor executor; full source scanned);
  ultralytics YAML.load (the replacement the maintainer names; gold is its class); RLELoss.forward (log(sigma) term:
  why the value goes negative when sigma is 0 in validation); PoseModel ("the PyTorch class that defines the pose
  model"; the maintainer points at the Pose head); webdriverio Launcher._endHandler (what the option does: push vs
  unshift on retry) and wdio-cli TESTRUNNER_DEFAULTS (`specFileRetriesDeferred: {default: false}` with its
  description; full source read).
- uncertain PTB process_callback_query (incoming side; the maintainer's path is sent messages); MXLinear.forward,
  redis StreamCommands, reanimated setupMicrotasks/queueMicrotask, Operations.context, RedisConnection.init,
  DetectionValidator.eval_json (what the asker was looking at); alembic render._alter_column (ignores modify_name
  when rendering: a second "ignored" place; full source scanned) and toimpl.alter_column (uses it when executing);
  ultralytics SegmentationPredictor/process_mask (per-instance masks: instance segmentation, not where the
  maintainer points), YOLO.val (rect batches for val) and DetectionValidator.postprocess (multi-label NMS: another
  val/predict difference), PoseLoss26.calculate_keypoints_loss, E2ELoss and its __call__/update (the decaying
  o2m/o2o weights look like ProgLoss itself; the maintainer answers the dfl_loss label), Instances.clip (clips
  augmented labels), darts QuantileRegression.sample (torch models' sampling), wdio Testrunner type (JSDoc states
  default false and the meaning).
- reject other parsers/connection internals, cluster transaction strategy, ExtBot-unrelated classes, render-side
  classes, ray-tune default space (no dfl; full source scanned), DFL module, plotting, YOLO/predict entry points,
  NMS/clip helpers, conformal model classes (sampling lives in utils), RLELoss class (class rule).

## R90 F2 new lfreshc top-1s (2026-12-21, same procedure; lfreshc is spent, used as a second dev set)
- accept axolotl causal_lm_bench_eval_callback_factory (encloses the gold on_evaluate, like PDFViewerApplication);
  psycopg AsyncConnection.__init__ (creates the asyncio.Lock that serializes access: async twin of the accepted
  Connection.__init__); ultralytics v5loader verify_image_label (the same function in the other loader, calls
  segments2boxes); BboxLoss (class of gold forward).
- uncertain lm-eval perplexity_fn (the per-sample metric is a pass-through of loglikelihoods: the reason, but the
  rule rejects pass-throughs); PyInstaller Analysis.assemble (calls find_binary_dependencies under a comment that it
  imports all packages in an isolated process; caller; full source scanned); torchao to_mx (the grouping mechanism;
  the answer is the double transpose in from_float); bullmq RedisConnection (holds the constant and the version
  check; the reason is in Worker, as RedisConnection.init before); ultralytics Format (per-instance masks, like
  process_mask before); RandomPerspective (clips boxes after augmentation, like Instances.clip before).
- reject ConfigurableTask (class not of the gold), paperless UnifiedSearchViewSet.list (dispatcher), PyInstaller
  get_bootstrap_modules (lists bootstrap modules, not their format), DetectionValidator.get_dataloader (no plotting
  selection), ultralytics yaml_model_load (caller of YAML.load) and temporary_modules (import aliasing).
- R90 H1 (2026-12-21): uncertain paperless GlobalSearchView.get (title__icontains in the global search: the other search path, as DelayedFullTextQuery); reject jotai mountDependencies (store helper, as mountAtom).
- R90 E1 (2026-12-21): reject OpenRLHF _ds_init_train_model (caller of get_ds_train_config); uncertain ultralytics BasePredictor.preprocess (predict-side letterbox: the other half of the val/predict difference).
- R90 F3 (2026-12-23): reject paperless UnifiedSearchViewSet.filter_queryset (dispatcher, as .list).
- R90 P1 (2026-12-24): uncertain toga BaseState (class containing the gold __enter__).
- R90 G3 (2026-12-24): uncertain redis AsyncCoreCommands (the asker's starting point), ultralytics plot_images (max_subplots picks images within a batch; the batch choice is the gold).
- R90 O1 (2026-12-24): accept toga DrawingActionDispatch._add_to_target (disables re-entry of the previous state, with the reason in a comment: the other half of the restriction). uncertain lerobot NormalizerProcessorStep.from_lerobot_dataset (the processor step the maintainer refers to, built from stats; gold wires it for pi0), postcss LazyResult (class of the gold methods). reject ultralytics default_class_names.
- R90b F5 (2026-12-24): uncertain weighted_perplexity, OpenRLHF PPORayActorGroup._initiate_actors, toga App (class of
  the gold create), pdf.js DownloadManager.download, jotai useAtomValue unsub, PyInstaller Analysis, ultralytics
  v8DetectionLoss.get_assigned_targets_and_loss, PerplexityTask.aggregation, jotai useAtom implementation and the
  writable overload (gold is the read-only overload), BaseTrainer.validate, non_max_suppression,
  Instances.remove_zero_area_boxes; reject paperless get_schema, weighted_mean, Router.matchRoutes, ap_per_class,
  Mosaic._cat_labels.
- R90b K1 product path (2026-12-24): uncertain HFLM._loglikelihood_tokens (computes the per-sample loglikelihoods the
  asker sees); reject axolotl validation mixins and do_preprocess (not the dataset merge).
- R90b K1 remainder (2026-12-24 evening): uncertain maplibre Map._update and Map._render (direct caller / callee of
  triggerRepaint), jotai useAtomValue overload signature (precedent), psycopg Connection (class of the accepted
  Connection.__init__), redis AsyncRedisModuleCommands (named by the asker), PoseLoss26.calculate_rle_loss (calls the
  accepted RLELoss.forward, as calculate_keypoints_loss); reject mikro-orm tests, EntityRepository.persist,
  DatabaseTable and foreignKeysToProps, ultralytics BaseValidator and BaseValidator.__call__ for the val-padding
  question (two steps away), YOLODataset.get_labels (reaches verify_image_label only through cache_labels),
  PoseLoss26.loss/__init__, AsyncModuleCommands, DataAccessCommands, xgroup_createconsumer, psycopg pipeline/
  transaction/server-cursor classes, paperless migration and tests, jotai recomputeDependents.
