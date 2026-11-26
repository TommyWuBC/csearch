# Pick AI-heavy candidates (from screened.json) and pre-AI controls (from control_pool.json); add a coarse type label.
# usage: python3 -I select_repos.py <discover_dir> <n_ai> <n_control>  -> selected_ai.json, selected_control.json
import json
import random
import re
import sys
from pathlib import Path

D, N_AI, N_CTL = Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
CODE = {"Python", "TypeScript", "JavaScript"}
NOT_PRODUCT = re.compile(r"tutorial|template|boilerplate|starter|awesome|course|homework|dotfiles|cheat ?sheet|curated|"
                         r"learning|lessons?\b|bootcamp|example|demo\b|collection|list of|interview|leetcode|exercises?", re.I)


def kind(r):
    t = f"{r.get('description') or ''} {' '.join(x['topic']['name'] for x in (r.get('repositoryTopics') or {}).get('nodes', []))} {r['nameWithOwner']}".lower()
    if re.search(r"\bmcp\b|model context protocol", t):
        return "mcp-server"
    if re.search(r"\bcli\b|command[- ]line|terminal|\btui\b", t):
        return "cli"
    if re.search(r"\b(library|sdk|framework|package|toolkit|module|wrapper|plugin|extension|api client)\b", t):
        return "library"
    if re.search(r"\b(app|application|dashboard|platform|web|website|site|ui|frontend|server|service|bot|desktop)\b", t):
        return "app"
    return "other"


def code_bytes(r):
    return sum(e["size"] for e in (r.get("languages") or {}).get("edges", []) if e["node"]["name"] in CODE)


def main_lang(r):
    e = [e for e in (r.get("languages") or {}).get("edges", []) if e["node"]["name"] in CODE]
    return max(e, key=lambda e: e["size"])["node"]["name"] if e else "TypeScript"


rng = random.Random(1)
scr = json.loads((D / "screened.json").read_text())
ai = [r for r in scr if r.get("recent_ai_share", 0) >= 0.3 and r.get("total_commits", 0) >= 40 and r["stargazerCount"] >= 100
      and code_bytes(r) >= 350_000 and r.get("diskUsage", 0) < 1_500_000 and not r.get("isArchived")]
rng.shuffle(ai)
ai = ai[:N_AI]
for r in ai:
    r["type"] = kind(r)
    r["ai_domain"] = bool(re.search(r"\b(ai|llm|agents?|claude|gpt|openai|mcp|rag|chatbot|copilot|prompt)\b", (r.get("description") or "").lower()))
(D / "selected_ai.json").write_text(json.dumps(ai, indent=1))
print("AI selected", len(ai), "of eligible", "types", {k: sum(r["type"] == k for r in ai) for k in ("app", "cli", "library", "mcp-server", "other")})

pool = [r for r in json.loads((D / "control_pool.json").read_text())
        if not r["isFork"] and not r.get("isTemplate") and code_bytes(r) >= 350_000 and r.get("diskUsage", 0) < 1_500_000
        and not NOT_PRODUCT.search(f"{r.get('description') or ''} {r['nameWithOwner']}")]
for r in pool:
    r["type"] = kind(r)
    r["ai_domain"] = False
# stratify controls by primary language to mirror the AI sample's language mix
want = {}
for r in ai:
    lang = main_lang(r)
    want[lang] = want.get(lang, 0) + 1
ctl = []
for lang, k in want.items():
    cand = [r for r in pool if main_lang(r) == lang]
    rng.shuffle(cand)
    ctl += cand[:round(k * N_CTL / len(ai))]
(D / "selected_control.json").write_text(json.dumps(ctl, indent=1))
print("control selected", len(ctl), "of pool", len(pool), "langs", want, "types", {k: sum(r["type"] == k for r in ctl) for k in ("app", "cli", "library", "mcp-server", "other")})
