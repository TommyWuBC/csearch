"""Search-time pick: an LLM chooses the best 5 of the first stage's top N. Cached in .work/cache/pick.<name>.json;
failed calls are never cached; a changed candidate list (fingerprint) is re-asked.

  uv run python experiments/2026-11-research/pick.py <name> <dev|test|all> '<first-stage spec>' [n=30] [model=haiku]
        [sets=swe,poly,fresh] [workers=6] [lines=40] [think=1: a few sentences of reasoning before the JSON]
Then score with: run.py <split> '<same spec> pick=<name>'
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed

from lib import CACHE, queries
from run import Repo, candidate_fingerprint, parse, rank

PROMPT = """A developer searched the "{repo}" codebase with this request:
<request>
{query}
</request>
Below are {n} candidate code chunks. Pick the 5 that best answer the request (the code that actually implements \
what it is about, or would have to change for it), best first. Output only JSON: {{"best": [<id>, <id>, <id>, <id>, <id>]}}

{body}"""
MAX_QUERY = 6000  # characters; long issue reports are cut
MAX_CODE_CHARS = 120_000  # Line limits alone do not bound minified code or generated literals.


THINK = ("First, in at most three short sentences, reason about which behaviour the request is really about and "
         "where it would be fixed or implemented. Then, on the last line, output JSON:")


def prompt_for(repo: str, query: str, cands: list[tuple[int, dict]], lines: int, think: bool = False) -> str:
    limit = min(6000, MAX_CODE_CHARS // max(len(cands), 1))
    body = "\n\n".join(f"### id={i} {c['file']}:{c['start']} {c['name']}\n" + "\n".join(c["text"].splitlines()[:lines])[:limit]
                       for i, c in cands)
    q = query if len(query) <= MAX_QUERY else query[:MAX_QUERY] + "\n[...]"
    p = PROMPT.format(repo=repo, query=q, n=len(cands), body=body)
    return p.replace("Output only JSON:", THINK, 1) if think else p


def ask(prompt: str, n: int, model: str) -> dict:
    """One retry for a malformed reply (e.g. an out-of-range id); quota and CLI errors still stop the run."""
    try:
        return _ask_once(prompt, n, model)
    except ValueError:
        return _ask_once(prompt, n, model)


def _ask_once(prompt: str, n: int, model: str) -> dict:
    t0 = time.monotonic()
    out = subprocess.run(["claude", "-p", "--model", model, "--tools", "", "--no-session-persistence",
                          "--setting-sources", "user", "--output-format", "json"], input=prompt, capture_output=True, text=True, timeout=600)
    try:
        env = json.loads(out.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Claude returned no JSON (exit {out.returncode}): {(out.stderr or out.stdout)[-200:]}") from exc
    if out.returncode or env.get("is_error"):
        raise RuntimeError(f"Claude failed (exit {out.returncode}): {str(env.get('result') or out.stderr)[:200]}")
    found = re.findall(r'\{\s*"best"\s*:\s*\[[^\]]*\]\s*\}', env.get("result", ""))  # last one; reasoning may hold braces
    if not found:
        raise ValueError("No ranking JSON returned")
    best = json.loads(found[-1])["best"]
    if (not isinstance(best, list) or len(best) != min(5, n)
            or any(type(i) is not int or not 0 <= i < n for i in best) or len(set(best)) != len(best)):
        raise ValueError(f"bad ids {best}")
    return {"ids": best, "wall_s": round(time.monotonic() - t0, 2), "cost_usd": env.get("total_cost_usd"),
            "usage": env.get("usage")}


def save(path, cache):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(cache))
    temporary.replace(path)


def main() -> None:
    name, split, spec = sys.argv[1:4]
    args = dict(a.split("=", 1) for a in sys.argv[4:] if "=" in a)
    n, model, lines = int(args.get("n", 30)), args.get("model", "haiku"), int(args.get("lines", 40))
    sets = tuple(args["sets"].split(",")) if "sets" in args else None
    path = CACHE / f"pick.{name}.json"
    cache = json.loads(path.read_text()) if path.exists() else {}
    cfg = parse(spec)
    jobs = []
    by_repo = defaultdict(list)
    for q in queries(None if split == "all" else split, sets):
        by_repo[q["repo"]].append(q)
    for repo_name, qs in sorted(by_repo.items()):
        repo = Repo(repo_name)
        u = repo.u
        for q in qs:
            top = rank(repo, q, cfg, k=n)
            cands = [(j, {"file": u.file[r], "start": int(u.start[r]), "name": u.name[r],
                          "text": u.texts[u.key[r]].split("\n", 1)[1] if "\n" in u.texts[u.key[r]] else ""})
                     for j, r in enumerate(top)]
            prompt = prompt_for(repo_name.split("/")[1], q["query"], cands, lines, args.get("think") == "1")
            fp = hashlib.sha1(f"{model}\n{prompt}".encode()).hexdigest()
            candidates = candidate_fingerprint(u, q, top)
            if cache.get(q["id"], {}).get("fingerprint") == fp:
                cache[q["id"]]["candidates"] = candidates
                continue
            cache.pop(q["id"], None)  # A failed refresh must not leave stale answers looking complete.
            jobs.append((q["id"], prompt, [(u.file[r], u.name[r]) for r in top], fp, candidates))
    save(path, cache)
    failures, completed = [], 0
    with ThreadPoolExecutor(int(args.get("workers", 6))) as pool:
        futures = {pool.submit(ask, prompt, len(units), model): (qid, units, fp, candidates)
                   for qid, prompt, units, fp, candidates in jobs}
        for future in as_completed(futures):
            if future.cancelled():
                continue
            qid, units, fp, candidates = futures[future]
            try:
                res = future.result()
            except Exception as exc:
                failures.append(f"{qid}: {type(exc).__name__} {str(exc)[:160]}")
                for pending in futures:
                    pending.cancel()
                continue
            cache[qid] = {"best": [list(units[i]) for i in res.pop("ids")], "fingerprint": fp, "spec": spec,
                          "model": model, "n": n, "lines": lines, "candidates": candidates, **res}
            save(path, cache)
            completed += 1
    print(f"pick.{name}: queued {len(jobs)}, completed {completed}, failed {len(failures)}, "
          f"cancelled {sum(f.cancelled() for f in futures)}", flush=True)
    for f in failures[:10]:
        print("  " + f, flush=True)
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
