#!/bin/bash
# C1 (LOG.md 2026-12-06): title + question body as the query, dev only. Stops at the first failure; rerun resumes.
set -euo pipefail
cd /Users/bwu/Repositories/csearch
R=experiments/2026-11-research
W=$R/.work/lookup
S='model=granite-r2-small hyde=haiku fuse=rrf w=1 prior=1 qx=haiku'
REPOS=$(uv run python -c "
import sys; sys.path.insert(0, '$R')
from lib import queries
print(' '.join(sorted({q['repo'] for q in queries('ldevc')})))")
uv run python experiments/2026-12-lookup/context.py
uv run python $R/embed.py granite-r2-small code $REPOS > $W/c_embed.log 2>&1
uv run python $R/qx.py haiku ldevc workers=4 > $W/c_qx.log 2>&1 &
p1=$!
uv run python $R/agent.py model=haiku split=ldevc per_set=88 workers=4 > $W/c_HA.log 2>&1 &
p2=$!
wait $p1
echo "[$(date +%H:%M)] qx done: $(tail -1 $W/c_qx.log)"
HYDE=haiku uv run python $R/embed.py granite-r2-small code $REPOS > $W/c_embed_hyde.log 2>&1
uv run python $R/pick.py gh-100x10-think-focus2 ldevc "$S" n=100 lines=10 model=haiku think=1 focus=1 > $W/c_PF.log 2>&1
wait $p2
echo "[$(date +%H:%M)] pick + agent done: $(tail -1 $W/c_PF.log) | $(grep ALL $W/c_HA.log)"
uv run python $R/finalists.py fin-union-haiku-lk ldevc "$S" base=gh-100x10-think-focus2 union=agent.haiku lean=1 think=0 model=sonnet workers=4 > $W/c_U.log 2>&1
echo "[$(date +%H:%M)] U done: $(tail -1 $W/c_U.log)"
uv run python $R/run.py ldevc "model=granite-r2-small fuse=rrf w=1 prior=1" "$S" \
  "$S pick=gh-100x10-think-focus2" "$S pick=fin-union-haiku-lk" 2>&1 | grep -E "==|ALL" | tee $W/c_scores.log
echo CHAIN_DONE
