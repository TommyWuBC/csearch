#!/bin/bash
# R90b F5 (LOG 2026-12-24 later): the pick reads the Haiku 5.5-expanded first stage (S55) instead of the plain one.
set -euo pipefail
cd "$(dirname "$0")/../../.."
R=experiments/2026-11-research; W=$R/.work/lookup; LOG=$W/r90_f5.log
S55='model=granite-r2-small hyde=h55 fuse=rrf w=1 prior=1 qx=h55'
for s in lfreshc lheldc; do
  nice uv run python $R/pick.py r90-f5-pick $s "$S55" n=100 lines=10 think=1 focus=1 lean=1 model=claude-haiku-5-5@low workers=2 2>&1 | grep -v -i warn | tail -2 | tee -a "$LOG"
  nice uv run python $R/finalists.py r90-f5-fin $s "$S55" base=r90-f5-pick lean=1 think=0 model=claude-sonnet-5-5@low workers=2 2>&1 | grep -v -i warn | tail -2 | tee -a "$LOG"
  nice uv run python $R/run.py $s "$S55 pick=r90-f5-pick" "$S55 pick=r90-f5-fin" 2>&1 | grep -E "==|ALL" | tee -a "$LOG"
done
echo F5_CHAIN_DONE | tee -a "$LOG"
