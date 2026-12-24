"""Query expansion: before searching, an LLM (which cannot see the code) guesses likely identifiers, keywords and a
hypothetical snippet of the code that would change. run.py `qx=<name>` adds them to the keyword query.

  uv run python experiments/2026-11-research/qx.py <name> <dev|test|all> [model=haiku] [workers=6] [sets=...] [lean=1]
Cache: .work/cache/qx.<name>.json {query id: {"terms": [...], "code": "...", cost, wall}}.
"""

from __future__ import annotations

import json
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

from lib import CACHE, claude, queries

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
# "Where is X" questions (set "lookup", 2026-12-lookup): same output, worded for a question instead of a change.
LOOKUP = """A developer wants to find the code in the "{repo}" repository that this question is about:
<question>
{query}
</question>
You cannot see the repository. Guess what that code probably looks like, in this project's naming style:
1. up to 20 likely identifiers (function, method, class, variable and file names) and technical keywords;
2. a short hypothetical snippet (under 25 lines) of the function that implements it.
Output only JSON: {{"terms": ["..."], "code": "..."}}"""
# R90b (2026-12-24, mode=short): the lookup prompt with less output, so the expansion fits a 10 s search.
LOOKUP_SHORT = LOOKUP.replace("up to 20 likely", "up to 10 likely").replace("(under 25 lines)", "(under 10 lines)")
MAX_QUERY = 6000


def parse_expansion(text: str) -> dict:
    """The reply's JSON object. A reply cut off by a token cap (small local models overrun the length request) keeps
    its complete terms list and the code received so far; a reply with neither raises (never cached)."""
    if m := re.search(r"\{.*\}", text, re.S):
        try:
            return json.loads(m.group(0))
        except json.JSONDecodeError:
            pass
    out = {}
    if t := re.search(r'"terms"\s*:\s*(\[.*?\])', text, re.S):
        try:
            out["terms"] = json.loads(t.group(1))
        except json.JSONDecodeError:
            pass
    if c := re.search(r'"code"\s*:\s*"((?:[^"\\]|\\.)*)', text, re.S):
        try:
            out["code"] = json.loads('"' + re.sub(r"\\u?[0-9a-fA-F]{0,3}$|\\$", "", c.group(1)) + '"')
        except json.JSONDecodeError:
            pass
    if not out:
        raise ValueError("no terms or code in reply")
    return out


assert parse_expansion('{"terms": ["a", "b"], "code": "x = 1\\ny = \\"q') == {"terms": ["a", "b"], "code": 'x = 1\ny = "q'}
assert parse_expansion('ok {"terms": ["a"], "code": "z"}') == {"terms": ["a"], "code": "z"}


def ask(q: dict, model: str, prompt: str = PROMPT, lean: bool = False) -> dict:
    text = q["query"] if len(q["query"]) <= MAX_QUERY else q["query"][:MAX_QUERY] + "\n[...]"
    env, wall = claude(prompt.format(repo=q["repo"], query=text), model, lean)
    got = parse_expansion(env.get("result", ""))
    return {"terms": [str(t) for t in got.get("terms", [])][:30], "code": str(got.get("code", ""))[:4000],
            "cost_usd": env.get("total_cost_usd"), "wall_s": round(wall, 2), "usage": env.get("usage")}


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
            res = ask(q, args.get("model", "haiku"), (LOOKUP_SHORT if args.get("mode") == "short" else LOOKUP)
                      if q["set"] == "lookup" else
                      TERMS_ONLY if args.get("mode") == "terms" else PROMPT,
                      args.get("lean") == "1")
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
