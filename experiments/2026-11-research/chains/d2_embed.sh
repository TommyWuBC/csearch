#!/bin/bash
# D2 (LOG 2026-12-08): shipped jina model over the ldev repos, ONE repo per process, low priority, cool-down between
# repos, and a stop if free memory falls below 25%. Rerun resumes (embed.py skips already-embedded texts).
cd /Users/bwu/Repositories/csearch
W=experiments/2026-11-research
LOG=$W/.work/lookup/embed_jina.log
for r in "$@"; do
  free=$(memory_pressure 2>/dev/null | awk -F': ' '/free percentage/ {gsub("%","",$2); print $2}')
  if [ "${free:-0}" -lt 25 ]; then echo "[$(date +%H:%M)] STOP: free memory ${free}% before $r" >> $LOG; exit 3; fi
  nice -n 15 env QSPLITS=ldev,ldevc MAXLEN=2048 BATCH=4 uv run python $W/embed.py jina-code code "$r" 2>&1 \
    | grep -v -i "warn" >> $LOG
  echo "[$(date +%H:%M)] done $r (free before: ${free}%)" >> $LOG
  sleep 30
done
echo D2_EMBED_DONE >> $LOG
