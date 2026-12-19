#!/bin/bash
# D1 (LOG.md 2026-12-08): offline first stage, AI only picks; dev splits only. Stops at first failure; rerun resumes.
set -euo pipefail
cd /Users/bwu/Repositories/csearch
R=experiments/2026-11-research
W=$R/.work/lookup
L='model=granite-r2-small fuse=rrf w=1 prior=1'
for SP in ldev ldevc; do
  uv run python $R/pick.py off-100x10-think-focus $SP "$L" n=100 lines=10 model=haiku think=1 focus=1 workers=4 > $W/d1_P0.$SP.log 2>&1
  echo "[$(date +%H:%M)] $SP P0 done: $(tail -1 $W/d1_P0.$SP.log)"
  uv run python $R/finalists.py fin-union-off-lk $SP "$L" base=off-100x10-think-focus union=agent.haiku lean=1 think=0 model=sonnet workers=4 > $W/d1_P1.$SP.log 2>&1
  echo "[$(date +%H:%M)] $SP P1 done: $(tail -1 $W/d1_P1.$SP.log)"
  uv run python $R/run.py $SP "$L" "$L pick=off-100x10-think-focus" "$L pick=fin-union-off-lk" 2>&1 | grep -E "==|ALL" | tee $W/d1_scores.$SP.log
done
echo CHAIN_DONE
