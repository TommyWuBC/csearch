#!/bin/sh
# Bare partial clones (blobs > 1 MB skipped) of the benchmark repos into .work/repos/<owner>__<name>.git.
# Full history for benchmark-instance repos; fresh-commit-only repos are shallow since 2026-07-01.
# Repos are untrusted data: only git plumbing reads them; nothing is checked out or run.
cd "$(dirname "$0")/.work/repos" || exit 1
full="django/django sympy/sympy sphinx-doc/sphinx matplotlib/matplotlib scikit-learn/scikit-learn astropy/astropy
pydata/xarray pytest-dev/pytest pylint-dev/pylint mwaskom/seaborn mui/material-ui sveltejs/svelte microsoft/vscode
prettier/prettier serverless/serverless tailwindlabs/tailwindcss mrdoob/three.js coder/code-server"
fresh="pandas-dev/pandas pydantic/pydantic vitejs/vite n8n-io/n8n excalidraw/excalidraw"
one() {
  dir="$(echo "$1" | tr / _ | sed 's/_/__/').git"
  [ -d "$dir" ] && { echo "have $dir"; return; }
  git clone -q --bare --filter=blob:limit=1m $2 "https://github.com/$1.git" "$dir" && echo "cloned $dir $(du -sh "$dir" | cut -f1)" || echo "FAILED $1"
}
for r in $fresh; do one "$r" "--shallow-since=2026-07-01" & done
for r in $full; do one "$r" ""; done
wait
