# Independent pooled-label review — 2026-12-05

**19 agreements, 3 disagreements, 2 uncertain cases in a 24-pair development sample.**
Initial decisions: two disagreements favor previously rejected candidates; one challenges a previously accepted candidate.
A subsequent span-identity check qualifies case 3 below; it is not a confirmed labeling error. This is
consistent with ordinary annotation errors and underspecified relevance rules. It is not evidence of deliberate
sabotage, and this sample cannot certify the entire benchmark or replace human adjudication.

## Protocol and provenance

Predeclared in LOG.md before sampling: select the 24 smallest SHA-256 hashes of
`2026-12-05|id|unit` from all 171 unique pooled judgments, irrespective of old acceptance or producing system.
Codex reviewed the query, the untruncated first two maintainer answers, and source at the frozen snapshot. Old decisions and producing
systems were hidden in the generated cards. Decisions were written and hashed before revealing old decisions.
Apply the existing rule, including its class/method exception. `uncertain` remains distinct from rejection.

This is partial blinding: the reviewer had read the project's logs and six earlier positive examples. At least
cases 10 and 21 were previously inspected; case 18 shares case 10's question, and case 22 had been mentioned in
logs as a valid alternative. Repeated questions also mean these are not 24 independent queries. No statistical
error-rate claim is made. Full class source was available, which is more evidence than the original 12-line cards.

- Original pooled-label SHA-256: `95d4e957f2f569dcec9398cf852d3a863bd12c9a90aa147a7d4f019b01da2f8d`.
- Frozen independent decisions SHA-256: `cfe2755f780247626c3018028e6094b09243b7b5fb0d965ef3b90bb25cfc6386`.
- Independent decisions: `pooled_audit_2026-12-05.jsonl` (audit notes, **not benchmark labels**).
- Local sample/cards/source and revealed comparison: `../2026-11-research/.work/audit-2026-12-05/`.
- Selection is reproducible from the hash rule above; original labels and benchmark remain byte-identical.

## Disagreements that need adjudication

- **Case 3, HTTPX base URL setter:** I accept it because the setter explicitly imposes trailing-slash normalization.
  Claude rejected the shared `BaseClient.base_url` key. **Post-review qualification:** that key identifies two
  different spans: getter 267–272 and setter 274–276. The original preview shows only the getter, while this audit
  inspected both. This disagreement cannot be attributed to a bad old judgment without recovering the intended
  span. The initial frozen vote is retained for transparency; treat this case as unresolved, not a label correction.
- **Case 16, vLLM MLA class:** I accept it because lines 423–428 explicitly describe the compressed latent cache
  and its dimensions. Claude rejected it. That evidence is more than 100 lines after the class starts and cannot
  appear in the original 12-line card. The excerpt restriction is a plausible cause, not proven causation.
- **Case 21, vLLM block-count caller:** I reject it because it repeats the questioned division without showing
  that the denominator sums all layers. Claude accepted it. The explanatory property lives elsewhere.
- **Uncertain cases 19 and 23:** a generic worst-case profiling policy versus the model-specific size, and a
  plural-query hook whose throw lies just outside the indexed candidate span. Relevance depends on how much
  navigation beyond the returned span is allowed.

## Tooling repair and implications

`pool.py inspect <split> <qid> <file:symbol>` now reads full candidate source at the exact snapshot, includes all
fragments of a split class, and prints the untruncated first two maintainer answers. It is read-only; existing cards now point
to it and identify their text as a preview. A regression verifies late lines, split classes, snapshot isolation,
and missing-candidate errors. Live inspection reproduces the overlooked MLA cache comment. A later check found
that `file:symbol` can also collapse distinct getter/setter definitions; inspection now lists indexed spans and
warns about multiple matches. A separately versioned identity/label migration is filed in TICKETS.md.

Do not treat the existing roughly 85% pooled score as independently confirmed. Also do not replace it with a
score obtained by accepting this reviewer's opinions: keep strict and pooled results alongside explicit label
limitations. Adjudicate disputed cases and clarify the policy before changing labels or choosing a final test
configuration. Better evidence presentation is justified now; another model sweep is not justified by this audit.

## Case record

Old decisions were revealed only after the independent decision file was frozen. Source links use snapshot commits.

| Case | Candidate source | Old | Independent | Evidence/reason |
|---|---|---|---|---|
| 1 | [MemorySnapshot.measure](https://github.com/vllm-project/vllm/blob/340d7b1b217794c1b89e13936c66b920fd8d842d/vllm/utils.py#L2121) | reject | reject | Measures torch versus non-torch memory but does not implement sleep or show its direct libcudart allocation path. |
| 2 | [APIRouter.add_api_websocket_route](https://github.com/fastapi/fastapi/blob/50639525bf0518a285544cae05eb4ad0b1fadb2e/fastapi/routing.py#L1033) | reject | reject | Registers a websocket route; does not inspect parameter annotations or decide injection. |
| 3 | [BaseClient.base_url](https://github.com/encode/httpx/blob/df5dbc05580a4c3225e70153729e2a306d67a472/httpx/_client.py#L274) | reject | accept | The base_url setter explicitly normalizes the assigned URL through _enforce_trailing_slash; this identifies where the slash is imposed. |
| 4 | [GRPOTrainer._prepare_inputs](https://github.com/huggingface/trl/blob/ff0b353dd1aa49fa27f9ae5b6b482c2ad0336506/trl/trainer/grpo_trainer.py#L1141) | accept | accept | Explains and implements batching, buffered reuse, and regeneration every steps_per_generation times num_iterations. |
| 5 | [Persist](https://github.com/pmndrs/zustand/blob/4ec7077de5714cbafc18a5a807b3cdd020043b62/src/middleware/persist.ts#L352) | reject | reject | A persist middleware TypeScript type alias, not the mutable state implementation. |
| 6 | [SpecDecodeWorker._run_speculative_decoding_step](https://github.com/vllm-project/vllm/blob/34128a697ed2dd4d88a9829f35445fbfc5b85c64/vllm/spec_decode/spec_decode_worker.py#L235) | reject | reject | Orchestrates proposals and verification but does not show removal of rejected -1 tokens, the behavior identified by the maintainer. |
| 7 | [createStoreImpl](https://github.com/pmndrs/zustand/blob/67371154ed060adc97dfae63aeb301e607ef2e38/src/vanilla.ts#L66) | accept | accept | Contains setState and the exact replace-versus-Object.assign branch controlled by the second parameter. |
| 8 | [createCacheGroupSource](https://github.com/webpack/webpack/blob/bca4ee1cc24dfa227ae222a78324237fa4d219d7/lib/optimize/SplitChunksPlugin.js#L585) | reject | reject | Normalizes cache-group sizes and options; no defaultVendors node_modules matching rule. |
| 9 | [newImpl](https://github.com/pmndrs/zustand/blob/43791eb8dcca4ce01b5bbcd4748a53c73645f2f1/src/middleware/persist.ts#L389) | accept | accept | Checks for unavailable storage and emits the exact warning when the wrapped setter runs. |
| 10 | [TreeSummarize.get_response](https://github.com/run-llama/llama_index/blob/1da8437ab8fd41eed3a4f11fe4e3bc6fe70cc13a/llama-index-core/llama_index/core/response_synthesizers/tree_summarize.py#L144) | accept | accept | Sync implementation of repack, per-chunk summarization, and recursive summarization; valid async twin alternative. |
| 11 | [SchedulerConfig](https://github.com/vllm-project/vllm/blob/b4b195b3608610533e9d2c6c0168be71a8436355/vllm/config.py#L194) | reject | reject | Stores scheduler limits; no continuous batching behavior. |
| 12 | [GRPOTrainer._sync_fsdp2_params_to_vllm](https://github.com/huggingface/trl/blob/4c47b328111af3cf183371761309b15e8acb52db/trl/trainer/grpo_trainer.py#L869) | accept | accept | FSDP2 gathers full tensors and loads them into the colocated vLLM model, directly implementing weight transfer. |
| 13 | [Variable.transpose](https://github.com/pydata/xarray/blob/1622499f9533e268cfca0bd21f3f5a5258530c39/xarray/core/variable.py#L1368) | reject | reject | Transposes one Variable; does not explain Dataset dimension ordering or file serialization ordering. |
| 14 | [VectorIndexAutoRetriever](https://github.com/run-llama/llama_index/blob/3b80be5406c85a6716116e011e81a834cfc16782/llama-index-core/llama_index/core/indices/vector_store/retrievers/auto_retriever/auto_retriever.py#L93) | reject | reject | An auto-retriever LLM query-specification prompt, not the Hugging Face embedding query_instruction identified in the answer. |
| 15 | [selectURI](https://github.com/apollographql/apollo-client/blob/720bc42a508db11720ec58255747e467714668be/src/link/http/selectURI.ts#L7) | reject | reject | Resolves an HTTP URI with a /graphql fallback; does not select ApolloLink.empty when the client URI is absent. |
| 16 | [DeepseekV2MLAAttention](https://github.com/vllm-project/vllm/blob/82fbeae92b86e404829a01441334a9505e8b190d/vllm/model_executor/models/deepseek_v2.py#L423) | reject | accept | Comment and cache head sizing explicitly use compressed k_c plus positional embeddings and pass latent keys to MLA attention. |
| 17 | [MediaService.decodeImage](https://github.com/immich-app/immich/blob/5116b215a240b102d6109ed39d105cad6b77b641/server/src/services/media.service.ts#L245) | accept | accept | Chooses the colorspace and passes it with orientation/size to image decoding, directly explaining relevant processing choices. |
| 18 | [TreeSummarize](https://github.com/run-llama/llama_index/blob/1da8437ab8fd41eed3a4f11fe4e3bc6fe70cc13a/llama-index-core/llama_index/core/response_synthesizers/tree_summarize.py#L17) | accept | accept | Class documents the bottom-up algorithm and contains both implementations; qualifies under the explicit class/method rule. |
| 19 | [MultiModalProfiler.get_mm_max_tokens](https://github.com/vllm-project/vllm/blob/2c5302fadd81c06f61e5a3973ed4c0e6a4a2be40/vllm/multimodal/profiling.py#L256) | reject | uncertain | Shows worst-case profiling policy and dummy-input fallback, but the specific Qwen2-VL image size causing the questioned value is elsewhere. |
| 20 | [MultiModalRegistry.get_max_tokens_per_item_by_modality](https://github.com/vllm-project/vllm/blob/2c5302fadd81c06f61e5a3973ed4c0e6a4a2be40/vllm/multimodal/registry.py#L123) | reject | reject | Configures a generic profiler call; does not show the dummy image construction or why its maximum image token count is chosen. |
| 21 | [get_kv_cache_config_from_groups](https://github.com/vllm-project/vllm/blob/aee4c14689c59e6e5f288fc8e53cf57dc170bcda/vllm/v1/core/kv_cache_utils.py#L1113) | accept | reject | Repeats the questioned division and per-layer allocations; the answer requires the page_size_bytes property summing every layer, absent here. |
| 22 | [BaseClient._enforce_trailing_slash](https://github.com/encode/httpx/blob/df5dbc05580a4c3225e70153729e2a306d67a472/httpx/_client.py#L206) | accept | accept | Directly appends the trailing slash if missing. |
| 23 | [firstSingleResultWhichShouldThrow](https://github.com/TanStack/query/blob/f15b7fcc01e995ab8835f1b1cc82ebb472c1ff64/packages/react-query/src/useQueries.ts#L311) | reject | uncertain | Selects a result for throwing in the plural-query hook; actual throw is just outside the candidate span, and select-error policy lives in delegated helpers. |
| 24 | [Point](https://github.com/sympy/sympy/blob/07da3cec213b829d1edef980bd44b3547ffb0f8c/sympy/physics/vector/point.py#L254) | accept | accept | The returned class contains locatenew creating a Point and setting reciprocal positions; accepted under the explicit class/method rule. |
