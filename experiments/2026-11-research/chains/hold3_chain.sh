#!/bin/bash
# hold3 predeclared confirmation chain (LOG.md 2026-11-29/30). Stops at the first failure; rerun resumes from caches.
set -euo pipefail
cd /Users/bwu/Repositories/csearch
R=experiments/2026-11-research
W=$R/.work
S='model=granite-r2-small hyde=haiku fuse=rrf w=1 prior=1 qx=haiku'
uv run python $R/pick.py gh-100x10-think-focus2 hold3 "$S" n=100 lines=10 model=haiku think=1 focus=1 > $W/h3_PF.log 2>&1 &
p1=$!
uv run python $R/agent.py model=haiku split=hold3 per_set=400 workers=4 > $W/h3_HA.log 2>&1 &
p2=$!
wait $p1; wait $p2
echo "[$(date +%H:%M)] PF + HA done: $(tail -1 $W/h3_PF.log) | $(grep ALL $W/h3_HA.log)"
uv run python $R/finalists.py fin5nt-sonnet-focus2 hold3 "$S" base=gh-100x10-think-focus2 lean=1 think=0 model=sonnet > $W/h3_FF.log 2>&1 &
p1=$!
uv run python $R/agent.py model=sonnet split=hold3 per_set=60 workers=3 > $W/h3_SA.log 2>&1 &
p2=$!
wait $p1; wait $p2
echo "[$(date +%H:%M)] FF + SA done: $(tail -1 $W/h3_FF.log) | $(grep ALL $W/h3_SA.log)"
uv run python $R/finalists.py fin-union-haiku hold3 "$S" base=gh-100x10-think-focus2 union=agent.haiku lean=1 think=0 model=sonnet reuse=fin5nt-sonnet-focus2 workers=4 > $W/h3_U.log 2>&1
echo "[$(date +%H:%M)] U done: $(tail -1 $W/h3_U.log)"
uv run python $R/run.py hold3 "fuse=bm25 prior=1" "model=granite-r2-small fuse=rrf w=1 prior=1" \
  "$S pick=gh-100x10-think-focus2" "$S pick=fin5nt-sonnet-focus2" "$S pick=fin-union-haiku" 2>&1 | grep -E "==|ALL"
uv run python $R/compare.py hold3 "$S pick=fin5nt-sonnet-focus2" "$S pick=fin-union-haiku" 2>&1 | tail -3
echo CHAIN_DONE
