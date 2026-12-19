#!/bin/bash
# 2026-12-09 night: (run after the old-model product eval finishes) run the I8 before-numbers on a clean HEAD worktree (old product:
# jina, old keyword index, no prior), then D2's remaining big repos (vllm, then airflow), one at a time, throttled.
cd /Users/bwu/Repositories/csearch
(cd /private/tmp/claude-501/-Users-bwu-Repositories-csearch/a662cd93-9497-4ac9-b90b-d1a61a54ef6e/scratchpad/before && nice -n 15 uv run python evals/run_eval.py --queries-dir /Users/bwu/Repositories/csearch/evals/labeled_queries \
   --embedder local --report /private/tmp/claude-501/-Users-bwu-Repositories-csearch/a662cd93-9497-4ac9-b90b-d1a61a54ef6e/scratchpad/g1_before_head.md 2>&1 | grep -v -i "warn\|torch_dtype" | tail -2)
bash experiments/2026-11-research/chains/d2_embed.sh vllm-project/vllm apache/airflow
