"""Search-time pick: an LLM chooses the best 5 of the first stage's top N. Cached in .work/cache/pick.<name>.json;
failed calls are never cached; a changed candidate list (fingerprint) is re-asked.

  uv run python experiments/2026-11-research/pick.py <name> <dev|test|all> '<first-stage spec>' [n=30] [model=haiku]
        [sets=swe,poly,fresh] [workers=6] [lines=40] [think=1: a few sentences of reasoning before the JSON]
        [lean=1: minimal CLI context, see lib.claude] [focus=1: signature + query-matching lines instead of the
        first lines, same line budget] [k=5: how many to pick] [order=shuffle: seeded shuffled candidate order]
Then score with: run.py <split> '<same spec> pick=<name>'
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import re
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np
from index import toks
from lib import CACHE, claude, queries
from run import Repo, candidate_fingerprint, parse, qx_cache, rank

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


def excerpt(text: str, lines: int, weight: dict[str, float] | None = None, name: str = "") -> str:
    """The first `lines` lines; with `weight` (query token -> idf), the first line, the signature (first line
    defining `name`) and the best-matching lines with their neighbours, in source order, "..." marking skipped lines.
    Never uses the gold answer."""
    rows = text.splitlines()
    if weight is None or len(rows) <= lines:
        return "\n".join(rows[:lines])
    short = re.escape(name.rsplit(".", 1)[-1])
    defines = re.compile(rf"(?<![\w$]){short}\s*[(:=<{{]|\bclass\s+{short}\b") if short else None
    # The index puts a dedented docstring before the code, so the signature is not always the first line.
    sig = next((i for i, r in enumerate(rows) if defines and defines.search(r)), 1)
    keep = {0, sig} if lines > 1 else {0}
    # sorted: set order changes with PYTHONHASHSEED, and float sums in that order flipped near-ties between runs
    score = [sum(weight.get(t, 0.0) for t in sorted(set(toks(r)))) for r in rows]
    for i in sorted(range(1, len(rows)), key=lambda i: (-score[i], i)):
        if len(keep) >= lines or score[i] <= 0:
            break
        keep.update(j for j in (i, i - 1, i + 1)[:lines - len(keep)] if 0 <= j < len(rows))
    for i in range(len(rows)):  # unused budget (few matches) goes to the top lines
        if len(keep) >= lines:
            break
        keep.add(i)
    out, prev = [], -1
    for i in sorted(keep):
        if i != prev + 1:
            out.append("    ...")
        out.append(rows[i])
        prev = i
    return "\n".join(out + (["    ..."] if prev < len(rows) - 1 else []))


def focus_weights(repo: Repo, text: str, keys: np.ndarray) -> dict[str, float]:
    """Query token -> idf over the queried snapshot's unit texts only (keys), like BM25.scores."""
    bm = repo.bm25(False)
    active = np.zeros(bm.n, bool)
    active[keys] = True
    n, out = int(active.sum()), {}
    for t in set(toks(text, drop_stop=True)):
        df = int(active[bm.post[t][0]].sum()) if t in bm.post else 0
        if df:
            out[t] = math.log(1 + (n - df + 0.5) / (df + 0.5))
    return out


def prompt_for(repo: str, query: str, cands: list[tuple[int, dict]], lines: int, think: bool = False,
               weight: dict[str, float] | None = None, k: int = 5) -> str:
    limit = min(6000, MAX_CODE_CHARS // max(len(cands), 1))
    body = "\n\n".join(f"### id={i} {c['file']}:{c['start']} {c['name']}\n" + excerpt(c["text"], lines, weight, c["name"])[:limit]
                       for i, c in cands)
    q = query if len(query) <= MAX_QUERY else query[:MAX_QUERY] + "\n[...]"
    p = PROMPT.format(repo=repo, query=q, n=len(cands), body=body)
    if k != 5:  # P10 (LOG 2026-12-25): a wider pick; k=5 keeps the prompt byte-identical (cache fingerprints)
        p = p.replace("Pick the 5 that", f"Pick the {k} that", 1).replace(
            '{"best": [<id>, <id>, <id>, <id>, <id>]}', '{"best": [' + ", ".join(["<id>"] * k) + "]}", 1)
    return p.replace("Output only JSON:", THINK, 1) if think else p


def parse_best(text: str, n: int, k: int = 5) -> list[int]:
    found = re.findall(r'\{\s*"best"\s*:\s*\[[^\]]*\]\s*\}', text)  # last one; reasoning may hold braces
    if not found:
        raise ValueError("No ranking JSON returned")
    best = json.loads(found[-1])["best"]
    if isinstance(best, list):  # small local models sometimes quote the ids ("12"); same ids, same meaning
        best = [int(i) if isinstance(i, str) and i.isdigit() else i for i in best]
    if (not isinstance(best, list) or len(best) != min(k, n)
            or any(type(i) is not int or not 0 <= i < n for i in best) or len(set(best)) != len(best)):
        raise ValueError(f"bad ids {best}")
    return best


def filled(text: str, n: int, k: int = 5) -> list[int]:
    """P10 finalist (LOG 2026-12-25): a reply with 1..k-1 valid ids (repeats dropped) is topped up in candidate (= pick) order."""
    found = re.findall(r'\{\s*"best"\s*:\s*\[[^\]]*\]\s*\}', text)
    best = json.loads(found[-1])["best"] if found else []
    best = list(dict.fromkeys(best)) if isinstance(best, list) and all(type(i) is int for i in best) else best
    if not isinstance(best, list) or not best or any(type(i) is not int or not 0 <= i < n for i in best):
        raise ValueError(f"bad ids {best}")
    return (best + [i for i in range(n) if i not in best])[:min(k, n)]


def ask(prompt: str, n: int, model: str, lean: bool = False, k: int = 5, fill: bool = False) -> dict:
    """One retry for a malformed reply (e.g. an out-of-range id); quota and CLI errors still stop the run.
    Cost and time include the failed attempt. fill: a short but valid reply is topped up (`filled`), not retried."""
    cost = wall = 0.0
    for attempt in (1, 2):
        env, seconds = claude(prompt, model, lean)
        cost, wall = cost + (env.get("total_cost_usd") or 0.0), wall + seconds
        short = False
        try:
            ids = parse_best(env.get("result", ""), n, k)
        except ValueError:
            try:
                if not fill:
                    raise
                ids, short = filled(env.get("result", ""), n, k), True
            except ValueError:
                if attempt == 2:
                    raise
                continue
        return {"ids": ids, "wall_s": round(wall, 2), "cost_usd": cost, "usage": env.get("usage"), "attempts": attempt,
                **({"filled": True} if short else {})}


def candidate(u, r: int) -> dict:
    text = u.texts[u.key[r]]
    return {"file": u.file[r], "start": int(u.start[r]), "name": u.name[r],
            "text": text.split("\n", 1)[1] if "\n" in text else ""}


def save(path, cache):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(cache))
    temporary.replace(path)


def main() -> None:
    name, split, spec = sys.argv[1:4]
    args = dict(a.split("=", 1) for a in sys.argv[4:] if "=" in a)
    n, model, lines = int(args.get("n", 30)), args.get("model", "haiku"), int(args.get("lines", 40))
    lean, k = args.get("lean") == "1", int(args.get("k", 5))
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
            shown = list(top)
            if args.get("order") == "shuffle":  # V2 (LOG 2026-12-25): same candidates, seeded per question, new order
                random.Random(q["id"]).shuffle(shown)
            cands = [(j, candidate(u, r)) for j, r in enumerate(shown)]
            weight = None
            if args.get("focus") == "1":
                x = qx_cache(cfg["qx"]).get(q["id"], {}) if cfg.get("qx") else {}
                weight = focus_weights(repo, "\n".join([q["query"], " ".join(x.get("terms", [])), x.get("code", "")]),
                                       u.key[u.rows(q["commit"])])
            prompt = prompt_for(repo_name.split("/")[1], q["query"], cands, lines, args.get("think") == "1", weight, k)
            fp = hashlib.sha1(f"{model}{' lean' if lean else ''}\n{prompt}".encode()).hexdigest()
            candidates = candidate_fingerprint(u, q, top)
            if cache.get(q["id"], {}).get("fingerprint") == fp:
                cache[q["id"]]["candidates"] = candidates
                continue
            cache.pop(q["id"], None)  # A failed refresh must not leave stale answers looking complete.
            jobs.append((q["id"], prompt, [(u.file[r], u.name[r]) for r in shown], fp, candidates))
    save(path, cache)
    failures, completed = [], 0
    with ThreadPoolExecutor(int(args.get("workers", 6))) as pool:
        futures = {pool.submit(ask, prompt, len(units), model, lean, k): (qid, units, fp, candidates)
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
                          "model": model, "n": n, "lines": lines, "lean": lean, "candidates": candidates, **res}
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
