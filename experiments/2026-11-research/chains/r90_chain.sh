#!/bin/bash
# R90 phase 1-2 (LOG 2026-12-19): fast pipelines F1/F2 and the Claude-grep references E1h/E1 on ldevc (dev).
# Stops at the first failure (e.g. a usage limit); rerun resumes from the caches.
set -euo pipefail
cd /Users/bwu/Repositories/csearch
R=experiments/2026-11-research
W=$R/.work/lookup
L='model=granite-r2-small fuse=rrf w=1 prior=1'
H=claude-haiku-5-5; S=claude-sonnet-5-5
log() { echo "[$(date +%H:%M)] $*" | tee -a $W/r90_chain.log; }
log start
uv run python $R/pick.py r90-f1-pick ldevc "$L" n=100 lines=10 model=$H think=1 focus=1 workers=4 > $W/r90_f1_pick.log 2>&1
log "F1 pick: $(tail -1 $W/r90_f1_pick.log)"
uv run python $R/finalists.py r90-f1-fin ldevc "$L" base=r90-f1-pick lean=1 think=0 model=$S workers=4 > $W/r90_f1_fin.log 2>&1
log "F1 fin: $(tail -1 $W/r90_f1_fin.log)"
uv run python $R/pick.py r90-f2-pick ldevc "$L" n=100 lines=10 model=$H@low think=1 focus=1 workers=4 > $W/r90_f2_pick.log 2>&1
log "F2 pick: $(tail -1 $W/r90_f2_pick.log)"
uv run python $R/finalists.py r90-f2-fin ldevc "$L" base=r90-f2-pick lean=1 think=0 model=$S@low workers=4 > $W/r90_f2_fin.log 2>&1
log "F2 fin: $(tail -1 $W/r90_f2_fin.log)"
uv run python $R/run.py ldevc "$L" "$L pick=r90-f1-pick" "$L pick=r90-f1-fin" "$L pick=r90-f2-pick" "$L pick=r90-f2-fin" 2>&1 \
  | grep -E "==|ALL" | tee -a $W/r90_scores.log
uv run python $R/agent.py model=$H per_set=88 split=ldevc workers=3 > $W/r90_e1h.log 2>&1
log "E1h: $(tail -1 $W/r90_e1h.log)"
uv run python $R/agent.py model=$S per_set=88 split=ldevc workers=3 > $W/r90_e1.log 2>&1
log "E1: $(tail -1 $W/r90_e1.log)"
log CHAIN_DONE
