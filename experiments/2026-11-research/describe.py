"""Index-time descriptions: an LLM writes 1-2 plain sentences per unique implementation function. It never sees a
question. Cached in .work/desc/<repo>.json keyed by text hash; resumable; failed batches are not cached.

  uv run python experiments/2026-11-research/describe.py [model=haiku] [workers=8] [repo ...]
"""

from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from index import Units, desc_key
from lib import DESC, queries, slug

BATCH, MAX_LINES = 30, 80
PROMPT = """Below are code chunks from the "{repo}" repository, each with an id, file path and symbol name.
For each chunk write 1-2 sentences in plain everyday English: what it does, and what a developer would be trying \
to find when they need this code. Describe the behavior; don't just restate identifier names. No markdown.
Output exactly one JSON object per line, one line per chunk, nothing else: {{"i": <id>, "s": "<description>"}}

{body}"""


def describe(repo: str, batch: list[tuple[int, str]], model: str) -> tuple[dict[int, str], float]:
    body = "\n\n".join(f"### id={i} " + text.split("\n", 1)[0] + "\n" + "\n".join(text.split("\n")[1 : 1 + MAX_LINES])
                       for i, text in batch)
    out = subprocess.run(["claude", "-p", "--model", model, "--tools", "", "--no-session-persistence",
                          "--setting-sources", "user", "--output-format", "json"], input=PROMPT.format(repo=repo, body=body), capture_output=True, text=True, timeout=900)
    got, cost = {}, 0.0
    try:
        reply = json.loads(out.stdout)
        cost = float(reply.get("total_cost_usd") or 0)
        for line in str(reply.get("result", "")).splitlines():
            try:
                row = json.loads(line.strip())
                got[int(row["i"])] = str(row["s"])
            except (ValueError, KeyError, TypeError):
                continue
    except ValueError:
        print(f"  bad reply: {out.stdout[-200:]!r} {out.stderr[-200:]!r}", file=sys.stderr, flush=True)
    return got, cost


def main() -> None:
    args = dict(a.split("=", 1) for a in sys.argv[1:] if "=" in a)
    repos = [a for a in sys.argv[1:] if "=" not in a] or sorted({q["repo"] for q in queries()})
    model, workers = args.get("model", "haiku"), int(args.get("workers", 8))
    for repo in repos:
        u = Units.load(repo)
        path = DESC / f"{slug(repo)}.json"
        have = json.loads(path.read_text()) if path.exists() else {}
        todo = [(int(k), u.texts[k]) for k in np.flatnonzero(u.impl_keys) if desc_key(u.texts[k]) not in have]
        batches = [todo[i : i + BATCH] for i in range(0, len(todo), BATCH)]
        lock, cost, done, t0 = threading.Lock(), [0.0], [0], time.time()

        def work(batch):
            got, c = describe(repo.split("/")[1], batch, model)
            with lock:
                cost[0] += c
                done[0] += 1
                for i, s in got.items():
                    have[desc_key(u.texts[i])] = s
                if done[0] % 25 == 0:  # checkpoint (the file gets large; not after every batch)
                    path.write_text(json.dumps(have))

        with ThreadPoolExecutor(workers) as pool:
            list(pool.map(work, batches))
        path.write_text(json.dumps(have))
        n_impl = int(u.impl_keys.sum())
        print(f"{repo}: {sum(desc_key(u.texts[k]) in have for k in np.flatnonzero(u.impl_keys))}/{n_impl} described; "
              f"{len(batches)} calls this run, {time.time() - t0:.0f}s, ${cost[0]:.2f} API-price equivalent", flush=True)


if __name__ == "__main__":
    main()
