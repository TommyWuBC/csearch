# Discovery path B: repos created after Claude Code's launch (2025-02-24) with >=100 stars, via GraphQL repo search. Read-only.
# usage: python3 -I search_new.py <scratch_dir>  -> <scratch>/discover/new_repos.json (same fields as candidates.json)
import datetime as dt
import json
import subprocess
import sys
import time
from pathlib import Path

OUT = Path(sys.argv[1]) / "discover"
Q = """query($q: String!, $after: String) { search(type: REPOSITORY, query: $q, first: 50, after: $after) { pageInfo { hasNextPage endCursor }
 nodes { ... on Repository { nameWithOwner stargazerCount isFork isTemplate isArchived createdAt pushedAt diskUsage description
  primaryLanguage { name } languages(first: 6, orderBy: {field: SIZE, direction: DESC}) { edges { size node { name } } } } } } }"""
repos = {}
d = dt.date(2025, 3, 1)
while d < dt.date(2026, 11, 1):
    e = (d.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)
    for lang in ("TypeScript", "Python", "JavaScript"):
        q = f"language:{lang} stars:>=100 created:{d}..{e} fork:false size:>=1000"
        after = None
        for _ in range(4):  # <=200 per language-month, best-match order
            args = ["gh", "api", "graphql", "-f", f"query={Q}", "-f", f"q={q}"] + (["-f", f"after={after}"] if after else [])
            p = subprocess.run(args, capture_output=True, text=True)
            time.sleep(3)
            try:
                s = json.loads(p.stdout)["data"]["search"]
            except (ValueError, KeyError, TypeError):
                print("fail", q, p.stderr[:150], file=sys.stderr, flush=True)
                time.sleep(30)
                continue
            for n in s["nodes"]:
                if n and n.get("nameWithOwner"):
                    n["markers"], n["search_hits"] = ["repo-search"], 0
                    repos[n["nameWithOwner"]] = n
            if not s["pageInfo"]["hasNextPage"]:
                break
            after = s["pageInfo"]["endCursor"]
    print(d, len(repos), flush=True)
    d = e + dt.timedelta(days=1)
(OUT / "new_repos.json").write_text(json.dumps(list(repos.values())))
