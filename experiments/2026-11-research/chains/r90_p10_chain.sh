#!/bin/bash
# P10 (LOG 2026-12-25): F2 with a Haiku pick of 10 and a Sonnet finalist choosing 5 of them. Spent sets (dev).
# Stops at the first failure (e.g. a usage limit); rerun resumes from the caches.
set -euo pipefail
cd /Users/bwu/Repositories/csearch
R=experiments/2026-11-research
W=$R/.work/lookup
L='model=granite-r2-small fuse=rrf w=1 prior=1'
H=claude-haiku-5-5; S=claude-sonnet-5-5
log() { echo "[$(date +%H:%M)] $*" | tee -a $W/r90_p10_chain.log; }
for s in lfreshc lheldc lset4c; do
  nice uv run python $R/pick.py r90-p10-pick $s "$L" n=100 lines=10 model=$H@low think=1 focus=1 k=10 workers=3 > $W/r90_p10_pick.$s.log 2>&1
  log "$s pick: $(tail -1 $W/r90_p10_pick.$s.log)"
  nice uv run python $R/finalists.py r90-p10-fin $s "$L" base=r90-p10-pick k=10 lean=1 think=0 model=$S@low workers=3 > $W/r90_p10_fin.$s.log 2>&1
  log "$s fin: $(tail -1 $W/r90_p10_fin.$s.log)"
done
log done
