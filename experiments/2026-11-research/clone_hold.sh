#!/bin/sh
# Held-out set (benchmark v1 holdout): repos never used for any search decision. Bare partial clones since
# 2026-07-01. Untrusted data: read through git plumbing only; nothing is checked out or run.
cd "$(dirname "$0")/.work/repos" || exit 1
for r in ansible/ansible sqlalchemy/sqlalchemy wagtail/wagtail streamlit/streamlit \
         microsoft/playwright nuxt/nuxt vitest-dev/vitest facebook/react; do
  dir="$(echo "$r" | sed 's|/|__|').git"
  [ -d "$dir" ] && { echo "have $dir"; continue; }
  git clone -q --bare --filter=blob:limit=1m --shallow-since=2026-07-01 "https://github.com/$r.git" "$dir" \
    && echo "cloned $dir $(du -sh "$dir" | cut -f1)" || echo "FAILED $r" &
done
wait
