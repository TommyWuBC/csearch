#!/bin/bash
# R90c F6 (LOG 2026-12-24 evening): the pick scans the plain first stage's top 200 (legs 200 deep) instead of 100.
# Same prompt and total size (the per-candidate excerpt budget halves); lean=1 as the product calls Claude.
set -euo pipefail
cd "$(dirname "$0")/../../.."
R=experiments/2026-11-research; W=$R/.work/lookup; LOG=$W/r90_f6.log
D='model=granite-r2-small fuse=rrf w=1 prior=1 depth=200'
for s in lfreshc lheldc; do
  nice uv run python $R/pick.py r90-f6-pick $s "$D" n=200 lines=10 think=1 focus=1 lean=1 model=claude-haiku-5-5@low workers=2 2>&1 | grep -v -i warn | tail -2 | tee -a "$LOG"
  nice uv run python $R/finalists.py r90-f6-fin $s "$D" base=r90-f6-pick lean=1 think=0 model=claude-sonnet-5-5@low workers=2 2>&1 | grep -v -i warn | tail -2 | tee -a "$LOG"
  nice uv run python $R/run.py $s "$D pick=r90-f6-pick" "$D pick=r90-f6-fin" 2>&1 | grep -E "==|ALL" | tee -a "$LOG"
done
echo F6_CHAIN_DONE | tee -a "$LOG"
