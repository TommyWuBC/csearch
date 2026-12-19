#!/bin/sh
# Second held-out set (2026-11-29): 8 repos never used for any search decision, to confirm focus excerpts.
# Bare partial clones with history from 2024-07-01. Untrusted data: read through git plumbing only; nothing is
# checked out or run.
cd "$(dirname "$0")/.work/repos" || exit 1
for r in apache/airflow zulip/zulip saleor/saleor mitmproxy/mitmproxy tldraw/tldraw babel/babel outline/outline \
         directus/directus; do
  dir="$(echo "$r" | sed 's|/|__|').git"
  [ -d "$dir" ] && { echo "have $dir"; continue; }
  git clone -q --bare --filter=blob:limit=1m --shallow-since=2024-07-01 "https://github.com/$r.git" "$dir" \
    && echo "cloned $dir $(du -sh "$dir" | cut -f1)" || echo "FAILED $r" &
done
wait
