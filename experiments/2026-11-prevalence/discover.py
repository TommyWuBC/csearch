# Discover public repos with AI-agent commit trailers via GitHub commit search, then fetch repo metadata via GraphQL.
# Read-only GitHub use. Output: $SCRATCH/discover/commits.jsonl, candidates.json
import datetime as dt
import json
import subprocess
import sys
import time
from pathlib import Path

SCRATCH = Path(sys.argv[1])
OUT = SCRATCH / "discover"
OUT.mkdir(parents=True, exist_ok=True)
MARKERS = {
    "claude": ('"noreply@anthropic.com"', 9, 5),  # (query, slice days, pages of 100)
    "cursor": ('"cursoragent@cursor.com"', 30, 5),
    "copilot": ('"Copilot@users.noreply.github.com"', 30, 5),
}
START, END = dt.date(2025, 4, 1), dt.date(2026, 11, 20)


def gh(args, tries=8):
    for i in range(tries):
        p = subprocess.run(["gh", "api", *args], capture_output=True, text=True)
        if p.returncode == 0:
            return json.loads(p.stdout)
        if "rate limit" in (p.stdout + p.stderr).lower() or "403" in p.stderr:
            time.sleep(60 * (i + 1))
            continue
        if "422" in p.stderr:  # past 1000-result cap / bad page
            return None
        time.sleep(10)
    return None


def search_commits():
    done = OUT / "done.txt"
    seen = set(done.read_text().split("\n")) if done.exists() else set()
    with open(OUT / "commits.jsonl", "a") as f:
        for marker, (q, days, pages) in MARKERS.items():
            d = START
            while d < END:
                e = min(d + dt.timedelta(days=days - 1), END)
                for page in range(1, pages + 1):
                    key = f"{marker}|{d}|{page}"
                    if key in seen:
                        continue
                    r = gh(["-X", "GET", "search/commits", "-f", f"q={q} committer-date:{d}..{e}",
                            "-f", "per_page=100", "-f", f"page={page}"])
                    time.sleep(6.5)
                    if not r or not r.get("items"):
                        break
                    for it in r["items"]:
                        f.write(json.dumps({"marker": marker, "repo": it["repository"]["full_name"],
                                            "fork": it["repository"]["fork"], "sha": it["sha"]}) + "\n")
                    f.flush()
                    with open(done, "a") as g:
                        g.write(key + "\n")
                print(marker, d, flush=True)
                d = e + dt.timedelta(days=1)


GQL = """ r%d: repository(owner: "%s", name: "%s") { nameWithOwner stargazerCount isFork isTemplate isArchived createdAt
 pushedAt diskUsage description primaryLanguage { name } languages(first: 6, orderBy: {field: SIZE, direction: DESC}) { edges { size node { name } } }
 defaultBranchRef { name target { ... on Commit { history { totalCount } } } } }"""


def metadata():
    repos = {}
    for line in open(OUT / "commits.jsonl"):
        c = json.loads(line)
        if not c["fork"]:
            repos.setdefault(c["repo"], {"hits": 0, "markers": set()})
            repos[c["repo"]]["hits"] += 1
            repos[c["repo"]]["markers"].add(c["marker"])
    names = sorted(repos)
    meta = {}
    for i in range(0, len(names), 25):
        batch = names[i:i + 25]
        q = "query {" + "".join(GQL % (j, *n.split("/", 1)) for j, n in enumerate(batch)) + "}"
        data = {}
        for _ in range(3):
            p = subprocess.run(["gh", "api", "graphql", "-f", f"query={q}"], capture_output=True, text=True)
            try:
                data = json.loads(p.stdout).get("data") or {}  # NOT_FOUND repos still return partial data
                break
            except ValueError:
                time.sleep(20)
        for v in data.values():
            if v:
                meta[v["nameWithOwner"]] = v
        time.sleep(1)
    low = {k.lower(): v for k, v in repos.items()}
    out = []
    for n, v in meta.items():
        h = low.get(n.lower()) or {"hits": 0, "markers": set()}
        v["search_hits"], v["markers"] = h["hits"], sorted(h["markers"])
        out.append(v)
    (OUT / "candidates.json").write_text(json.dumps(out))
    print("unique repos", len(names), "with meta", len(meta), file=sys.stderr)


if __name__ == "__main__":
    search_commits() if (len(sys.argv) < 3 or sys.argv[2] == "search") else metadata()
