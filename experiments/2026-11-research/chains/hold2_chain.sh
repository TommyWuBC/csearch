#!/bin/bash
# hold2 predeclared confirmation chain (LOG.md 2026-11-29). Stops at the first failure.
set -euo pipefail
cd /Users/bwu/Repositories/csearch
R=experiments/2026-11-research
W=$R/.work
S='model=granite-r2-small hyde=haiku fuse=rrf w=1 prior=1 qx=haiku'
REPOS="apache/airflow babel/babel directus/directus mitmproxy/mitmproxy outline/outline saleor/saleor tldraw/tldraw zulip/zulip"
until grep -q EMBED_DONE $W/embed_hold2.log; do sleep 10; done
grep -qi "error\|traceback" $W/embed_hold2.log && { echo "embed failed"; exit 1; }
HYDE=haiku uv run python $R/embed.py granite-r2-small code $REPOS > $W/embed_hold2_hyde.log 2>&1
echo "[$(date +%H:%M)] embeddings done"
uv run python $R/pick.py gh-100x10-think hold2 "$S" n=100 lines=10 model=haiku think=1 > $W/pick_P_hold2.log 2>&1 &
p1=$!
uv run python $R/pick.py gh-100x10-think-focus2 hold2 "$S" n=100 lines=10 model=haiku think=1 focus=1 > $W/pick_PF_hold2.log 2>&1 &
p2=$!
wait $p1; wait $p2
echo "[$(date +%H:%M)] picks done: $(tail -1 $W/pick_P_hold2.log) | $(tail -1 $W/pick_PF_hold2.log)"
uv run python $R/finalists.py fin5nt-sonnet-gh100t hold2 "$S" base=gh-100x10-think lean=1 think=0 model=sonnet > $W/fin_F_hold2.log 2>&1 &
f1=$!
uv run python $R/finalists.py fin5nt-sonnet-focus2 hold2 "$S" base=gh-100x10-think-focus2 lean=1 think=0 model=sonnet > $W/fin_FF_hold2.log 2>&1 &
f2=$!
wait $f1; wait $f2
echo "[$(date +%H:%M)] finalists done"
uv run python $R/run.py hold2 "fuse=bm25 prior=1" "model=granite-r2-small fuse=rrf w=1 prior=1" \
  "$S pick=gh-100x10-think" "$S pick=gh-100x10-think-focus2" "$S pick=fin5nt-sonnet-gh100t" "$S pick=fin5nt-sonnet-focus2" 2>&1 | grep -E "==|ALL"
uv run python $R/compare.py hold2 "$S pick=gh-100x10-think" "$S pick=gh-100x10-think-focus2" 2>&1 | tail -3
uv run python $R/compare.py hold2 "$S pick=fin5nt-sonnet-gh100t" "$S pick=fin5nt-sonnet-focus2" 2>&1 | tail -3
echo CHAIN_DONE
