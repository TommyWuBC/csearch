# Fresh set labeling notes (Claude, 2026-12-06)

Same two-pass rules as LOG 2026-12-01; pass q via `fresh_review.py` (URL-keyed), pass a via `resolve.py cards a`.
Only non-obvious pass-a drops are listed.

- sglang max_prefill_tokens / chunked-prefill questions: the links point at `ServerArgs.add_cli_args` argument
  declarations (a different parameter, or the flag only); the behaviour lives elsewhere -> dropped.
- torchao tensor-subclass methods: the remaining link is an example implementation (rules drop examples).
- torchao int4 padding and FP8 autocast: links explain other things (a config class; a compile error).
- torchao `F.linear` overload: gold would be a function named `_`, and the file has many `_` functions, so
  file:name scoring could not tell them apart -> dropped (identity limit, see TICKETS span-identity item).
- lerobot aloha joints: the link is the calibration file to delete (a workaround); open-webui message-id: the
  link is the function to modify (place to change) -> dropped.
- jax "where is reverse-mode VJP": kept `_cholesky_jvp_rule`; the maintainer says the VJP is derived from it.
- ultralytics AP calculation: kept compute_ap and ap_per_class; dropped pred_to_json (JSON rounding, a side note).
- ultralytics preprocessing: the preprocessing link is an example script; Model.predict only sets up the
  predictor -> dropped. decode_output: example script -> dropped.
- jupyterlab workspace detection and skimage label: links are whole-module / import lines -> dropped.
- tox deps: the link's path is URL-encoded (`src%2Ftox%2F...`) and does not resolve; not decoded (resolution
  rules unchanged mid-construction) -> dropped. paperless read mails: no commit resolved -> dropped.
- Pillow chroma subsampling: the link shows `_save` calling `get_sampling`; the answer is `get_sampling` itself,
  not linked -> dropped (gold must be the code that answers, not a caller).
- psycopg max_idle: kept ShrinkPool, _shrink_pool and _get_ready_connection (cap 3); dropped BasePool.__init__
  (comment only). redis async: kept both execute_command implementations (sync and async clients).
- TanStack Router API-handler plugins: the maintainer links the code being changed ("changes happening") -> dropped.
- maplibre parallel fetch: the link is a top-level `config` constant (module-level data) -> dropped.
- OpenLayers render order: the links explain a different sub-question (clipping artifacts) -> dropped.
- jotai useAtom: a re-export line; urql graphcache: a logger option offered for debugging -> dropped.
- pdf.js download button: kept `bindEvents` (binds the download event to downloadOrSave: the location asked for).
- lm-eval perplexity questions: two different questions share the `perplexity` aggregation as gold.
- ultralytics optimizer stripping: the link is Model.train's docstring about a custom trainer (another point).
- Pillow quantize kmeans: the link explains an RGBA method check, not the kmeans argument -> dropped.
- mongoose Document.id: the link is the HydratedDocument type, which does not show `id: any` -> dropped.
- fabric.js vertical text: SVG-export code offered as reference ("look around") -> dropped.
- jotai Args types: the resolved unit is only SetStateAction, which does not show the multi-argument setter
  type the answer is about -> dropped. jotai useAtom overloads: kept the overload declaration the answer names.
- alembic op thread-safety: kept `_install_proxy` (it installs the module-level proxy, the cause), although the
  maintainer also proposes adding a check there.
- bullmq recommendedMinimumVersion: kept Worker.waitForJob (version-dependent blocking code the answer cites).
