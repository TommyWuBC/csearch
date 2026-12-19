"""Finalist pass: after a pick, an LLM reads the full code of the pick's top k (default 5) and puts them in a new
order (k > 5: chooses its best 5, the pick's top 5 then the next pool candidates). Writes a pick cache (pick.py's
format) so run.py scores it as '<same spec> pick=<name>'. With k=5 it changes acc@1/MRR only.

  uv run python experiments/2026-11-research/finalists.py <name> <dev|test|all> '<first-stage spec>' base=<pick name>
        [k=5] [lines=150] [model=haiku] [lean=1] [think=0: answer without reasoning first] [workers=6] [sets=...]
        [union=<agent cache, e.g. agent.haiku>: the pick's top 5 plus that agent's cited functions, up to k=10]
        [reuse=<finalist cache>: copy answers whose prompt is identical (same model and settings) instead of asking]
"""

from __future__ import annotations

import hashlib
import json
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed

from agent import locate
from lib import CACHE, queries
from pick import MAX_QUERY, ask, candidate, save
from run import Repo, apply_pick, candidate_fingerprint, parse, rank

PROMPT = """A developer will change the "{repo}" codebase to resolve this request:
<request>
{query}
</request>
A search narrowed it down to these {n} functions. Read their code and decide which would actually have to be edited \
to resolve the request: where the fix or the new behaviour belongs, not code that merely calls it or looks similar. \
First, in at most four short sentences, reason about what has to change and where. Then, on the last line, output \
JSON ranking all {n}, best first: {{"best": [<id>, ...]}}

{body}"""
# "Where is X" questions (set "lookup"): the change wording above makes the model answer "nothing needs to change".
LOOKUP = """A developer asked this question about the "{repo}" codebase:
<question>
{query}
</question>
A search narrowed it down to these {n} functions. Read their code and decide which one actually answers the question: \
the code that implements or explains what it asks about, not code that merely calls it or looks similar. \
First, in at most four short sentences, reason about where the answer is. Then, on the last line, output \
JSON ranking all {n}, best first: {{"best": [<id>, ...]}}

{body}"""
MAX_CHARS = 8000  # per function
REASON = "First, in at most four short sentences, reason about what has to change and where. Then, on the last line, output"
REASON_LOOKUP = "First, in at most four short sentences, reason about where the answer is. Then, on the last line, output"
DIRECT = "Output only"


def prompt_for(repo: str, query: str, cands: list[dict], lines: int, think: bool = True, lookup: bool = False) -> str:
    """Ranks all candidates when there are at most 5, else asks for the best 5."""
    body = "\n\n".join(f"### id={i} {c['file']}:{c['start']} {c['name']}\n"
                       + "\n".join(c["text"].splitlines()[:lines])[:MAX_CHARS] for i, c in enumerate(cands))
    q = query if len(query) <= MAX_QUERY else query[:MAX_QUERY] + "\n[...]"
    p = (LOOKUP if lookup else PROMPT).format(repo=repo, query=q, n=len(cands), body=body)
    if len(cands) > 5:
        p = p.replace(f"JSON ranking all {len(cands)}, best first:", "JSON with the 5 most likely, best first:", 1)
    return p if think else p.replace(REASON_LOOKUP if lookup else REASON, DIRECT, 1)


def main() -> None:
    name, split, spec = sys.argv[1:4]
    args = dict(a.split("=", 1) for a in sys.argv[4:] if "=" in a)
    model, lines, lean = args.get("model", "haiku"), int(args.get("lines", 150)), args.get("lean") == "1"
    sets = tuple(args["sets"].split(",")) if "sets" in args else None
    base = json.loads((CACHE / f"pick.{args['base']}.json").read_text())
    path = CACHE / f"pick.{name}.json"
    cache = json.loads(path.read_text()) if path.exists() else {}
    cfg = parse(spec)
    union = json.loads((CACHE / f"{args['union']}.json").read_text()) if "union" in args else None
    reuse = json.loads((CACHE / f"pick.{args['reuse']}.json").read_text()) if "reuse" in args else {}
    k = int(args.get("k", 10 if union else 5))
    by_repo, jobs = defaultdict(list), []
    for q in queries(None if split == "all" else split, sets):
        by_repo[q["repo"]].append(q)
    for repo_name, qs in sorted(by_repo.items()):
        repo = Repo(repo_name)
        u = repo.u
        for q in qs:
            b = base[q["id"]]  # KeyError: the base pick is incomplete
            if parse(b["spec"]) != cfg:
                raise ValueError(f"Base pick was made for another spec: {q['id']}")
            ranked = rank(repo, q, cfg, k=b["n"])
            if b.get("candidates") != candidate_fingerprint(u, q, ranked):
                raise ValueError(f"Stale base pick candidates: {q['id']}")
            finals = apply_pick(u, ranked, b["best"])[:5 if union else k]
            if union:  # KeyError: the agent run is incomplete
                have = {(u.file[r], u.name[r]) for r in finals}
                for r in locate(u, u.rows(q["commit"]).tolist(), union[q["id"]]["locs"]):
                    if len(finals) < k and (u.file[r], u.name[r]) not in have:
                        finals.append(r)
                        have.add((u.file[r], u.name[r]))
            prompt = prompt_for(repo_name.split("/")[1], q["query"], [candidate(u, r) for r in finals], lines,
                                args.get("think", "1") == "1", q["set"] == "lookup")
            fp = hashlib.sha1(f"{model}{' lean' if lean else ''}\n{prompt}".encode()).hexdigest()
            if cache.get(q["id"], {}).get("fingerprint") == fp:
                continue
            if reuse.get(q["id"], {}).get("fingerprint") == fp:
                cache[q["id"]] = {**reuse[q["id"]], "base": args["base"], "reused_from": args["reuse"]}
                continue
            cache.pop(q["id"], None)
            jobs.append((q["id"], prompt, [(u.file[r], u.name[r]) for r in finals], fp, b))
    save(path, cache)
    failures, completed = [], 0
    with ThreadPoolExecutor(int(args.get("workers", 6))) as pool:
        futures = {pool.submit(ask, prompt, len(units), model, lean): (qid, units, fp, b)
                   for qid, prompt, units, fp, b in jobs}
        for future in as_completed(futures):
            if future.cancelled():
                continue
            qid, units, fp, b = futures[future]
            try:
                res = future.result()
            except Exception as exc:
                failures.append(f"{qid}: {type(exc).__name__} {str(exc)[:160]}")
                for pending in futures:
                    pending.cancel()
                continue
            cache[qid] = {"best": [list(units[i]) for i in res.pop("ids")], "fingerprint": fp, "spec": b["spec"],
                          "model": model, "n": b["n"], "lines": lines, "lean": lean, "base": args["base"],
                          "candidates": b["candidates"], **res}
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
