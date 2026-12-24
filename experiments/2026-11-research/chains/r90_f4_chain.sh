#!/bin/bash
# R90b F4 (LOG 2026-12-24 later): F2 + Haiku 5.5 expansion candidates at the finalist. Spent sets only (dev data).
set -euo pipefail
cd "$(dirname "$0")/../../.."
R=experiments/2026-11-research; W=$R/.work/lookup; LOG=$W/r90_f4.log
L='model=granite-r2-small fuse=rrf w=1 prior=1'
S55='model=granite-r2-small hyde=h55 fuse=rrf w=1 prior=1 qx=h55'
SON=claude-sonnet-5-5@low
for s in lfreshc lheldc; do
  nice uv run python $R/qx.py h55 $s model=claude-haiku-5-5@low lean=1 workers=4 2>&1 | grep -v -i warn | tee -a "$LOG"
done
HYDE=h55 nice uv run python $R/embed.py granite-r2-small code 2>&1 | grep -v -i warn | tee -a "$LOG"
for s in lfreshc lheldc; do
  nice uv run python $R/run.py $s "$S55" 2>&1 | grep -E "==|ALL" | tee -a "$LOG"
  nice uv run python $R/finalists.py r90-f4-fin $s "$L" base=r90-f2-pick lean=1 think=0 model=$SON "extra=$S55:5" workers=4 2>&1 | grep -v -i warn | tail -3 | tee -a "$LOG"
  nice uv run python $R/run.py $s "$L pick=r90-f4-fin" 2>&1 | grep -E "==|ALL" | tee -a "$LOG"
done
echo F4_CHAIN_DONE | tee -a "$LOG"
