"""How strict is exact-function grading? A blind judge reads the request, the developer's real change and a
predicted function that grading counted as wrong, and says whether changing that function would be a reasonable
way to address the request. Run on the agent sample (45 dev questions) for both the agent and a pipeline config.

  uv run --with pyarrow python experiments/2026-11-research/judge.py '<pipeline spec as in run.py>' [model=sonnet]
        [split=dev]
Cache: .work/cache/judge.<model>.json keyed by (question, file, function); the judge never sees which system.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

from agent import rank_of, sample
from index import Units
from lib import CACHE, WORK, git

DATA = WORK / "datasets"
PROMPT = """A developer made a change to resolve this request:
<request>
{query}
</request>

The developer's actual change (diff):
<diff>
{diff}
</diff>

A search tool suggested this function as "the code that needs to change":
<suggested file="{file}" name="{name}">
{code}
</suggested>

Is the suggested function a reasonable place to start? Answer "yes" if it IS one of the functions the developer
changed, or a function a competent developer would also reasonably change (or open first) to address the
request; "no" if it is the wrong place. Output only JSON: {{"verdict": "yes"|"no", "reason": "<one sentence>"}}"""


def patches() -> dict[str, str]:
    import pyarrow.parquet as pq

    out = {r["instance_id"]: r["patch"] for r in pq.read_table(DATA / "verified.parquet").to_pylist()}
    csv.field_size_limit(1 << 30)
    with open(DATA / "poly500.csv", newline="") as f:
        out.update({r["instance_id"]: r["patch"] for r in csv.DictReader(f)})
    return out


def diff_for(q: dict, pt: dict[str, str]) -> str:
    if q["set"] == "fresh":
        return git(q["repo"], "diff", q["commit"], q["change"]).decode(errors="replace")
    return pt[q["id"]]


def chunk_at(u: Units, commit: str, file: str, line: int) -> int | None:
    rows = [int(r) for r in u.rows(commit) if (u.file[r] == file or u.file[r].endswith("/" + file))
            and u.start[r] <= line <= u.end[r] and u.kind[r] != "module"]
    return min(rows, key=lambda r: u.end[r] - u.start[r]) if rows else None


def ask(prompt: str, model: str) -> dict:
    out = subprocess.run(["claude", "-p", "--model", model, "--tools", "", "--no-session-persistence",
                          "--setting-sources", "user", "--output-format", "json"], input=prompt,
                         capture_output=True, text=True, timeout=600)
    env = json.loads(out.stdout)
    if env.get("is_error"):
        raise RuntimeError(str(env.get("result"))[:200])
    got = json.loads(re.search(r"\{.*\}", env["result"], re.S).group(0))
    assert got["verdict"] in ("yes", "no")
    return {"verdict": got["verdict"], "reason": got.get("reason", ""), "cost_usd": env.get("total_cost_usd")}


def main() -> None:
    spec = sys.argv[1]
    args = dict(a.split("=", 1) for a in sys.argv[2:] if "=" in a)
    model, split = args.get("model", "sonnet"), args.get("split", "dev")
    qs = sample(split, 15)
    agent = json.loads((CACHE / "agent.sonnet.json").read_text())
    safe = re.sub(r"[^\w=+.-]+", "_", spec)
    pipe = {r["id"]: r for r in json.loads((WORK / "runs" / f"{safe}.{split}.json").read_text())}
    pt = patches()
    path = CACHE / f"judge.{model}.json"
    cache = json.loads(path.read_text()) if path.exists() else {}
    jobs, rows = [], []
    for q in qs:
        u = Units.load(q["repo"])
        preds = {}
        locs = agent[q["id"]]["locs"]
        if locs and rank_of(q, locs[:1]) is None:
            r = chunk_at(u, q["commit"], *locs[0])
            preds["agent"] = (u.file[r], u.name[r], r) if r is not None else None
        p = pipe[q["id"]]
        if p["rank"] != 1 and p["top"]:
            f, n = p["top"][0].rsplit(":", 1)
            r = next((int(x) for x in u.rows(q["commit"]) if u.file[x] == f and u.name[x] == n), None)
            preds["pipeline"] = (f, n, r)
        for system, pred in preds.items():
            if pred is None or pred[2] is None:
                rows.append((q, system, None))
                continue
            f, n, r = pred
            key = hashlib.sha1(f"{q['id']}|{f}|{n}".encode()).hexdigest()[:16]
            rows.append((q, system, key))
            if key not in cache:
                code = u.texts[u.key[r]].split("\n", 1)[-1]
                prompt = PROMPT.format(query=q["query"][:6000], diff=diff_for(q, pt)[:12000], file=f, name=n,
                                       code="\n".join(code.splitlines()[:120]))
                jobs.append((key, prompt))
    jobs = list(dict(jobs).items())
    with ThreadPoolExecutor(4) as pool:
        for (key, _), res in zip(jobs, pool.map(lambda j: ask(j[1], model), jobs)):
            cache[key] = res
            path.write_text(json.dumps(cache))
    for system in ("agent", "pipeline"):
        exact = sum(1 for q in qs if (rank_of(q, agent[q["id"]]["locs"][:1]) == 1 if system == "agent"
                                      else pipe[q["id"]]["rank"] == 1))
        judged = [(q, k) for q, s, k in rows if s == system]
        ok = sum(1 for _, k in judged if k and cache[k]["verdict"] == "yes")
        print(f"{system:8} n={len(qs)} exact top-1 {exact / len(qs):.0%}; misses {len(judged)}, judged reasonable "
              f"{ok} → lenient top-1 {(exact + ok) / len(qs):.0%}", flush=True)


if __name__ == "__main__":
    main()
