# Git-history measures for one (untrusted) clone at its current HEAD. Reads git data only; never runs repo code.
# usage: uv run --directory <csearch> python -I history.py <repo_dir> <out_dir> [--blame]
#   always: AI-trailer share (commits, added source lines), dedup-commit counts      -> <out>/<name>/history.json
#   --blame: blame every included file; attribute each near-copy pair (pairs.csv) to the commit that introduced the
#            later copy; diverged-clone flags                                            -> history.json + pairs_blame.csv
import csv
import json
import re
import subprocess
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from measure import EXTS, SKIP_PATH  # noqa: E402  same file filter as the duplication measures

AI = [  # (tool, regex over author/committer name+email and full message)
    ("claude", r"noreply@anthropic\.com|generated with \[?claude code|co-authored-by: claude\b|claude\[bot\]"),
    ("cursor", r"cursoragent@cursor\.com|co-authored-by: cursor\b|cursor\[bot\]|made with cursor"),
    ("copilot", r"\bcopilot@users\.noreply\.github\.com|copilot-swe-agent|co-authored-by: copilot\b"),
    ("aider", r"^aider: |\(aider\)|@aider\.chat"),
    ("codex", r"chatgpt-codex-connector|co-authored-by: codex\b|codex@openai\.com|noreply@openai\.com|generated with codex"),
    ("gemini", r"co-authored-by: gemini\b|gemini-code-assist|google-labs-jules|jules@google"),
    ("devin", r"devin-ai-integration|devin\[bot\]"),
    ("other", r"noreply@opencode\.ai|ampcode\.com|co-authored-by: (amp|opencode|windsurf|cline|roo|kiro|junie|augment)\b"),
]
AI = [(t, re.compile(r, re.I | re.M)) for t, r in AI]
_NOUN = r"(code|logic|functions?|implementations?|components?|helpers?|utils?|utilit(y|ies)|methods?|handlers?|modules?|class(es)?|hooks?|constants|types|definitions|blocks?)"
DEDUP = re.compile(  # applied to the commit SUBJECT only (bodies of squash merges are too noisy)
    rf"\b(duplicat(e|ed|ion)|redundant|repeated|copy[- ]?past(e|ed))\s+(\S+\s+){{0,2}}{_NOUN}\b|\bcode duplication\b|\breduce (code )?duplication\b"
    rf"|\b(de-?dup(e|licate)?|deduplicat\w*)\s+(\S+\s+){{0,2}}{_NOUN}\b"
    rf"|\b(extract|consolidat|unif|centraliz|shar|mov)\w*\s+(\S+\s+){{0,3}}(shared|common|reusable)\s+(\S+\s+){{0,1}}{_NOUN}\b",
    re.I)
DRY = re.compile(r"\bDRY\b(?![- ]run)")


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, errors="replace").stdout


def tool_of(text):
    return next((t for t, rx in AI if rx.search(text)), None)


def dest_path(p):
    if " => " not in p:
        return p
    m = re.match(r"(.*)\{(.*) => (.*)\}(.*)", p)
    return (m.group(1) + m.group(3) + m.group(4)).replace("//", "/") if m else p.split(" => ")[1]


def keep(rel):
    return Path(rel).suffix.lower() in EXTS and not SKIP_PATH.search(rel)


def commits(repo):
    raw = git(repo, "log", "--no-merges", "--format=%H%x1f%an <%ae>%x1f%cn <%ce>%x1f%at%x1f%B%x1e", "HEAD")
    out = {}
    for rec in raw.split("\x1e"):
        parts = rec.strip("\n").split("\x1f")
        if len(parts) < 5:
            continue
        sha, author, committer, at, msg = parts
        out[sha] = {"time": int(at), "tool": tool_of(f"{author}\n{committer}\n{msg}"), "added": 0,
                    "dedup": bool(DEDUP.search(msg.split("\n", 1)[0]) or DRY.search(msg.split("\n", 1)[0])), "subject": msg.split("\n", 1)[0][:120]}
    cur = None
    if git(repo, "config", "--get", "remote.origin.partialclonefilter").strip():
        return out  # shortcut: blob-less clone -> numstat would fetch every blob lazily; added-line counts left at 0 (controls don't use them)
    for line in git(repo, "log", "--no-merges", "--numstat", "--format=@@%H", "HEAD").splitlines():
        if line.startswith("@@"):
            cur = out.get(line[2:])
        elif cur is not None and line.count("\t") == 2:
            a, _, p = line.split("\t")
            if a.isdigit() and keep(dest_path(p)):
                cur["added"] += int(a)
    return out


def blame(repo, rel):
    """-> list of commit sha per line (1-based index = line-1)."""
    out, owners = git(repo, "blame", "-w", "--porcelain", "HEAD", "--", rel), []
    for line in out.splitlines():
        m = re.match(r"^([0-9a-f]{40}) \d+ \d+", line)
        if m:
            owners.append(m.group(1))
    return owners


def main(repo: Path, out_root: Path, do_blame: bool):
    out = out_root / repo.name
    out.mkdir(parents=True, exist_ok=True)
    cs = commits(repo)
    n = len(cs)
    ai = [c for c in cs.values() if c["tool"]]
    first_ai = min((c["time"] for c in ai), default=None)
    added_all = sum(c["added"] for c in cs.values())
    h = {"repo": repo.name, "head": git(repo, "rev-parse", "HEAD").strip(), "commits": n, "ai_commits": len(ai),
         "ai_commit_share": round(len(ai) / n, 4) if n else None,
         "ai_added_share": round(sum(c["added"] for c in ai) / added_all, 4) if added_all else None,
         "added_lines": added_all, "tools": dict(Counter(c["tool"] for c in ai)),
         "authors": len(set(git(repo, "log", "--format=%ae", "HEAD").split())),
         "first_commit": min((c["time"] for c in cs.values()), default=None), "last_commit": max((c["time"] for c in cs.values()), default=None),
         "first_ai": first_ai, "dedup_commits": sum(c["dedup"] for c in cs.values()),
         "dedup_ai_commits": sum(c["dedup"] for c in ai),
         "dedup_examples": [c["subject"] for c in cs.values() if c["dedup"]][:15]}
    if do_blame:
        pairs = list(csv.DictReader(open(out / "pairs.csv")))
        files = [f for f in git(repo, "ls-files").splitlines() if keep(f)]
        with ThreadPoolExecutor(8) as ex:
            owners = dict(zip(files, ex.map(lambda f: blame(repo, f), files)))
        surv = Counter(s for o in owners.values() for s in o)  # surviving lines per commit

        def span(f, s, e):
            return owners.get(f, [])[int(s) - 1:int(e)]

        def intro(f, s, e):
            sp = span(f, s, e)
            if not sp:
                return None
            cnt = Counter(sp)
            return max(cnt, key=lambda k: (cnt[k], -cs.get(k, {"time": 0})["time"]))

        rows, later_by_commit = [], defaultdict(lambda: defaultdict(set))
        for p in pairs:
            ia, ib = intro(p["a_file"], p["a_start"], p["a_end"]), intro(p["b_file"], p["b_start"], p["b_end"])
            if not ia or not ib or ia not in cs or ib not in cs:
                continue
            later_is_b = cs[ib]["time"] >= cs[ia]["time"]
            lc = ib if later_is_b else ia
            t = cs[lc]["time"]
            edited = []
            for side in ("a", "b"):
                sp = span(p[f"{side}_file"], p[f"{side}_start"], p[f"{side}_end"])
                edited.append(any(s != lc and s in cs and cs[s]["time"] > t for s in sp))
            r = float(p["ratio"])
            later_key = (p["b_file"], p["b_start"]) if later_is_b else (p["a_file"], p["a_start"])
            for th in (0.6, 0.8, 0.95):
                if r >= th:
                    later_by_commit[th][lc].add(later_key)
            rows.append({**p, "later": "b" if later_is_b else "a", "intro_commit": lc, "intro_tool": cs[lc]["tool"] or "",
                         "same_commit": ia == ib, "a_edited_after": edited[0], "b_edited_after": edited[1],
                         "diverged": edited[0] != edited[1]})
        with open(out / "pairs_blame.csv", "w", newline="") as fh:
            if rows:
                w = csv.DictWriter(fh, fieldnames=list(rows[0]))
                w.writeheader()
                w.writerows(rows)
        for th, by in later_by_commit.items():
            for grp, sel in (("ai", lambda c: c["tool"]), ("human", lambda c: not c["tool"]),
                             ("human_ai_era", lambda c: not c["tool"] and first_ai and c["time"] >= first_ai)):
                shas = [s for s, c in cs.items() if sel(c)]
                ev = sum(len(by.get(s, ())) for s in shas)
                add = sum(cs[s]["added"] for s in shas)
                sv = sum(surv.get(s, 0) for s in shas)
                h[f"clones_{grp}_{th}"] = ev
                h[f"added_{grp}"] = add
                h[f"surviving_{grp}"] = sv
                h[f"rate_added_{grp}_{th}"] = round(1000 * ev / add, 3) if add else None
                h[f"rate_surv_{grp}_{th}"] = round(1000 * ev / sv, 3) if sv else None
        for th in (0.6, 0.8):
            sub = [x for x in rows if float(x["ratio"]) >= th and not x["same_commit"]]
            h[f"diverged_{th}"] = sum(x["diverged"] for x in sub)
            h[f"blamed_pairs_{th}"] = len(sub)
    (out / "history.json").write_text(json.dumps(h, indent=1))
    print(json.dumps({k: h.get(k) for k in ("repo", "commits", "ai_commit_share", "ai_added_share", "dedup_commits",
                                            "rate_added_ai_0.8", "rate_added_human_0.8")}), flush=True)


if __name__ == "__main__":
    assert tool_of("x\nCo-Authored-By: Claude <noreply@anthropic.com>") == "claude" and tool_of("fix bug") is None
    assert dest_path("src/{a => b}/f.py") == "src/b/f.py" and DRY.search("DRY up auth") and not DRY.search("DRY run")
    assert DEDUP.search("Remove duplicated attachWebsocketServer module") and DEDUP.search("refactor: extract shared auth helpers")
    assert not DEDUP.search("chore: run yarn-deduplicate") and not DEDUP.search("fix duplicate key error")
    main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), "--blame" in sys.argv)
