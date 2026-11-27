"""Query expansion: before searching, an LLM (which cannot see the code) guesses likely identifiers, keywords and a
hypothetical snippet of the code that would change. run.py `qx=<name>` adds them to the keyword query.

  uv run python experiments/2026-11-research/qx.py <name> <dev|test|all> [model=haiku] [workers=6] [sets=...]
Cache: .work/cache/qx.<name>.json {query id: {"terms": [...], "code": "...", cost, wall}}.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from lib import CACHE, queries

PROMPT = """A developer wants to find the code in the "{repo}" repository that would need to change for this request:
<request>
{query}
</request>
You cannot see the repository. Guess what that code probably looks like, in this project's naming style:
1. up to 20 likely identifiers (function, method, class, variable and file names) and technical keywords;
2. a short hypothetical snippet (under 25 lines) of the function that would change.
Output only JSON: {{"terms": ["..."], "code": "..."}}"""
TERMS_ONLY = """A developer wants to find the code in the "{repo}" repository that would need to change for this request:
<request>
{query}
</request>
You cannot see the repository. List up to 20 likely identifiers (function, method, class, variable and file names, \
in this project's naming style) and technical keywords for that code. Output only JSON: {{"terms": ["..."]}}"""
MAX_QUERY = 6000


def ask(q: dict, model: str, prompt: str = PROMPT) -> dict:
    t0 = time.monotonic()
    text = q["query"] if len(q["query"]) <= MAX_QUERY else q["query"][:MAX_QUERY] + "\n[...]"
    out = subprocess.run(["claude", "-p", "--model", model, "--tools", "", "--no-session-persistence",
                          "--setting-sources", "user", "--output-format", "json"], input=prompt.format(repo=q["repo"], query=text), capture_output=True, text=True, timeout=600)
    env = json.loads(out.stdout)
    if out.returncode or env.get("is_error"):  # e.g. a usage limit: never cache it
        raise RuntimeError(str(env.get("result"))[:160])
    got =json.loads(re.search(r"\{.*\}", env.get("result", ""), re.S).group(0))
    return {"terms": [str(t) for t in got.get("terms", [])][:30], "code": str(got.get("code", ""))[:4000],
            "cost_usd": env.get("total_cost_usd"), "wall_s": round(time.monotonic() - t0, 2)}


def main() -> None:
    name, split = sys.argv[1], sys.argv[2]
    args = dict(a.split("=", 1) for a in sys.argv[3:] if "=" in a)
    sets = tuple(args["sets"].split(",")) if "sets" in args else None
    path = CACHE / f"qx.{name}.json"
    cache = json.loads(path.read_text()) if path.exists() else {}
    todo = [q for q in queries(None if split == "all" else split, sets) if q["id"] not in cache]
    lock, fails = threading.Lock(), []

    def work(q):
        try:
            res = ask(q, args.get("model", "haiku"), TERMS_ONLY if args.get("mode") == "terms" else PROMPT)
        except Exception as exc:  # noqa: BLE001 - not cached; rerun retries
            fails.append(f"{q['id']}: {type(exc).__name__}")
            return
        with lock:
            cache[q["id"]] = res
            if len(cache) % 10 == 0:
                path.write_text(json.dumps(cache))

    with ThreadPoolExecutor(int(args.get("workers", 6))) as pool:
        list(pool.map(work, todo))
    path.write_text(json.dumps(cache))
    print(f"qx.{name}: asked {len(todo)}, failed {len(fails)} {fails[:5]}", flush=True)


if __name__ == "__main__":
    main()
