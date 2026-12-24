#!/bin/bash
# R90b set-4 reference F2 (LOG 2026-12-24 night predeclaration). Run only after
# `resolve.py bench set4` and `context.py set4` are final. Stops at the first failure; rerun resumes from caches.
# Order: embed (throttled, one repo per process, memory guard) -> F2 pick -> finalist -> score. Log: .work/lookup/r90_s4.log
set -euo pipefail
cd /Users/bwu/Repositories/csearch
R=experiments/2026-11-research
W=$R/.work/lookup
LOG=$W/r90_s4.log
L='model=granite-r2-small fuse=rrf w=1 prior=1'
H=claude-haiku-5-5
S=claude-sonnet-5-5
say() { echo "[$(date +%H:%M)] $*" | tee -a "$LOG"; }
REPOS=$(uv run python -c "
import sys; sys.path.insert(0, '$R')
from lib import queries
print(' '.join(sorted({q['repo'] for q in queries('lset4c')})))")
N=$(uv run python -c "
import sys; sys.path.insert(0, '$R')
from lib import queries
print(len(queries('lset4c')))")
say "lset4c: $N questions, $(echo $REPOS | wc -w) repos"
for r in $REPOS; do
  free=$(memory_pressure 2>/dev/null | awk -F': ' '/free percentage/ {gsub("%","",$2); print $2}')
  if [ "${free:-100}" -lt 25 ]; then say "STOP: free memory ${free}%"; exit 1; fi
  nice -n 15 env BATCH=4 uv run python $R/embed.py granite-r2-small code "$r" >> $W/r90_s4_embed.log 2>&1
done
say "embed done"
uv run python $R/pick.py r90-f2-pick lset4c "$L" n=100 lines=10 model=$H@low think=1 focus=1 workers=2 > $W/r90_s4_pick.log 2>&1
say "F2 pick: $(tail -1 $W/r90_s4_pick.log)"
uv run python $R/finalists.py r90-f2-fin lset4c "$L" base=r90-f2-pick lean=1 think=0 model=$S@low workers=2 > $W/r90_s4_fin.log 2>&1
say "F2 fin: $(tail -1 $W/r90_s4_fin.log)"
uv run python $R/run.py lset4c "$L" "$L pick=r90-f2-pick" "$L pick=r90-f2-fin" 2>&1 | grep -E "==|ALL" | tee -a "$LOG"
say "E1h: $(grep ALL $W/r90_s4_e1h.log | tail -1)"
say "E1: $(grep ALL $W/r90_s4_e1.log | tail -1)"
say "S4_F2_DONE"
