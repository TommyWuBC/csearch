"""Secondary metric: an LLM judge (never shown the answer key) decides whether each top-5 result is a place a
developer asking the question would be satisfied to land. Verdicts cache in CACHE/judge.json keyed by
"<query id>|<file>:<start>", so results shared between configs are judged once.

  uv run python experiments/2026-11-accuracy/judge.py <suite set> '<config spec>' ...
"""

from __future__ import annotations

import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

from common import CACHE, first_hit, suites
from evaluate import parse, ranked

PATH = CACHE / "judge.json"
PROMPT = """A developer searched their codebase ("{repo}") with this question:

  "{query}"

Below are search results (code chunks). For EACH result decide: would this developer be satisfied landing here, \
i.e. is this the code that actually implements/answers what they asked (not merely related, not a test, not an \
error class that is only raised elsewhere)? Answer "yes" or "no" per result.
Output only JSON: {{"verdicts": ["yes"|"no", ...]}} with one entry per result, in order.

{body}"""


def judge(repo: str, query: str, results: list[dict]) -> list[str]:
    body = "\n\n".join(f"### result {n + 1}: {c['file']}:{c['start']}-{c['end']} {c['name']}\n"
                       + "\n".join(c["text"].splitlines()[:60]) for n, c in enumerate(results))
    out = subprocess.run(["claude", "-p", "--model", "sonnet", "--tools", "", "--no-session-persistence",
                          "--setting-sources", "user", PROMPT.format(repo=repo, query=query, body=body)],
                         capture_output=True, text=True, timeout=600)
    text = out.stdout[out.stdout.find("{"): out.stdout.rfind("}") + 1]
    try:
        verdicts = json.loads(text)["verdicts"]
    except (ValueError, KeyError):
        return []
    return [str(v).lower() for v in verdicts][: len(results)]


cache = json.loads(PATH.read_text()) if PATH.exists() else {}
sets = sys.argv[1].split(",")
for spec in sys.argv[2:]:
    cfg = parse(spec)
    jobs = []
    for suite in suites(*sets):
        for qi, q in enumerate(suite.queries):
            top = ranked(suite, qi, cfg)[:5]
            jobs.append((suite, q, top))
    todo = [(s, q, top) for s, q, top in jobs if any(f"{q.id}|{c['file']}:{c['start']}" not in cache for c in top)]
    with ThreadPoolExecutor(4) as pool:
        for (s, q, top), verdicts in zip(todo, pool.map(lambda j: judge(j[0].repo_path.name, j[1].query, j[2]), todo)):
            for c, v in zip(top, verdicts):
                cache[f"{q.id}|{c['file']}:{c['start']}"] = v
    PATH.write_text(json.dumps(cache))
    strict = judged = either = 0
    for _s, q, top in jobs:
        hit = (first_hit(top, q.expected) or 99) <= 5
        ok = any(cache.get(f"{q.id}|{c['file']}:{c['start']}") == "yes" for c in top)
        strict, judged, either = strict + hit, judged + ok, either + (hit or ok)
    n = len(jobs)
    print(f"{spec:<64} n={n} strict R@5 {strict / n:.2f}  judged R@5 {judged / n:.2f}  either {either / n:.2f}", flush=True)
