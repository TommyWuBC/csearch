#!/bin/bash
# Product-path lookup eval (LOG 2026-12-09): csearch's own index + query code on the ldev questions of a repo subset
# chosen for questions per chunk (44 questions, ~76k chunks), so the old default fits in one night. Low priority.
cd /Users/bwu/Repositories/csearch
model=$1
REPOS="markedjs/marked microsoft/autogen pmndrs/zustand axios/axios solidjs/solid encode/httpx pypa/hatch sveltejs/kit
fastapi/fastapi python-poetry/poetry pydantic/pydantic networkx/networkx huggingface/trl pydata/xarray"
nice -n 15 uv run python experiments/2026-12-lookup/product_eval.py run $model $REPOS 2>&1 \
  | grep -v -i "warn\|INFO\|torch_dtype" >> experiments/2026-11-research/.work/lookup/product_$model.log
echo "PRODUCT_EVAL_DONE $model exit=${PIPESTATUS[0]}" >> experiments/2026-11-research/.work/lookup/product_$model.log
