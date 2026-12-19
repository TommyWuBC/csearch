#!/bin/bash
# ltest predeclared lookup confirmation chain (LOG.md 2026-12-05). Stops at the first failure; rerun resumes from caches.
set -euo pipefail
cd /Users/bwu/Repositories/csearch
R=experiments/2026-11-research
W=$R/.work/lookup
S='model=granite-r2-small hyde=haiku fuse=rrf w=1 prior=1 qx=haiku'
REPOS=$(uv run python -c "
import sys; sys.path.insert(0, '$R')
from lib import queries
print(' '.join(sorted({q['repo'] for q in queries('ltest')})))")
uv run python $R/qx.py haiku ltest workers=4 > $W/lt_qx.log 2>&1 &
p1=$!
uv run python $R/agent.py model=haiku split=ltest per_set=89 workers=4 > $W/lt_HA.log 2>&1 &
p2=$!
wait $p1
echo "[$(date +%H:%M)] qx done: $(tail -1 $W/lt_qx.log)"
HYDE=haiku uv run python $R/embed.py granite-r2-small code $REPOS > $W/lt_embed.log 2>&1
uv run python $R/pick.py gh-100x10-think-focus2 ltest "$S" n=100 lines=10 model=haiku think=1 focus=1 > $W/lt_PF.log 2>&1
wait $p2
echo "[$(date +%H:%M)] pick + agent done: $(tail -1 $W/lt_PF.log) | $(grep ALL $W/lt_HA.log)"
uv run python $R/finalists.py fin-union-haiku-lk ltest "$S" base=gh-100x10-think-focus2 union=agent.haiku lean=1 think=0 model=sonnet workers=4 > $W/lt_U.log 2>&1
echo "[$(date +%H:%M)] U done: $(tail -1 $W/lt_U.log)"
uv run python $R/run.py ltest "model=granite-r2-small fuse=rrf w=1 prior=1" "$S" \
  "$S pick=gh-100x10-think-focus2" "$S pick=fin-union-haiku-lk" 2>&1 | grep -E "==|ALL" | tee $W/lt_scores.log
echo CHAIN_DONE
