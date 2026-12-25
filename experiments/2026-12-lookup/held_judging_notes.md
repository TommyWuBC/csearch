# Held-out set 3 pooled judging notes (Claude, R90 confirmation)

Predeclared in LOG 2026-12-23: one blind pass `pool.py cards lheldc` over every system's first answer (F2, F2p, L3,
E1, E1h), each unit judged under the full question, 2026-12-05 procedure with the 2026-12-06 strictness used on
lfreshc (acceptable = the code a maintainer would link as where the asked behaviour is decided or computed;
"uncertain" = a defensible neighbour such as the function the asker names or a direct caller; uncertain counts as
wrong in the headline). Judged without looking at which system produced a candidate. One line per non-obvious
decision.

Totals: 96 candidates in 55 questions (the other 7 had every system's first answer on the gold unit); 13
acceptable, 34 uncertain, 49 not. Truncated candidates were read in full (`pool.py inspect`) where the asked-about
terms could be in them.

- accept: phoenix `_flatten_semantic_conventions` (the flattening logic the maintainer describes; gold is its call
  site); SB3 `OffPolicyAlgorithm.learn` (collect per train_freq, then `train(batch_size, gradient_steps)`: the
  relation asked), `DictRolloutBuffer.reset` (the asker trains PPO on a Dict space: the allocation for that case),
  `BaseAlgorithm._setup_learn` (resets the env when `_last_obs` is None, i.e. after load), `ContinuousCritic.__init__`
  (one extractor, n q-nets), `Logger.dump` (clears the values right after writing: the "flushed" in the answer),
  `DiagGaussianDistribution.sample` (inside the gold class); freqtrade `Exchange.calculate_funding_fees` (the
  calculation, direction included); flax `JitFn.__call__` (from_tree / f / to_tree inside the trace: the mechanism
  asked about for nnx.jit); joplin `connectDb` (creates the single knex instance that pools); MCP
  `_handle_stateful_request` (sessions kept in the in-memory `_server_instances` dict); voila
  `Voila.labextensions_path` (`jupyter_path("labextensions")`: how the path is determined, fixed at start);
  nicegui `createResizeObserver` (exactly the lines the maintainer commented out).
- uncertain: functions the asker names (SB3 `_sample_action`, `collect_rollouts`/`predict` in the unscale question,
  `ReplayBuffer.sample` which delegates by default, litgpt `CycleIterator`, rasterio `mask`); classes or closures
  containing the gold (TD3, FrameStackObservation, LLaMAMoE, Dropout, TimeitResult, SchemaExtensionsRunner,
  StreamableHTTPSessionManager, JitFn, `warmup_adapter`, `schedule_browser`, anything-llm `memory`, postgres
  `types`); direct callers/callees (nicegui `handle_event`, `find_open_port`, esphome `get_esphome_device_ip`);
  a generated copy of the gold (postgres `cjs/src/types.js:serialize`); defensible alternative mechanisms the
  maintainer did not name (freqtrade `recalc_trade_from_orders`/`adjust_stop_loss` after DCA, Flowise
  `AnalyticHandler.onChainStart` which builds a Langfuse trace for assistants, umami `relationalQuery` counting
  distinct sessions, SB3 `SACPolicy._build`, `EvalCallback._on_step`, `make_proba_distribution`, `load`, litgpt
  `fit`, MCP manager `__init__`).
- reject: torchmetrics `_mean_ap.py` (legacy implementation not imported anywhere in src at the snapshot); mkdocs
  `renderVersionSelector` (renders the list; the hrefs are built elsewhere); dispatchers and routers (Flowise
  `App.config`, umami `getWebsiteStats`, beets `commands`, anything-llm `handler`, htmx `xhr.onload`); aider
  `CoderPrompts` (no diff instructions in it); unrelated components.

## R90 G3 additions (2026-12-24)
- accept ws setCloseTimer (sets the 30 s close timeout the question asks about). uncertain SB3 ActorCriticPolicy.evaluate_actions (asker-named), faker Generator.__format_token (callee of parse that looks the token up).

## R90 O1 additions (2026-12-24)
- accept flax jit.jit_wrapper (the outer half of the same mechanism: update_context('jit'), to_tree, jitted call, from_tree). uncertain Flowise ChildProcess.runChildProcess (computes the result in child-process mode and sends it to the parent; the HTTP response is built in processPrediction).
- R90b F5 (2026-12-24): top-1 accept SB3 DiagGaussianDistribution.proba_distribution (inside the gold class: builds the
  diagonal Normal); uncertain sum_independent_dims ("actions considered independent"), Flowise AnalyticHandler,
  esphome has_mqtt_ip_lookup (callee of the gold), mcp SseServerTransport.handle_post_message (session-id routing),
  mkdocs mountAnnotationList (caller of the gold); ranks: uncertain StateDependentNoiseDistribution (class of the
  gold __init__), CycleIterator.__init__/__next__ (named by the asker); reject htmx doSettle/issueAjaxRequest/doSwap,
  mne _decorator family, mkdocs search highlighters, thunder pretrain fit.
- R90b K1 product path (2026-12-24): uncertain pg Connection and Client (classes whose constructors are the gold),
  SB3 _sample_action (named by the asker), DiagGaussianDistribution.actions_from_params / proba_distribution_net /
  log_prob (methods of the gold class, not the diagonal-Normal construction itself), torchmetrics MeanAveragePrecision
  (the API the asker names), pg getStream (callee of the gold constructor); reject htmx afterSwapCallback (both copies),
  handleAjaxResponse, functional mean_average_precision, getSecureStream, Client._connect.
- R90b K1 remainder (2026-12-24 evening): uncertain flax Module.make_rng (delegates to the gold Scope.make_rng),
  rasterio MemoryFile (class of the gold open), esphome show_logs and upload_program (direct callers of
  _resolve_network_devices); reject nicegui DisableableElement.__init__ (sets the flag; the decision is
  is_ignoring_events), disable/_handle_enabled_change, docs demo, Client, esphome get_port_type, App/App.shutdown and
  the JS createApp.

## Set 4 pass a (2026-12-24, Claude; rules of 2026-12-01 unchanged)
- dropped as examples / place to change / how-to: lighthouse LCP.audit ("as an example"), custom-audit gatherer
  examples, localGPT `as_retriever` line, VvvebJs component blocks, v86 listener examples, atproto lexicon suggestion;
  dropped as not answering the question as asked: flash-attn docstring (the asker's own link), frigate
  `store_segment` (cost, not the trigger) and `check_shm` (shm, not crash recovery), `verify_zone_objects_are_tracked`
  (answers a sub-question), atproto `ServerAuth` (token lifetimes), flet `Page.snapshot`, flair `SequenceTagger.__init__`
  (another dictionary).
- kept: frigate `MqttClient._start` (clears retained set topics at startup: the asked behaviour), LogicFlow
  `initDefaultShortcut` (implements copy/paste), flet `get_pubsubhub` (creates the pubsub hub), fire `parse` with the
  two line consumers the maintainer names.
- batch 2 dropped: kornia threads linking `master` with no commit at the thread date (NO-COMMIT, 12 threads),
  examples (kornia fisheye sampler, mqtt tcp `buildStream` "the most basic one", sigma example), places to add a
  print or a decorator (open_clip `ResidualAttentionBlock.forward`, kornia `perform_keep_shape_image` for
  normalize_min_max), FastChat `add_text` (an input cut-off, the question asks about output length) and
  `huggingface_api.main` (a decode workaround), open_clip timm adapter bias (another adapter than the one asked),
  Cronicle `setupQueue` (not run-detach.js).
- batch 2 kept, borderline: reveal.js `updateSlidesVisibility` with `Overview.update` (which slides are visible in
  overview), FastChat `build_demo` (where the parameters are exposed), mqtt `connect` + `createBrowserWebSocket`
  (the maintainer's references for the two writes), open_clip `CustomResidualAttentionBlock` (attribute order).
- batch 3 dropped: openai/evals links (Includes/Eval, not Match), ncu and react-page places to change, deepface
  SFace for a Dlib question, execa `quoteString` (quoting, not parsing), hls.js CMCD loader example, playlist-text
  links for a memory question, error-controller links for a removeLevel question, `onFragParsingUserdata` (no
  sorting), webvtt `oncue` (cue timing; the query asks about alignment settings), xinference non-stream example,
  frigate `preferredLiveMode` (live mode choice, not resizing), shaka thumbnail link for a Chromecast question.
- batch 3 kept, borderline: pwndbg `get_uc_mode` with `get_disassembler_cached`; hls.js `Hls.destroy` with the two
  subtitle-controller methods (order of calls on destroy); flash-attn `unpad_input` (computes seqused); v86
  `init_ui` (wires the disk download buttons); low-prior paths kept when they are the code (SillyTavern
  `public/scripts`, PocketFlow `__init__`).
- batch 4 dropped: grafserv `addTo` (how-to), healthchecks `authorize_auth_ip` (rate limiting; the answer is "no log"),
  kornia `dilation` for an erosion question, markmap autoloader options type, typora hook links (unclear), pwndbg
  `HandlerPriority` and `context_stack` (place to add an option), deepface bulk weight download (related), yolov5
  `val.py main` (no answer text ties it to the question), hls.js xhr-loader as a pattern to copy, xinference route
  registration.
- batch 4 kept, borderline: graphile `Inflection` interface (the attribute inflector asked for), quarto `latexCb`
  (start of the TeX detection the maintainer walks through), quarto `runPandoc` lines for zh mapping and the
  qmd-reader `from` override, quarto `parsePandocDate` (no answer text shown; the date parser that rejects +YYYY),
  pwndbg `fix` (expression evaluation during argument parsing).

## Set 5 pass a (2026-12-25, Claude; rules of 2026-12-01 unchanged)
- dropped: NO-COMMIT/NO-FILE links (multer, rrweb, uPlot d.ts, sharp output.mjs), module-only links (searxng dictionary,
  core-js, grad-cam, livekit events, Fooocus webui, react-email route), examples (ColossalAI demo, yt-dlp Freespeech,
  pyod PCA as one wrapper, pipecat RTVI message to copy, livekit examples, node-cron example), tests (mamba),
  answers that are "no"/"build it yourself" (Dokploy schema, Fooocus image URL), not answering the question as asked
  (autogluon `_fit` for lightning's checkpoint, fail2ban `splitwords`, Fooocus IP-adapter download for FaceSwap,
  KaTeX export block, electron-builder `AppUpdater` class and channel option docs, openpgp d.ts), a breakpoint
  location (babel-loader), a locale string table (gpt-ai-assistant).
- kept, borderline: electron-builder `sign` (which files get signed), jumpserver `SessionViewSet` (permission
  composition), glances `auto_unit`, streamlink `FFMPEGMuxer`, paper-qa `run_agent` (pre-search), searxng
  `is_suspicious` (the Valkey use the maintainer names), ms-swift `patch_qwen_vl_utils`, Fooocus `worker` units.
- multi-gold: xonsh parser + `expand_path`; yt-dlp YouTube + Reddit extractors; embla svelte + core `destroy`;
  electron-updater `doLoadAutoUpdater` + `supportsAutoUpdate`; jQuery `finalPropName` + `vendorPropName`; yt-dlp
  `_merge` + `get_compatible_ext`, `replace_insane` + `prepare_outtmpl`; autogluon local `predict` pair.
