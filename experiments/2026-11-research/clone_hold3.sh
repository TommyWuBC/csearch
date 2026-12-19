#!/bin/sh
# Third held-out set (2026-11-29, day): repos never used for any search decision, to confirm this round's changes.
# First 8 are the set; the last 4 are predeclared substitutes, used in order only if one of the 8 fails to clone or
# yields fewer than 20 questions. Bare partial clones with history from 2024-07-01. Untrusted data: read through
# git plumbing only; nothing is checked out or run.
cd "$(dirname "$0")/.work/repos" || exit 1
for r in python/mypy mlflow/mlflow PrefectHQ/prefect langchain-ai/langchain puppeteer/puppeteer \
         storybookjs/storybook TryGhost/Ghost payloadcms/payload \
         optuna/optuna bokeh/bokeh facebook/docusaurus twentyhq/twenty; do
  dir="$(echo "$r" | sed 's|/|__|').git"
  [ -d "$dir" ] && { echo "have $dir"; continue; }
  git clone -q --bare --filter=blob:limit=1m --shallow-since=2024-07-01 "https://github.com/$r.git" "$dir" \
    && echo "cloned $dir $(du -sh "$dir" | cut -f1)" || echo "FAILED $r" &
done
wait
