#!/bin/bash
# R90 one-shot confirmation on the held-out set 3 (LOG 2026-12-23 predeclaration). Run only after
# `resolve.py bench held` and `context.py held` are final. Stops at the first failure; rerun resumes from caches.
# Order: embed (throttled, one repo per process, memory guard) -> F2 alone with workers=1 (clean timing) ->
# E1h, E1 (Claude grep agents). Log: .work/lookup/r90_held.log
set -euo pipefail
cd /Users/bwu/Repositories/csearch
R=experiments/2026-11-research
W=$R/.work/lookup
LOG=$W/r90_held.log
L='model=granite-r2-small fuse=rrf w=1 prior=1'
H=claude-haiku-5-5
S=claude-sonnet-5-5
say() { echo "[$(date +%H:%M)] $*" | tee -a "$LOG"; }
REPOS=$(uv run python -c "
import sys; sys.path.insert(0, '$R')
from lib import queries
print(' '.join(sorted({q['repo'] for q in queries('lheldc')})))")
N=$(uv run python -c "
import sys; sys.path.insert(0, '$R')
from lib import queries
print(len(queries('lheldc')))")
say "lheldc: $N questions, $(echo $REPOS | wc -w) repos"
for r in $REPOS; do
  free=$(memory_pressure 2>/dev/null | awk -F': ' '/free percentage/ {gsub("%","",$2); print $2}')
  if [ "${free:-100}" -lt 25 ]; then say "STOP: free memory ${free}%"; exit 1; fi
  nice -n 15 env BATCH=4 uv run python $R/embed.py granite-r2-small code "$r" >> $W/r90_held_embed.log 2>&1
done
say "embed done"
uv run python $R/pick.py r90-f2-pick lheldc "$L" n=100 lines=10 model=$H@low think=1 focus=1 workers=1 > $W/r90_held_pick.log 2>&1
say "F2 pick: $(tail -1 $W/r90_held_pick.log)"
uv run python $R/finalists.py r90-f2-fin lheldc "$L" base=r90-f2-pick lean=1 think=0 model=$S@low workers=1 > $W/r90_held_fin.log 2>&1
say "F2 fin: $(tail -1 $W/r90_held_fin.log)"
uv run python $R/run.py lheldc "$L" "$L pick=r90-f2-pick" "$L pick=r90-f2-fin" 2>&1 | grep -E "==|ALL" | tee -a "$LOG"
uv run python $R/agent.py model=$H per_set=$N split=lheldc workers=3 > $W/r90_held_e1h.log 2>&1
say "E1h: $(grep ALL $W/r90_held_e1h.log | tail -1)"
uv run python $R/agent.py model=$S per_set=$N split=lheldc workers=3 > $W/r90_held_e1.log 2>&1
say "E1: $(grep ALL $W/r90_held_e1.log | tail -1)"
say "HELD_CHAIN_DONE"
