# Build a pool of pre-AI (snapshot <= 2022-06-01) human-written control repos via GraphQL repository search. Read-only.
# Snapshot (chosen after cloning): last commit before 2022-06-01 = before Copilot GA and ChatGPT; no coding agents existed.
# usage: python3 -I control_pool.py <scratch_dir>   -> <scratch>/discover/control_pool.json
import json
import subprocess
import sys
import time
from pathlib import Path

OUT = Path(sys.argv[1]) / "discover"
Q = """query($q: String!, $after: String) { search(type: REPOSITORY, query: $q, first: 50, after: $after) { pageInfo { hasNextPage endCursor }
 nodes { ... on Repository { nameWithOwner stargazerCount isFork isTemplate createdAt description
  repositoryTopics(first: 8) { nodes { topic { name } } } primaryLanguage { name } diskUsage
  languages(first: 6, orderBy: {field: SIZE, direction: DESC}) { edges { size node { name } } } } } } }"""

pool = {}
for lang in ("TypeScript", "Python", "JavaScript"):
    for lo, hi in (("2018-01-01", "2019-06-30"), ("2019-07-01", "2020-06-30"), ("2020-07-01", "2021-03-31"), ("2021-04-01", "2021-09-30")):
        q = f"language:{lang} stars:100..3000 created:{lo}..{hi} pushed:>2022-03-01 fork:false"
        after = None
        for _ in range(3):  # up to 150 per slice
            args = ["gh", "api", "graphql", "-f", f"query={Q}", "-f", f"q={q}"] + (["-f", f"after={after}"] if after else [])
            p = subprocess.run(args, capture_output=True, text=True)
            time.sleep(4)
            try:
                s = json.loads(p.stdout)["data"]["search"]
            except (ValueError, KeyError, TypeError):
                print("fail", q, p.stderr[:200], file=sys.stderr)
                time.sleep(60)
                break
            for n in s["nodes"]:
                if n and n.get("nameWithOwner"):
                    pool[n["nameWithOwner"]] = n
            if not s["pageInfo"]["hasNextPage"]:
                break
            after = s["pageInfo"]["endCursor"]
        print(lang, lo, len(pool), flush=True)
(OUT / "control_pool.json").write_text(json.dumps(list(pool.values())))
