#!/bin/bash
# Fresh-set one-shot confirmation (LOG.md 2026-12-07): title (lfresh) then full question (lfreshc), same configs.
# Stops at the first failure; rerun resumes from caches.
set -euo pipefail
cd /Users/bwu/Repositories/csearch
R=experiments/2026-11-research
W=$R/.work/lookup
S='model=granite-r2-small hyde=haiku fuse=rrf w=1 prior=1 qx=haiku'
REPOS=$(uv run python -c "
import sys; sys.path.insert(0, '$R')
from lib import queries
print(' '.join(sorted({q['repo'] for q in queries('lfresh')})))")
uv run python $R/embed.py granite-r2-small code $REPOS > $W/f_embed.log 2>&1
for SP in lfresh lfreshc; do
  uv run python $R/qx.py haiku $SP workers=4 > $W/f_qx.$SP.log 2>&1 &
  p1=$!
  uv run python $R/agent.py model=haiku split=$SP per_set=86 workers=4 > $W/f_HA.$SP.log 2>&1 &
  p2=$!
  wait $p1
  echo "[$(date +%H:%M)] $SP qx done: $(tail -1 $W/f_qx.$SP.log)"
  HYDE=haiku uv run python $R/embed.py granite-r2-small code $REPOS > $W/f_embed_hyde.$SP.log 2>&1
  uv run python $R/pick.py gh-100x10-think-focus2 $SP "$S" n=100 lines=10 model=haiku think=1 focus=1 > $W/f_PF.$SP.log 2>&1
  wait $p2
  echo "[$(date +%H:%M)] $SP pick + agent done: $(tail -1 $W/f_PF.$SP.log) | $(grep ALL $W/f_HA.$SP.log)"
  uv run python $R/finalists.py fin-union-haiku-lk $SP "$S" base=gh-100x10-think-focus2 union=agent.haiku lean=1 think=0 model=sonnet workers=4 > $W/f_U.$SP.log 2>&1
  echo "[$(date +%H:%M)] $SP U done: $(tail -1 $W/f_U.$SP.log)"
  uv run python $R/run.py $SP "model=granite-r2-small fuse=rrf w=1 prior=1" "$S" \
    "$S pick=gh-100x10-think-focus2" "$S pick=fin-union-haiku-lk" 2>&1 | grep -E "==|ALL" | tee $W/f_scores.$SP.log
done
echo CHAIN_DONE
