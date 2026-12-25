"""Turn each maintainer link into (snapshot commit, innermost function) and write review cards. No model calls.

  uv run python experiments/2026-12-lookup/resolve.py            resolve candidates -> resolved.jsonl
      [--kept: only threads kept in pass q] [--set4: only set-4 repos] [--set5: only set-5 repos]
  uv run python experiments/2026-12-lookup/resolve.py cards q|a A B   review cards for candidates A..B
  uv run python experiments/2026-12-lookup/resolve.py bench [fresh|held]   build lookup.jsonl (v1), lookup_fresh.jsonl or lookup_held.jsonl
Pass q shows only the question (queries are written and lookup-vs-not is decided before seeing any answer); pass a
adds the maintainer's answer, the resolved functions and their code, for verifying each link.
Snapshot: a permalink's own commit; for a branch link, the last first-parent commit on that branch before the comment
(the code the maintainer was looking at). Repos are bare partial clones read through git plumbing only (untrusted data:
never checked out or run); a missing repo is cloned, a missing permalink commit is fetched at depth 1.
A link whose lines sit outside every function/class (module-level code) is kept as "module" and flagged.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "2026-11-research"))
from build import h, snapshot_chunks  # noqa: E402
from lib import LOOKUP, LOOKUP_FRESH, LOOKUP_HELD, LOOKUP_SET4, LOOKUP_SET5, REPOS, chunk_db, git, path_prior, repo_dir, slug  # noqa: E402

LK = Path(__file__).resolve().parents[1] / "2026-11-research/.work/lookup"
LABELS = Path(__file__).resolve().parent / "labels.jsonl"  # the reviewer's decisions (committed; no thread text)
TEMPLATE = re.compile(r"#+ *(?:First Check|Initial Checks|Describe the bug|Description|Issue Content|Example Code)|"
                      r"- \[[xX ]\] [^-#]*|<[^>]+>|```[\s\S]*?```")
SHALLOW = "2024-05-01"
CAP = 15  # questions per repo


def ensure_clone(repo: str) -> None:
    d = repo_dir(repo)
    if not d.exists():
        subprocess.run(["git", "clone", "-q", "--bare", "--filter=blob:limit=1m", f"--shallow-since={SHALLOW}",
                        f"https://github.com/{repo}.git", str(d)], check=True, cwd=REPOS)


def has_commit(repo: str, sha: str) -> str | None:
    try:
        return git(repo, "rev-parse", "--verify", "-q", f"{sha}^{{commit}}").decode().strip()
    except subprocess.CalledProcessError:
        return None


def api_sha(path: str) -> str | None:
    out = subprocess.run(["gh", "api", path, "--jq", "if type == \"array\" then .[0].sha else .sha end"],
                         capture_output=True, text=True)
    sha = out.stdout.strip()
    return sha if out.returncode == 0 and re.fullmatch(r"[0-9a-f]{40}", sha) else None


def commit_for(repo: str, ref: str, date: str) -> str | None:
    """Local history first; for older code (before the clone's 2024-05 boundary) ask the API for the commit and fetch
    that one snapshot at depth 1."""
    if re.fullmatch(r"[0-9a-f]{7,40}", ref):
        if full := has_commit(repo, ref):
            return full
        sha = ref if len(ref) == 40 else api_sha(f"repos/{repo}/commits/{ref}")
    else:
        for name in (f"refs/heads/{ref}", "HEAD" if ref in ("main", "master") else None):
            if name:
                try:
                    out = git(repo, "rev-list", "-1", "--first-parent", f"--before={date}", name).decode().strip()
                except subprocess.CalledProcessError:
                    continue
                if out:
                    return out
        sha = api_sha(f"repos/{repo}/commits?sha={ref}&until={date}&per_page=1")
    if not sha:
        return None
    subprocess.run(["git", "-C", str(repo_dir(repo)), "fetch", "-q", "--depth=1", "--filter=blob:limit=1m",
                    "origin", f"{sha}:refs/lookup/{sha}"], capture_output=True)
    return has_commit(repo, sha)


def unit_at(repo: str, commit: str, path: str, lo: int, hi: int, db) -> dict | None:
    files = snapshot_chunks(repo, commit, db)
    if path not in files:
        return None
    sha, lang = files[path]
    chunks = json.loads(db.execute("SELECT chunks FROM blobs WHERE sha=? AND lang=?", (sha, lang)).fetchone()[0])
    real = [c for c in chunks if c["kind"] != "module"]
    inside = ([c for c in real if c["start"] <= lo and hi <= c["end"]]
              or [c for c in real if c["start"] <= lo <= c["end"]])
    if not inside:
        return {"file": path, "name": "", "kind": "module", "start": lo, "end": hi, "excerpt": ""}
    # Oversized functions and classes are both split into same-named pieces; a short class piece can be smaller than
    # the method piece around the line, so prefer functions/methods, then the smallest span.
    c = min(inside, key=lambda c: (c["kind"] == "class", c["end"] - c["start"]))
    lines = c["text"].splitlines()
    rel = max(0, lo - c["start"])
    excerpt = "\n".join(lines[:6] + (["..."] + lines[max(6, rel - 2): rel + 8] if rel > 8 else lines[6:14]))
    return {"file": path, "name": c["name"], "kind": c["kind"], "start": c["start"], "end": c["end"],
            "excerpt": excerpt[:1500]}


def candidates() -> list[dict]:
    """All mined threads, deduplicated by URL, in a fixed order (pass q indexes into this list)."""
    seen, out = set(), []
    for f in sorted(LK.glob("candidates*.jsonl"), key=lambda f: (".set5" in f.name, ".set4" in f.name, ".held" in f.name, ".fresh" in f.name, f.name)):  # earlier positions stable
        for x in f.read_text().splitlines():
            r = json.loads(x)
            if r["url"] not in seen:
                seen.add(r["url"])
                out.append(r)
    return out


def q_labels() -> dict[str, dict]:
    out = {}
    for x in LABELS.read_text().splitlines() if LABELS.exists() else []:
        rec = json.loads(x)
        if rec["stage"] == "q":
            out[rec["url"]] = rec
    return out


def resolve(kept_only: bool = False, set4: bool = False, set5: bool = False) -> None:
    """kept_only: resolve only threads kept in pass q (pass q no longer needs the code). set4: only set-4 repos (older
    sets' leftover kept threads were capped out and are not needed)."""
    rows, keep = candidates(), q_labels()
    if kept_only:
        rows = [r for r in rows if keep.get(r["url"], {}).get("keep")]
    if set4:
        s4 = set4_repos()
        rows = [r for r in rows if r["repo"] in s4]
    if set5:
        s5 = set5_repos()
        rows = [r for r in rows if r["repo"] in s5]
    out_path = LK / "resolved.jsonl"
    done = {json.loads(x)["url"] for x in out_path.read_text().splitlines()} if out_path.exists() else set()
    with out_path.open("a") as out:
        for r in rows:
            if r["url"] in done:
                continue
            try:
                ensure_clone(r["repo"])
            except subprocess.CalledProcessError:
                print(f"{r['repo']}: clone failed", file=sys.stderr)
                continue
            db, units = chunk_db(r["repo"]), []
            for a in r["answers"]:
                for ln in a["links"]:
                    commit = commit_for(r["repo"], ln["ref"], a["date"])
                    u = commit and unit_at(r["repo"], commit, ln["path"], ln["start"], ln["end"], db)
                    units.append({**ln, "date": a["date"], "commit": commit, "unit": u or None,
                                  "prior": path_prior(ln["path"])})
            out.write(json.dumps({**r, "resolved": units}) + "\n")
            out.flush()
            ok = sum(1 for x in units if x["unit"] and x["unit"]["kind"] != "module")
            print(f"{r['repo']} {r['kind']} {r['number']}: {ok}/{len(units)} links -> functions", file=sys.stderr)


def cards(mode: str, a: int, b: int) -> None:
    rows = (candidates() if mode == "q" else
            [json.loads(x) for x in (LK / "resolved.jsonl").read_text().splitlines()])[a:b]
    kept, checked = {}, set()
    for x in LABELS.read_text().splitlines() if LABELS.exists() else []:
        rec = json.loads(x)
        if rec["stage"] == "q":
            kept[rec["url"]] = rec
        else:
            checked.add(rec["url"])
    for i, r in enumerate(rows, a):
        if mode == "a" and (not kept.get(r["url"], {}).get("keep") or r["url"] in checked):
            continue
        if mode == "q" and r["url"] in kept:  # already decided in pass q
            continue
        if mode == "a":
            print(f"query: {kept[r['url']]['query']}")
        good = [x for x in r.get("resolved", []) if x["unit"] and x["unit"]["kind"] != "module" and x["prior"] == 1.0]
        print(f"#### {i} {r['repo']} {r['kind']} {r['number']} ({r['created'][:10]}) {len(good)} usable links")
        body = re.sub(r"\s+", " ", TEMPLATE.sub(" ", r["body"]))
        print(f"Q: {r['title']}\n{body[:220 if mode == 'q' else 180]}")
        if mode == "q":
            print()
            continue
        print("--- answers")
        for x in r["resolved"]:
            u = x["unit"]
            tag = "NO-COMMIT" if not x["commit"] else "NO-FILE" if not u else u["kind"]
            print(f"[{tag} prior={x['prior']}] {x['path']}#L{x['start']}-{x['end']} -> {u and u['name']}")
            if u and u["excerpt"]:
                print("    " + u["excerpt"][:420].replace("\n", "\n    "))
        for ans in r["answers"][:2]:
            text = re.sub(r"\s+", " ", ans["body"])
            print(f"A({ans['assoc']}): {text[:450]}")
        print()


def label(stage: str, a: int, b: int, picks: dict) -> None:
    """Record decisions for candidates a..b. Pass q: picks maps index -> "v" (title verbatim) or a rewritten query;
    unlisted indices are dropped. Pass a: picks maps index -> list of gold link positions (empty list = drop)."""
    rows = candidates() if stage == "q" else [json.loads(x) for x in (LK / "resolved.jsonl").read_text().splitlines()]
    seen = {json.loads(x)["url"] for x in LABELS.read_text().splitlines() if '"stage": "q"' in x} if LABELS.exists() else set()
    with LABELS.open("a") as f:
        for i in range(a, b) if stage == "q" else map(int, picks):
            r, v = rows[i], picks.get(str(i))
            if stage == "q" and r["url"] in seen and v is None:  # a range never overwrites an earlier decision
                continue
            if stage == "q":
                rec = {"url": r["url"], "stage": "q", "keep": v is not None,
                       "query": (r["title"] if v == "v" else v) if v else None,
                       "query_source": ("verbatim" if v == "v" else "rewritten") if v else None}
            else:
                rec = {"url": r["url"], "stage": "a", "gold": v}
            f.write(json.dumps(rec) + "\n")


def clean(query: str) -> str:
    """Strip issue-template tags a user would not type ("[Usage]: ", "【GRPO】", "[QUESTION] ")."""
    return re.sub(r"^(?:\s*[\[【][^\]】]{1,30}[\]】]\s*:?)+\s*", "", query).strip() or query


def fresh_repos() -> set[str]:
    return {json.loads(x)["repo"] for f in LK.glob("candidates.fresh*.jsonl") for x in f.read_text().splitlines()}


def held_repos() -> set[str]:
    return {json.loads(x)["repo"] for f in LK.glob("candidates.held*.jsonl") for x in f.read_text().splitlines()}


def set4_repos() -> set[str]:
    return {json.loads(x)["repo"] for f in LK.glob("candidates.set4*.jsonl") for x in f.read_text().splitlines()}


def set5_repos() -> set[str]:
    return {json.loads(x)["repo"] for f in LK.glob("candidates.set5*.jsonl") for x in f.read_text().splitlines()}


def bench(fresh: bool = False, held: bool = False, set4: bool = False, set5: bool = False) -> None:
    """Kept questions with verified gold -> bench/lookup.jsonl. Split by repo, balanced (see below), at most CAP/repo.
    The snapshot is the first gold link's commit; another gold link counts only if its unit exists there too.
    fresh: only the fresh-set repos -> bench/lookup_fresh.jsonl, all in split "lfresh" (v1 is never rebuilt with them)."""
    new, later, s4, s5, rows = fresh_repos(), held_repos(), set4_repos(), set5_repos(), {}
    for x in (LK / "resolved.jsonl").read_text().splitlines():
        r = json.loads(x)
        if set5 != (r["repo"] in s5):  # set 5 only in its own bench, never in an older one
            continue
        if set5 or (r["repo"] in s4 if set4 else r["repo"] not in s4 and (
                r["repo"] in later if held else (r["repo"] in new) == fresh and r["repo"] not in later)):
            rows[r["url"]] = r
    lab: dict[str, dict] = {}
    for x in LABELS.read_text().splitlines():
        rec = json.loads(x)
        lab.setdefault(rec["url"], {})[rec["stage"]] = rec  # a later decision for the same stage wins
    out = []
    for url, d in lab.items():
        if url not in rows or not (d.get("q", {}).get("keep") and d.get("a", {}).get("gold")):
            continue
        r = rows[url]
        links = [r["resolved"][k] for k in d["a"]["gold"]]
        commit, db, gold = links[0]["commit"], chunk_db(r["repo"]), {}
        for x in links:
            u = x["unit"] if x["commit"] == commit else unit_at(r["repo"], commit, x["path"], x["start"], x["end"], db)
            if u and u["kind"] != "module" and (x["commit"] == commit or u["name"] == x["unit"]["name"]):
                gold[(u["file"], u["name"])] = {k: u[k] for k in ("file", "name", "kind", "start", "end")}
        if gold:
            out.append({"id": f"{slug(r['repo'])}-{r['kind'][0]}{r['number']}", "set": "lookup",
                        "split": "", "repo": r["repo"], "commit": commit,
                        "query": clean(d["q"]["query"]), "query_source": d["q"]["query_source"],
                        "gold": list(gold.values()),
                        "url": url, "created": r["created"], "tags": [d["q"]["query_source"]]})
    per_repo: dict[str, list[dict]] = {}
    for o in sorted(out, key=lambda o: h(o["id"])):
        per_repo.setdefault(o["repo"], []).append(o)
    out = [o for rows in per_repo.values() for o in rows[:CAP]]  # one chatty repo must not dominate
    if set5:  # held-out set 5 (LOG 2026-12-25)
        for o in out:
            o["split"] = "lset5"
        LOOKUP_SET5.write_text("".join(json.dumps(o) + "\n" for o in sorted(out, key=lambda o: o["id"])))
        print(f"{len(out)} lset5 questions from {len({o['repo'] for o in out})} repos", file=sys.stderr)
        return
    if set4:  # R90b held-out set 4 (LOG 2026-12-24)
        for o in out:
            o["split"] = "lset4"
        LOOKUP_SET4.write_text("".join(json.dumps(o) + "\n" for o in sorted(out, key=lambda o: o["id"])))
        print(f"{len(out)} lset4 questions from {len({o['repo'] for o in out})} repos", file=sys.stderr)
        return
    if held:  # R90 held-out set 3 (LOG 2026-12-21)
        for o in out:
            o["split"] = "lheld"
        LOOKUP_HELD.write_text("".join(json.dumps(o) + "\n" for o in sorted(out, key=lambda o: o["id"])))
        print(f"{len(out)} lheld questions from {len({o['repo'] for o in out})} repos", file=sys.stderr)
        return
    if fresh:
        for o in out:
            o["split"] = "lfresh"
        LOOKUP_FRESH.write_text("".join(json.dumps(o) + "\n" for o in sorted(out, key=lambda o: o["id"])))
        print(f"{len(out)} lfresh questions from {len({o['repo'] for o in out})} repos", file=sys.stderr)
        return
    # Split by repo (no repo in both): repos in stable-hash order, each to the split with fewer questions so far.
    size = {"ldev": 0, "ltest": 0}
    split_of = {}
    for repo in sorted(per_repo, key=h):
        split_of[repo] = min(size, key=lambda k: (size[k], k))
        size[split_of[repo]] += min(len(per_repo[repo]), CAP)
    for o in out:
        o["split"] = split_of[o["repo"]]
    LOOKUP.write_text("".join(json.dumps(o) + "\n" for o in sorted(out, key=lambda o: o["id"])))
    print(f"{len(out)} questions: {sum(o['split'] == 'ldev' for o in out)} ldev, "
          f"{sum(o['split'] == 'ltest' for o in out)} ltest", file=sys.stderr)


if __name__ == "__main__":
    if sys.argv[1:2] == ["bench"]:
        bench(fresh=sys.argv[2:3] == ["fresh"], held=sys.argv[2:3] == ["held"], set4=sys.argv[2:3] == ["set4"],
              set5=sys.argv[2:3] == ["set5"])
    elif sys.argv[1:2] == ["label"]:
        label(sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), json.loads(sys.argv[5]))
    elif sys.argv[1:2] == ["cards"]:
        cards(sys.argv[2], int(sys.argv[3]), int(sys.argv[4]))
    else:
        resolve(kept_only="--kept" in sys.argv, set4="--set4" in sys.argv, set5="--set5" in sys.argv)
