"""Finalist pass: after a pick, an LLM reads the full code of the pick's top k (default 5) and puts them in a new
order (k > 5: chooses its best 5, the pick's top 5 then the next pool candidates). Writes a pick cache (pick.py's
format) so run.py scores it as '<same spec> pick=<name>'. With k=5 it changes acc@1/MRR only.

  uv run python experiments/2026-11-research/finalists.py <name> <dev|test|all> '<first-stage spec>' base=<pick name>
        [k=5] [lines=150] [model=haiku] [lean=1] [think=0: answer without reasoning first] [workers=6] [sets=...]
        [union=<agent cache, e.g. agent.haiku>: the pick's top 5 plus that agent's cited functions, up to k=10]
        [extra='<spec>:<n>': add that first stage's top n units the pick's 5 lack (R90 F3, 2026-12-23)]
        [graph=<n>: relations among the candidates, plus up to n units the top 2 call or contain (G3)]
        [prompt=2: lookup prompt that spells out what counts as the answer (R90, 2026-12-21)]
        [reuse=<finalist cache>: copy answers whose prompt is identical (same model and settings) instead of asking]
"""

from __future__ import annotations

import hashlib
import json
import re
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
# R90 phase 3 (2026-12-21, prompt=2): what counts as the answer, spelled out. On lfreshc most misses were plausible
# neighbours (the function the asker names, a caller, a type declaration) instead of where the behaviour is decided.
LOOKUP2 = """A developer asked this question about the "{repo}" codebase:
<question>
{query}
</question>
A search narrowed it down to these {n} functions. Read their code and decide which one a maintainer would link to \
answer the question: the code where the behaviour asked about is actually decided or computed. Prefer it over: \
code that only calls it, dispatches to it or passes values through; type, interface or config declarations; and a \
function the asker names when that function just delegates (then the answer is the code it delegates to). If the \
asker names a function that itself contains the deciding logic, that function is the answer. \
First, in at most four short sentences, reason about where the answer is. Then, on the last line, output \
JSON ranking all {n}, best first: {{"best": [<id>, ...]}}

{body}"""
MAX_CHARS = 8000  # per function
REASON = "First, in at most four short sentences, reason about what has to change and where. Then, on the last line, output"
REASON_LOOKUP = "First, in at most four short sentences, reason about where the answer is. Then, on the last line, output"
DIRECT = "Output only"


CALL = re.compile(r"\b([A-Za-z_]\w*)\s*\(")


def graph_extra(u, rows, finals: list[int], top: int = 2, cap: int = 3) -> tuple[list[int], list[tuple[int, str, int]]]:
    """R90 G3 (2026-12-24): units the top candidates call or contain, then call/contain edges among all candidates.
    Calls are matched by name (`name(`) to implementation units of the same snapshot, same file first; a name with
    more than 3 matches elsewhere is skipped as ambiguous."""
    rows = [r for r in rows if u.impl[r]]
    short = defaultdict(list)
    for r in rows:
        short[u.name[r].rsplit(".", 1)[-1]].append(r)

    def callees(r: int) -> list[int]:
        out = []
        for name in dict.fromkeys(CALL.findall(u.texts[u.key[r]].split("\n", 1)[-1])):
            hits = [x for x in short.get(name, []) if u.name[x] != u.name[r]]
            same = [x for x in hits if u.file[x] == u.file[r]]
            out += same[:1] if same else hits[:1] if len(hits) <= 3 else []
        return out

    def inside(r: int) -> list[int]:  # nested functions/closures, not a class's ordinary methods
        if u.kind[r] == "class":
            return []
        return [x for x in rows if u.file[x] == u.file[r] and x != r and u.start[x] > u.start[r]
                and u.end[x] <= u.end[r]]

    have, out = {(u.file[r], u.name[r]) for r in finals}, list(finals)
    for r in finals[:top]:
        for x in inside(r) + callees(r):
            if len(out) >= len(finals) + cap:
                break
            if (u.file[x], u.name[x]) not in have:
                out.append(x)
                have.add((u.file[x], u.name[x]))
    edges = []
    for i, a in enumerate(out):
        called = {u.name[x] for x in callees(a)}
        for j, b in enumerate(out):
            if i != j and u.name[b] in called:
                edges.append((i, "calls", j))
            elif i != j and u.file[a] == u.file[b] and u.start[b] > u.start[a] and u.end[b] <= u.end[a]:
                edges.append((j, "is inside", i))
    return out, edges


def prompt_for(repo: str, query: str, cands: list[dict], lines: int, think: bool = True, lookup: bool = False,
               version: str = "1", edges: list[tuple[int, str, int]] | None = None) -> str:
    """Ranks all candidates when there are at most 5, else asks for the best 5."""
    body = "\n\n".join(f"### id={i} {c['file']}:{c['start']} {c['name']}\n"
                       + "\n".join(c["text"].splitlines()[:lines])[:MAX_CHARS] for i, c in enumerate(cands))
    if edges:
        body += ("\n\n### Relations between these functions (from the code)\n" + "; ".join(
            f"id={a} {rel} id={b}" for a, rel, b in edges) + "\nA function that only calls, wraps or contains the "
            "code doing the work is usually not the answer; the one doing the work is.")
    q = query if len(query) <= MAX_QUERY else query[:MAX_QUERY] + "\n[...]"
    p = (LOOKUP2 if lookup and version == "2" else LOOKUP if lookup else PROMPT).format(repo=repo, query=q,
                                                                                      n=len(cands), body=body)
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
    extra = (parse(args["extra"].rsplit(":", 1)[0]), int(args["extra"].rsplit(":", 1)[1])) if "extra" in args else None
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
            finals = apply_pick(u, ranked, b["best"])[:5 if union or extra else k]
            if extra:  # R90 F3: the expanded first stage's best units that the pick's five lack
                have = {(u.file[r], u.name[r]) for r in finals}
                for r in rank(repo, q, extra[0], k=50):
                    if len(finals) >= 5 + extra[1]:
                        break
                    if (u.file[r], u.name[r]) not in have:
                        finals.append(r)
                        have.add((u.file[r], u.name[r]))
            if union:  # KeyError: the agent run is incomplete
                have = {(u.file[r], u.name[r]) for r in finals}
                for r in locate(u, u.rows(q["commit"]).tolist(), union[q["id"]]["locs"]):
                    if len(finals) < k and (u.file[r], u.name[r]) not in have:
                        finals.append(r)
                        have.add((u.file[r], u.name[r]))
            edges = None
            if "graph" in args:  # R90 G3: relations among the candidates (+ up to <graph> called/nested units)
                finals, edges = graph_extra(u, u.rows(q["commit"]).tolist(), finals, cap=int(args["graph"]))
            prompt = prompt_for(repo_name.split("/")[1], q["query"], [candidate(u, r) for r in finals], lines,
                                args.get("think", "1") == "1", q["set"] == "lookup", args.get("prompt", "1"), edges)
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
        futures = {pool.submit(ask, prompt, len(units), model, lean, 5, k > 5 and not (union or extra)): (qid, units, fp, b)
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
