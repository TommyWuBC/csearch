# Handoff — csearch

Last updated: 2026-07-29 by Codex

## Current state
T1–T9 are complete. T10's robustness work is implemented and tested, but T10 is `BLOCKED` on its cold-index performance Done condition; T10.1 is the detailed remediation ticket, so M2 is not yet complete. T7.2 remains blocked on the user's eligible labeled dataset and a literal ripgrep baseline. Product Graphify adapter work remains blocked.

## Last action taken
Implemented T9 completely and T10's functional scope: explanations, minimal colored spans, `doctor`, generated/vendor filters, sampled query-time staleness warnings, a performance harness, and scheduled pinned-repo CI. Large real-model runs exposed and fixed a 103 GB attention-allocation risk with adaptive batching, but cold indexing still exceeded 15 minutes on a deterministic 55,112-line / 2,132-chunk Transformers snapshot. Full warm-query p50 passed at 100.263 ms. T10.1 captures the remaining work.

## Next action
Tomorrow, help the user create the human ground-truth labels required by T7.2 (>=30 queries, >=2 real repos, >=10 `vocab_gap`). Independently, T10.1 remains the next technical implementation ticket for cold-index performance and M2 closure.

## Open blockers
T7.2 still requires at least 30 human-labeled queries across at least 2 real repos, at least 10 true `vocab_gap` queries, and a literal ripgrep baseline. T10.1 must bring cold local-model indexing below 900 seconds before M2 can be declared complete. Until an eligible G1 result exists, all product Graphify adapter work remains blocked.

## Gotchas
Default output remains one span per line; full explanations/snippets stay under `--json`. Query staleness samples at most 64 evenly distributed paths, while `status` performs the full count. `LocalEmbedder` uses adaptive text-length batches (16/4/1) to prevent long-context CPU OOM and preserve short-text throughput. No completed `evals/performance.json` exists yet because the cold run did not finish under the threshold; do not fabricate one. The real local embedding smoke test remains opt-in via `CSEARCH_RUN_SLOW=1`.

## Do not
Do not mark T10/M2 done, change the default model, reduce the 1,500-token chunk policy, or hand-write performance/eval numbers. Model or chunk-policy changes require retrieval evaluation and human sign-off. Do not touch `src/csearch/core/graph/` until eligible G1 passes. Keep `core/` headless and the default query output minimal.
