"""End-to-end timing on real dev prompts, one call at a time: default vs lean CLI calls are interleaved (alternating
which goes first) for each model stage (query expansion; pick of 100 x 10 lines with reasoning; pick of 50 x 20
lines without; finalist re-order of the cached gh-100x10-think top 5, Haiku and Sonnet, no visible reasoning), plus local work (query and snippet embedding,
ranking). Not a quality run: answers are only checked for validity.

  uv run python experiments/2026-11-research/timing.py [n=20]
Writes .work/timing.json and prints p50 / p95 / mean per stage and mode.
"""

from __future__ import annotations

import json
import statistics
import sys
import time

from embed import load
from finalists import prompt_for as finalist_prompt
from lib import CACHE, WORK, claude, queries
from pick import candidate, parse_best, prompt_for
from qx import MAX_QUERY
from qx import PROMPT as QX
from run import Repo, apply_pick, parse, rank

SPEC = "model=granite-r2-small hyde=haiku fuse=rrf w=1 prior=1 qx=haiku"


def pct(xs: list[float], p: float) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, round(p * (len(xs) - 1)))]


def main() -> None:
    args = dict(a.split("=", 1) for a in sys.argv[1:] if "=" in a)
    n = int(args.get("n", 20))
    qs = queries("dev")
    qs = qs[:: max(1, len(qs) // n)][:n]  # spread over sets and repos
    cfg = parse(SPEC)
    base = json.loads((CACHE / "pick.gh-100x10-think.json").read_text())
    rows = []
    t0 = time.monotonic()
    encode = load("granite-r2-small")
    rows.append({"stage": "embed-model-load", "wall_s": time.monotonic() - t0})
    for i, q in enumerate(qs):
        t = time.monotonic()
        repo = Repo(q["repo"])
        load_s = time.monotonic() - t
        t = time.monotonic()
        encode([q["query"]], q=True)
        encode(["def f():\n    pass"])  # the HyDE snippet is embedded too
        embed_s = time.monotonic() - t
        t = time.monotonic()
        top = rank(repo, q, cfg, k=100)
        rank_s = time.monotonic() - t
        rows.append({"stage": "local", "id": q["id"], "repo_load_s": load_s, "embed_s": embed_s, "rank_s": rank_s})
        text = q["query"] if len(q["query"]) <= MAX_QUERY else q["query"][:MAX_QUERY] + "\n[...]"
        name = q["repo"].split("/")[1]
        cands = [(j, candidate(repo.u, r)) for j, r in enumerate(top)]
        finals = apply_pick(repo.u, top, base[q["id"]]["best"])[:5]
        final = finalist_prompt(name, q["query"], [candidate(repo.u, r) for r in finals], 150, think=False)
        prompts = {"qx": (QX.format(repo=q["repo"], query=text), 0, "haiku"),
                   "pick100t": (prompt_for(name, q["query"], cands, 10, True), len(top), "haiku"),
                   "pick50": (prompt_for(name, q["query"], cands[:50], 20), 50, "haiku"),
                   "finalist": (final, 5, "haiku"),
                   "finalist-sonnet": (final, 5, "sonnet")}
        for stage, (prompt, n_ids, model) in prompts.items():
            for lean in ((False, True) if i % 2 == 0 else (True, False)):
                env, wall = claude(prompt, model, lean)
                ok = True
                if n_ids:
                    try:
                        parse_best(env.get("result", ""), n_ids)
                    except ValueError:
                        ok = False
                rows.append({"stage": stage, "lean": lean, "id": q["id"], "wall_s": wall, "ok": ok,
                             "api_s": (env.get("duration_api_ms") or 0) / 1000, "cost_usd": env.get("total_cost_usd"),
                             "usage": env.get("usage")})
                print(stage, "lean" if lean else "default", round(wall, 2), env.get("total_cost_usd"), ok, flush=True)
    (WORK / "timing.json").write_text(json.dumps(rows))
    local = [r for r in rows if r["stage"] == "local"]
    print(f"embedding model load {rows[0]['wall_s']:.1f}s (once per process)")
    for key in ("repo_load_s", "embed_s", "rank_s"):
        xs = [r[key] for r in local]
        print(f"local {key:12} p50 {pct(xs, .5) * 1000:6.0f} ms  p95 {pct(xs, .95) * 1000:6.0f} ms")
    for stage in ("qx", "pick100t", "pick50", "finalist", "finalist-sonnet"):
        for lean in (False, True):
            sel = [r for r in rows if r["stage"] == stage and r.get("lean") == lean]
            w = [r["wall_s"] for r in sel]
            u = [r["usage"] or {} for r in sel]
            fixed = statistics.mean(x.get("cache_read_input_tokens", 0) + x.get("cache_creation_input_tokens", 0)
                                    for x in u)
            print(f"{stage:15} {'lean' if lean else 'default':7} n={len(sel)} wall p50 {pct(w, .5):5.2f}s p95 "
                  f"{pct(w, .95):5.2f}s mean {statistics.mean(w):5.2f}s  cost ${statistics.mean(r['cost_usd'] for r in sel):.5f}"
                  f"  cached+written tokens {fixed:,.0f}  invalid {sum(not r['ok'] for r in sel)}")


if __name__ == "__main__":
    main()
