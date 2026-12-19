"""Build benchmark v1 (see PLAN.md): instances → snapshot manifests, chunks (product tree-sitter chunker) and ground
truth = the innermost non-module chunks a real change edited, at the commit before the change.

  uv run --with pyarrow python experiments/2026-11-research/build.py [swe] [poly] [fresh]  (or: train, or: hold)
Writes .work/bench/queries.jsonl (rows for the sets built in this run replace earlier rows of those sets); train and
hold go to their own files, and every hold question is in split "hold".
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

from lib import BENCH, HOLD, HOLD2, HOLD3, SNAP, TRAIN, chunk_db, git, path_prior, repo_dir, slug

from csearch.core.chunker import registered_suffixes
from csearch.core.chunker.base import chunk_source, language_for_path
from csearch.core.walk import _ALWAYS_IGNORED_DIRS, _ALWAYS_IGNORED_FILES

DATA = Path(__file__).resolve().parent / ".work/datasets"
SUFFIXES = registered_suffixes()
MAX_GOLD = {"swe": 5, "poly": 5, "fresh": 3, "train": 3, "hold": 3, "hold2": 3, "hold3": 3}
CAP = {"swe": 30, "poly": 30, "fresh": 40, "train": 250, "hold": 40, "hold2": 40, "hold3": 40}
FRESH = ["django/django", "pandas-dev/pandas", "pydantic/pydantic", "scikit-learn/scikit-learn", "sveltejs/svelte",
         "vitejs/vite", "n8n-io/n8n", "excalidraw/excalidraw"]
FRESH_SINCE, FRESH_UNTIL = "2026-08-01", "2026-11-22"


def indexable(path: str) -> bool:
    parts = path.split("/")
    return (Path(path).suffix.casefold() in SUFFIXES and not any(p in _ALWAYS_IGNORED_DIRS for p in parts)
            and parts[-1] not in _ALWAYS_IGNORED_FILES and not path.endswith((".min.js", ".bundle.js")))


def changed_lines(patch: str) -> dict[str, tuple[set[int], dict[int, str]]]:
    """{old path: (removed/edited old line numbers, {insertion point p (between old lines p and p+1): first added line})}."""
    out: dict[str, tuple[set[int], dict[int, str]]] = {}
    path, old_left, new_left, cur = None, 0, 0, 0
    for line in patch.splitlines():
        if old_left <= 0 and new_left <= 0:
            if line.startswith("--- "):
                old = line[4:].split("\t")[0]
                path = old[2:] if old.startswith("a/") else None  # /dev/null: a new file has no "before"
            elif line.startswith("@@"):
                m = re.match(r"@@ -(\d+)(?:,(\d+))? \+\d+(?:,(\d+))? @@", line)
                start, old_n, new_n = int(m[1]), int(m[2] or 1), int(m[3] or 1)
                cur, old_left, new_left = (start + 1 if old_n == 0 else start), old_n, new_n
            continue
        if path is None:
            old_left -= line[:1] in (" ", "-")
            new_left -= line[:1] in (" ", "+")
            continue
        removed, inserted = out.setdefault(path, (set(), {}))
        if line.startswith(" "):
            cur, old_left, new_left = cur + 1, old_left - 1, new_left - 1
        elif line.startswith("-"):
            removed.add(cur)
            cur, old_left = cur + 1, old_left - 1
        elif line.startswith("+"):
            inserted.setdefault(cur - 1, line[1:])
            new_left -= 1
    return out


def read_blobs(repo: str, shas: list[str]) -> dict[str, str]:
    raw = git(repo, "cat-file", "--batch", data="".join(s + "\n" for s in shas).encode())
    out, i = {}, 0
    while i < len(raw):
        nl = raw.index(b"\n", i)
        head = raw[i:nl].split()
        if len(head) < 3 or head[1] != b"blob":  # "<sha> missing": a skipped >1 MB blob
            i = nl + 1
            continue
        size = int(head[2])
        out[head[0].decode()] = raw[nl + 1 : nl + 1 + size].decode("utf-8", errors="replace")
        i = nl + 1 + size + 1
    return out


_HAVE: dict[str, set] = {}


def snapshot_chunks(repo: str, commit: str, db) -> dict[str, list[dict]]:
    """Write the snapshot manifest, chunk any blob not yet in the store, return {path: chunks} for the snapshot."""
    manifest_path = SNAP / slug(repo) / f"{commit}.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text())
    else:
        rows = git(repo, "ls-tree", "-r", "-z", commit).split(b"\0")
        manifest = []
        for row in rows:
            if not row:
                continue
            meta, path = row.decode("utf-8", errors="replace").split("\t", 1)
            mode, kind, sha = meta.split()
            if kind == "blob" and mode != "120000" and indexable(path):
                manifest.append([path, sha, language_for_path(path)])
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
    if repo not in _HAVE:
        _HAVE[repo] = {(s, lang) for s, lang in db.execute("SELECT sha, lang FROM blobs")}
    have = _HAVE[repo]
    todo = sorted({(sha, lang): path for path, sha, lang in manifest if (sha, lang) not in have}.items())
    for k in range(0, len(todo), 500):
        part = todo[k : k + 500]
        texts = read_blobs(repo, [sha for (sha, _), _ in part])
        rows = []
        for (sha, lang), path in part:
            chunks = []
            if sha in texts and len(texts[sha]) < 400_000:
                try:
                    chunks = [{"start": c.start_line, "end": c.end_line, "kind": c.kind, "name": c.name, "text": c.text,
                               "doc": c.docstring} for c in chunk_source(lang, path, texts[sha])]
                except Exception:  # noqa: BLE001 - unparsable file: index nothing for it, as the product would
                    chunks = []
            rows.append((sha, lang, json.dumps(chunks)))
            have.add((sha, lang))
        db.executemany("INSERT OR REPLACE INTO blobs VALUES (?, ?, ?)", rows)
        db.commit()
    if not manifest_path.exists():
        manifest_path.write_text(json.dumps(manifest))
    return {path: (sha, lang) for path, sha, lang in manifest}


def gold_units(repo: str, commit: str, patch: str, db) -> tuple[list[dict], dict]:
    files = snapshot_chunks(repo, commit, db)
    gold, stats = {}, defaultdict(int)
    for path, (removed, inserted) in changed_lines(patch).items():
        if path not in files:
            stats["unindexed_file"] += 1
            continue
        if path_prior(path) == 0.3:  # tests/docs/examples are not "the code to change"
            stats["test_or_doc_file"] += 1
            continue
        sha, lang = files[path]
        chunks = json.loads(db.execute("SELECT chunks FROM blobs WHERE sha=? AND lang=?", (sha, lang)).fetchone()[0])
        chunks = [c for c in chunks if c["kind"] != "module"]
        points = [(n, n) for n in removed]
        for p, first in inserted.items():
            points.append((p, p + 1))
            if first[:1] in (" ", "\t"):  # an indented line appended at a body's end still belongs to that body
                points.append((p, p))
        for lo, hi in points:
            inside = [c for c in chunks if c["start"] <= lo and hi <= c["end"]]
            if inside:
                c = min(inside, key=lambda c: c["end"] - c["start"])
                gold[(path, c["name"])] = {"file": path, "name": c["name"], "kind": c["kind"], "start": c["start"],
                                           "end": c["end"]}
            else:
                stats["outside_chunks"] += 1
    return list(gold.values()), stats


def h(s: str) -> int:
    return int(hashlib.sha1(s.encode()).hexdigest(), 16)


IDENT = re.compile(r"`[^`]+`|\b[a-z]+[A-Z]\w*\b|\b[A-Za-z]+_\w+\b|\b\w+\(\)|\b[a-z_]\w*\.[a-z_]\w+\b")


def tags_for(query: str, gold: list[dict]) -> list[str]:
    tags = []
    if IDENT.search(query):
        tags.append("identifier")
    words = {w.lower() for w in re.findall(r"\w+", query)}
    if any(g["name"].split(".")[-1].lower() in words for g in gold):
        tags.append("names_target")
    return tags


def swe_instances():
    import pyarrow.parquet as pq

    rows = pq.read_table(DATA / "verified.parquet").to_pylist()
    for r in rows:
        if r["repo"] in ("psf/requests", "pallets/flask"):  # tuned on before
            continue
        yield {"id": r["instance_id"], "set": "swe", "repo": r["repo"], "commit": r["base_commit"],
               "query": r["problem_statement"], "patch": r["patch"], "lang": "python"}


def poly_instances():
    csv.field_size_limit(1 << 30)
    with open(DATA / "poly500.csv", newline="") as f:
        for r in csv.DictReader(f):
            if r["language"] in ("JavaScript", "TypeScript"):
                yield {"id": r["instance_id"], "set": "poly", "repo": r["repo"], "commit": r["base_commit"],
                       "query": r["problem_statement"], "patch": r["patch"], "lang": r["language"].lower()}


SKIP_TYPES = {"docs", "doc", "test", "tests", "tst", "ci", "build", "bld", "chore", "style", "sty", "refactor", "ref",
              "cln", "typ", "types", "deps", "dep", "release", "revert", "mnt", "maint", "wip", "lint"}


def clean_subject(s: str) -> tuple[str, str]:
    """(commit type or '', subject without tracker numbers, type prefixes or scopes)."""
    kind = ""
    s = re.sub(r"\s*\((?:(?:fix(?:es)?|closes?|see)\s+)?(?:GH-?)?#\d+\)|\s*\(no-changelog\)|\s*\bGH-?#?\d+\b", "", s,
               flags=re.I).strip()
    s = re.sub(r"^\[[^\]]*\]\s*", "", s)
    s = re.sub(r"^(?:(?:Fixed|Refs|Fixes|Fix|Closes)\s+(?:#\d+|CVE-[\d-]+)[\s,]*(?:and\s+)?)+--\s*", "", s)
    m = re.match(r"^(\w+)(\([^)]*\))?!?:\s+", s)
    if m:
        kind, s = m[1].lower(), s[m.end():]
    m = re.match(r"^(FIX|ENH|MNT|MAINT|DOC|TST|CI|API|PERF|EFF|BUG|CLN|DEP|DEPR|REF|TYP|BLD|STY)(?:/[A-Z]+)*\b:?\s+", s)
    if m:
        kind, s = m[1].lower(), s[m.end():]
    return kind, s.strip().rstrip(".")


TRAIN_REPOS = ["aio-libs/aiohttp", "Textualize/rich", "Textualize/textual", "python-poetry/poetry", "pypa/pip",
               "scrapy/scrapy", "celery/celery", "encode/httpx", "eslint/eslint", "vuejs/core", "nestjs/nest",
               "withastro/astro", "TanStack/query", "honojs/hono", "remix-run/react-router", "sveltejs/kit"]


def train_instances():
    # Same mining as the fresh set, on training-only repos and strictly before the fresh window.
    yield from fresh_instances(TRAIN_REPOS, "2022-03-01", "2026-07-31", "train")


HOLD_REPOS = ["ansible/ansible", "sqlalchemy/sqlalchemy", "wagtail/wagtail", "streamlit/streamlit",
              "microsoft/playwright", "nuxt/nuxt", "vitest-dev/vitest", "facebook/react"]  # mermaid: merge commits only


def hold_instances():
    # Same mining as the fresh set, on repos never used for any decision (clone_hold.sh).
    yield from fresh_instances(HOLD_REPOS, "2026-08-01", "2026-11-26", "hold")


HOLD2_REPOS = ["apache/airflow", "zulip/zulip", "saleor/saleor", "mitmproxy/mitmproxy", "tldraw/tldraw", "babel/babel",
               "outline/outline", "directus/directus"]  # never used before 2026-11-29 (clone_hold2.sh)


def hold2_instances():
    # Same mining and window as the first holdout, on 8 further unused repos.
    yield from fresh_instances(HOLD2_REPOS, "2026-08-01", "2026-11-26", "hold2")


HOLD3_REPOS = ["python/mypy", "mlflow/mlflow", "PrefectHQ/prefect", "langchain-ai/langchain", "puppeteer/puppeteer",
               "bokeh/bokeh", "TryGhost/Ghost", "payloadcms/payload"]  # LOG.md 2026-11-29 (day); storybook: merge commits only; optuna: 1 question


def hold3_instances():
    # Same mining and window as both holdouts, on 8 further unused repos.
    yield from fresh_instances(HOLD3_REPOS, "2026-08-01", "2026-11-26", "hold3")


def fresh_instances(repos=None, since=None, until=None, set_name="fresh"):
    for repo in repos or FRESH:
        try:
            log = git(repo, "log", "--first-parent", "--no-merges", f"--since={since or FRESH_SINCE}",
                      f"--until={until or FRESH_UNTIL}",
                      "--format=%H%x00%P%x00%s", "HEAD").decode(errors="replace")
        except Exception:  # noqa: BLE001 - not cloned (yet)
            print(f"fresh {repo}: no history available, skipped", flush=True)
            continue
        for line in log.splitlines():
            sha, parents, subject = line.split("\0")
            kind, q = clean_subject(subject)
            if (kind in SKIP_TYPES or len(q.split()) < 4 or not parents
                    or re.match(r"(?i)(bump|release|revert|merge|version|backport|prepare)", q)
                    or re.search(r"(?i)\b(typos?|dependenc\w*|deps|lint\w*|formatting|changelog|spelling)\b", subject)):
                continue
            parent = parents.split()[0]
            try:
                names = git(repo, "diff", "--name-only", parent, sha).decode().split("\n")
                src = [p for p in names if p and indexable(p) and path_prior(p) in (1.0, 0.6)]
                if not 1 <= len(src) <= 3:
                    continue
                patch = git(repo, "diff", "-U0", parent, sha, "--", *src).decode(errors="replace")
            except Exception:  # noqa: BLE001 - shallow boundary or skipped blob: drop the commit
                continue
            if sum(1 for ln in patch.splitlines() if ln[:1] in "+-" and ln[:3] not in ("+++", "---")) > 200:
                continue
            yield {"id": f"{slug(repo)}-{sha[:10]}", "set": set_name, "repo": repo, "commit": parent, "query": q,
                   "raw_subject": subject, "patch": patch, "lang": "", "change": sha}


def _selfcheck() -> None:
    patch = ("--- a/x.py\n+++ b/x.py\n@@ -3,4 +3,5 @@\n     a = 1\n-    b = 2\n+    b = 3\n     c = 4\n+    d = 5\n"
             "     return c\n@@ -20,0 +22,2 @@\n+def new():\n+    pass\n--- /dev/null\n+++ b/n.py\n@@ -0,0 +1 @@\n+x = 1\n")
    assert changed_lines(patch) == {"x.py": ({4}, {4: "    b = 3", 5: "    d = 5", 20: "def new():"})}
    assert clean_subject("Fixed #37275, Refs #24920 -- Fixed SQLite conversion.") == ("", "Fixed SQLite conversion")
    assert clean_subject("fix(css): keep url() (fix #13355)") == ("fix", "keep url()")
    assert clean_subject("BUG: plotting regressions (GH#64535)") == ("bug", "plotting regressions")


def main() -> None:
    _selfcheck()
    sets = sys.argv[1:] or ["swe", "poly", "fresh"]
    loaders = {"swe": swe_instances, "poly": poly_instances, "fresh": fresh_instances, "train": train_instances,
               "hold": hold_instances, "hold2": hold2_instances, "hold3": hold3_instances}
    for own in ("train", "hold", "hold2", "hold3"):
        if own in sets and sets != [own]:
            raise SystemExit(f"build the {own} set on its own: it goes to a separate file")
    out = {"train": TRAIN, "hold": HOLD, "hold2": HOLD2, "hold3": HOLD3}.get(sets[0], BENCH) if len(sets) == 1 else BENCH
    kept = [json.loads(line) for line in out.read_text().splitlines()] if out.exists() else []
    kept = [r for r in kept if r["set"] not in sets]
    for name in sets:
        by_repo = defaultdict(list)
        for inst in loaders[name]():
            by_repo[inst["repo"]].append(inst)
        for repo, insts in sorted(by_repo.items()):
            if not repo_dir(repo).exists():
                print(f"{name} {repo}: not cloned, skipped {len(insts)}", flush=True)
                continue
            db, n, drops = chunk_db(repo), 0, defaultdict(int)
            for inst in sorted(insts, key=lambda i: h(i["id"])):
                if n >= CAP[name]:
                    break
                try:
                    gold, _ = gold_units(repo, inst["commit"], inst["patch"], db)
                except Exception as exc:  # noqa: BLE001 - missing commit etc.
                    drops[f"error:{type(exc).__name__}"] += 1
                    continue
                if not 1 <= len(gold) <= MAX_GOLD[name]:
                    drops["no_gold" if not gold else "too_many_gold"] += 1
                    continue
                inst = {k: v for k, v in inst.items() if k != "patch"}
                split = name if name in ("hold", "hold2", "hold3") else "dev" if h("split:" + inst["id"]) % 3 == 0 else "test"
                inst.update(gold=gold, split=split,
                            tags=tags_for(inst["query"], gold))
                kept.append(inst)
                n += 1
            print(f"{name} {repo}: kept {n} of {len(insts)}; dropped {dict(drops)}", flush=True)
            out.write_text("".join(json.dumps(r) + "\n" for r in kept))


if __name__ == "__main__":
    main()
