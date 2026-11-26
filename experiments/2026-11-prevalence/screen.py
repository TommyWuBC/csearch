# Pre-clone screen of AI-trailer candidate repos: metadata filters + AI-trailer share in the last 100 default-branch commits.
# usage: uv run --directory <csearch> python -I screen.py <discover_dir>  (reads candidates.json + new_repos.json) -> screened.json
import json
import random
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from history import tool_of  # noqa: E402

OUT = Path(sys.argv[1])
NOT_PRODUCT = re.compile(r"tutorial|template|boilerplate|starter|awesome|course|homework|dotfiles|cheat ?sheet|curated|"
                         r"learning|lessons?\b|bootcamp|example project|demo\b|prompts? collection|list of", re.I)
CODE = {"Python", "TypeScript", "JavaScript"}
H = """ r%d: repository(owner: "%s", name: "%s") { defaultBranchRef { target { ... on Commit { history(first: 50) { totalCount
 nodes { message author { name email } committer { name email } parents { totalCount } } } } } } }"""

cands = list({c["nameWithOwner"].lower(): c for f in ("new_repos.json", "candidates.json") for c in json.loads((OUT / f).read_text())}.values())
keep = []
for c in cands:
    code = sum(e["size"] for e in (c.get("languages") or {}).get("edges", []) if e["node"]["name"] in CODE)
    if c["isFork"] or c.get("isTemplate") or c["stargazerCount"] < 50 or code < 300_000:
        continue
    if NOT_PRODUCT.search(c.get("description") or "") or NOT_PRODUCT.search(c["nameWithOwner"]):
        continue
    c["code_bytes"] = code
    keep.append(c)
print("after metadata filter", len(keep), "of", len(cands), file=sys.stderr)
# commit-search hits (known AI trailers) first, then a seeded random sample of repo-search hits, capped by argv[2]
random.Random(0).shuffle(keep)
keep.sort(key=lambda c: c.get("markers") == ["repo-search"])
keep = keep[:int(sys.argv[2])] if len(sys.argv) > 2 else keep
for i in range(0, len(keep), 20):
    batch = keep[i:i + 20]
    q = "query {" + "".join(H % (j, *c["nameWithOwner"].split("/", 1)) for j, c in enumerate(batch)) + "}"
    p = subprocess.run(["gh", "api", "graphql", "-f", f"query={q}"], capture_output=True, text=True)
    data = (json.loads(p.stdout).get("data") or {}) if p.stdout.startswith("{") else {}
    for j, c in enumerate(batch):
        try:
            h = data[f"r{j}"]["defaultBranchRef"]["target"]["history"]
        except (KeyError, TypeError):
            continue
        nodes = [n for n in h["nodes"] if n["parents"]["totalCount"] < 2]
        tagged = sum(bool(tool_of(f"{n['author']['name']} <{n['author']['email']}>\n{n['committer']['name']} <{n['committer']['email']}>\n{n['message']}")) for n in nodes)
        c["total_commits"], c["recent_ai_share"] = h["totalCount"], round(tagged / len(nodes), 3) if nodes else 0
    time.sleep(1.5)
(OUT / "screened.json").write_text(json.dumps(sorted(keep, key=lambda c: -c["stargazerCount"])))
print("screened", sum("recent_ai_share" in c for c in keep), "share>=0.3:", sum(c.get("recent_ai_share", 0) >= 0.3 for c in keep), file=sys.stderr)
