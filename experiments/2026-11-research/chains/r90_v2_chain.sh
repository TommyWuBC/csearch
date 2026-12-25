#!/bin/bash
# V2 (LOG 2026-12-25): F2s = F2 with the pick shown the 100 candidates in a seeded shuffled order. Spent sets (dev).
# Stops at the first failure (e.g. a usage limit); rerun resumes from the caches.
set -euo pipefail
cd /Users/bwu/Repositories/csearch
R=experiments/2026-11-research
W=$R/.work/lookup
L='model=granite-r2-small fuse=rrf w=1 prior=1'
H=claude-haiku-5-5; S=claude-sonnet-5-5
log() { echo "[$(date +%H:%M)] $*" | tee -a $W/r90_v2_chain.log; }
for s in lfreshc lheldc lset4c; do
  nice uv run python $R/pick.py r90-f2s-pick $s "$L" n=100 lines=10 model=$H@low think=1 focus=1 order=shuffle workers=3 > $W/r90_f2s_pick.$s.log 2>&1
  log "$s pick: $(tail -1 $W/r90_f2s_pick.$s.log)"
  nice uv run python $R/finalists.py r90-f2s-fin $s "$L" base=r90-f2s-pick lean=1 think=0 model=$S@low workers=3 > $W/r90_f2s_fin.$s.log 2>&1
  log "$s fin: $(tail -1 $W/r90_f2s_fin.$s.log)"
done
log done
