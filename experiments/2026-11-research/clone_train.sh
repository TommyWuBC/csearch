#!/bin/sh
# Training-only repos for the local reranker (never in the benchmark). Bare partial clones since 2022.
# Untrusted data: read through git plumbing only.
cd "$(dirname "$0")/.work/repos" || exit 1
for r in aio-libs/aiohttp Textualize/rich Textualize/textual python-poetry/poetry pypa/pip scrapy/scrapy \
         celery/celery encode/httpx eslint/eslint vuejs/core nestjs/nest withastro/astro TanStack/query \
         honojs/hono remix-run/react-router sveltejs/kit; do
  dir="$(echo "$r" | sed 's|/|__|').git"
  [ -d "$dir" ] && continue
  git clone -q --bare --filter=blob:limit=1m --shallow-since=2022-01-01 "https://github.com/$r.git" "$dir" \
    && echo "cloned $dir $(du -sh "$dir" | cut -f1)" || echo "FAILED $r"
done
