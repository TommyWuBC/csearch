"""Ceiling test: index-time plain-English descriptions of implementation chunks, written by an LLM that never
sees the eval questions. Caches CACHE/<repo>.summaries.json = {chunk index: description}; resumable.

  uv run python experiments/2026-11-accuracy/summarize.py <suite set> [model=haiku]
"""

from __future__ import annotations

import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

from common import CACHE, chunks, suites
from first_stage import path_prior

BATCH, WORKERS, MAX_LINES = 30, 4, 80
PROMPT = """Below are code chunks from the "{repo}" repository, each with an id, file path and symbol name.
For each chunk write 1-2 sentences in plain everyday English: what it does, and what a developer would be trying \
to find when they need this code. Describe the behavior; don't just restate identifier names. No markdown.
Output exactly one JSON object per line, one line per chunk, nothing else: {{"i": <id>, "s": "<description>"}}

{body}"""


def describe(repo: str, batch: list[tuple[int, dict]], model: str) -> dict[str, str]:
    body = "\n\n".join(f"### id={i} file={c['file']} symbol={c['name']}\n" + "\n".join(c["text"].splitlines()[:MAX_LINES])
                       for i, c in batch)
    out = subprocess.run(["claude", "-p", "--model", model, "--tools", "", "--no-session-persistence",
                          "--setting-sources", "user", PROMPT.format(repo=repo, body=body)],
                         capture_output=True, text=True, timeout=600)
    got = {}
    for line in out.stdout.splitlines():
        try:
            row = json.loads(line.strip())
            got[str(int(row["i"]))] = str(row["s"])
        except (ValueError, KeyError, TypeError):
            continue
    if not got:
        print(f"  empty batch reply: {out.stdout[-300:]!r} {out.stderr[-300:]!r}", file=sys.stderr)
    return got


model = next((a.split("=", 1)[1] for a in sys.argv[2:] if a.startswith("model=")), "haiku")
for repo in sorted({s.repo_path for s in suites(*sys.argv[1].split(","))}):
    path = CACHE / f"{repo.name}.summaries.json"
    have = json.loads(path.read_text()) if path.exists() else {}
    todo = [(i, c) for i, c in enumerate(chunks(repo))
            if c["kind"] != "module" and path_prior(c["file"]) == 1.0 and str(i) not in have]
    batches = [todo[k : k + BATCH] for k in range(0, len(todo), BATCH)]
    with ThreadPoolExecutor(WORKERS) as pool:
        for got in pool.map(lambda b: describe(repo.name, b, model), batches):
            have.update(got)
            path.write_text(json.dumps(have))
    print(f"{repo.name}: {len(have)} descriptions ({len(todo)} requested this run)", flush=True)
