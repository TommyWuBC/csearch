"""Build reuse tasks: delete a function G that calls a cross-file helper H; agent must re-add G.

Usage: uv run python build_tasks.py <repo_name> <max_tasks>
Writes tasks/<repo>/<task_id>/{meta.json, original_G.txt} (descriptions are added by describe.py).
Only reads the source repo.
"""

from __future__ import annotations

import json
import random
import re
import sys
from pathlib import Path

from csearch.core.chunker.base import chunk_file, chunk_source, language_for_path
from csearch.core.walk import RepoWalker

ROOT = Path("/Users/bwu/Repositories")
HERE = Path(__file__).parent
SKIP = re.compile(r"(^|/)(tests?|__tests__|migrations|fixtures|vendor|examples|scripts|docs)/|\.(test|spec)\.[jt]sx?$|(^|/)test_[^/]*\.py$|\.d\.ts$")
COMMON = {"render", "get", "set", "init", "main", "run", "start", "stop", "update", "create", "delete", "load", "save",
          "handle", "parse", "format", "fetch", "send", "close", "open", "reset", "toString", "constructor", "apply"}


def functions(repo: Path):
    out = []
    for path in RepoWalker(repo).iter_source_files():
        rel = path.relative_to(repo).as_posix()
        if SKIP.search(rel):
            continue
        try:
            chunks = chunk_file(path)
        except Exception:  # noqa: BLE001 - unparsable file: skip
            continue
        for c in chunks:
            if c.kind in ("function", "method"):
                out.append({"file": rel, "start": c.start_line, "end": c.end_line, "name": c.name,
                            "short": c.name.rsplit(".", 1)[-1], "text": c.text})
    return out


def calls(text: str, name: str) -> bool:
    """Bare call `name(...)` (not `obj.name(...)`, which is usually some other object's method)."""
    return re.search(rf"(?<![\w$.]){re.escape(name)}\s*(<[^>()]*>)?\s*\(", text) is not None


def imports(file_text: str, name: str) -> bool:
    """`name` appears in an import statement of the file (real cross-file dependency)."""
    stmts = re.findall(r"^\s*(?:import|from)\b[^;]*?(?:from\s+['\"][^'\"]+['\"]|import\s+[^\n]+)", file_text, re.M | re.S)
    return any(re.search(rf"(?<![\w$]){re.escape(name)}(?![\w$])", s) for s in stmts)


def remove_import(lines: list[str], name: str) -> list[str]:
    """Drop `name` from import statements (single- or multi-line) if present."""
    out, in_import = [], False
    for line in lines:
        s = line.strip()
        starts = s.startswith(("import ", "from ")) or s.startswith("export {")
        if starts and ("{" in s and "}" not in s or s.endswith("(")):
            in_import = True
        is_import_line = starts or in_import
        if is_import_line and re.search(rf"(?<![\w$]){re.escape(name)}(?![\w$])", line):
            if re.fullmatch(rf"\s*(type\s+)?{re.escape(name)}(\s+as\s+\w+)?\s*,?\s*", line):
                line = None  # its own line inside a multi-line import
            else:
                line = re.sub(rf"(type\s+)?(?<![\w$]){re.escape(name)}(\s+as\s+\w+)?\s*,\s*", "", line, count=1)
                line = re.sub(rf",\s*(type\s+)?(?<![\w$]){re.escape(name)}(\s+as\s+\w+)?(?![\w$])", "", line, count=1)
                line = re.sub(rf"(?<![\w$]){re.escape(name)}(?![\w$])", "", line, count=1)
                if re.search(r"import\s*\{\s*\}\s*from|^\s*from\s+\S+\s+import\s*$|import\s*\(\s*\)", line):
                    line = None
        if in_import and (")" in s or "}" in s):
            in_import = False
        if line is not None:
            out.append(line)
    return out


def main() -> None:
    repo_name, max_tasks = sys.argv[1], int(sys.argv[2])
    repo = ROOT / repo_name
    funcs = functions(repo)
    by_short: dict[str, list[dict]] = {}
    for f in funcs:
        by_short.setdefault(f["short"], []).append(f)
    unique = {k: v[0] for k, v in by_short.items() if len(v) == 1 and len(k) >= 5 and k not in COMMON}

    candidates = []
    for g in funcs:
        n_lines = g["end"] - g["start"] + 1
        if not 6 <= n_lines <= 60 or g["short"] not in unique:
            continue
        g_src = (repo / g["file"]).read_text()
        same_lang = Path(g["file"]).suffix == ".py"
        helpers = [h for name, h in unique.items()
                   if name != g["short"] and h["file"] != g["file"] and h["end"] - h["start"] >= 3
                   and (Path(h["file"]).suffix == ".py") == same_lang
                   and calls(g["text"], name) and imports(g_src, name)]
        if not helpers:
            continue
        h = max(helpers, key=lambda x: x["end"] - x["start"])  # most substantial helper is the target
        # target must not be called elsewhere in G's file (otherwise the file itself is a hint)
        g_file = g_src.splitlines()
        rest = "\n".join(g_file[: g["start"] - 1] + g_file[g["end"]:])
        if calls(rest, h["short"]):
            continue
        candidates.append((g, h, [x["short"] for x in helpers]))

    random.Random(0).shuffle(candidates)
    used_files, used_helpers, made = set(), set(), 0
    for g, h, helper_names in candidates:
        if made >= max_tasks:
            break
        if g["file"] in used_files or h["short"] in used_helpers:
            continue  # spread tasks across files/helpers
        lines = (repo / g["file"]).read_text().splitlines()
        new_lines = lines[: g["start"] - 1] + lines[g["end"]:]
        for name in helper_names:
            if not calls("\n".join(new_lines), name):
                new_lines = remove_import(new_lines, name)
        new_src = "\n".join(new_lines) + "\n"
        try:  # must still parse
            if g["file"].endswith(".py"):
                compile(new_src, g["file"], "exec")
            else:
                chunk_source(language_for_path(g["file"]), g["file"], new_src)
        except Exception:  # noqa: BLE001
            continue
        if re.search(rf"(?<![\w$]){re.escape(h['short'])}(?![\w$])", new_src):
            continue  # helper name still visible in the file -> hint
        task_id = f"{repo_name}-{made:02d}-{g['short']}"
        d = HERE / "tasks" / repo_name / task_id
        d.mkdir(parents=True, exist_ok=True)
        (d / "stubbed_file.txt").write_text(new_src)
        sig = g["text"].split("{")[0] if not g["file"].endswith(".py") else g["text"].split(":\n")[0]
        callers = [f"{c['file']}:{c['start']} {c['name']}" for c in funcs
                   if c is not g and calls(c["text"], g["short"])][:3]
        meta = {"task_id": task_id, "repo": repo_name, "file": g["file"], "g_name": g["name"], "g_short": g["short"],
                "g_start": g["start"], "g_end": g["end"], "signature": sig.strip(), "g_text": g["text"],
                "target": {"file": h["file"], "name": h["name"], "short": h["short"], "start": h["start"], "end": h["end"],
                           "text": h["text"]},
                "all_helpers": helper_names, "callers": callers}
        (d / "meta.json").write_text(json.dumps(meta, indent=1))
        used_files.add(g["file"])
        used_helpers.add(h["short"])
        made += 1
        print(f"{task_id}: G={g['file']}:{g['start']} {g['name']}  H={h['file']}:{h['start']} {h['name']}")
    print(f"{repo_name}: {len(candidates)} candidates, {made} tasks")


if __name__ == "__main__":
    main()
