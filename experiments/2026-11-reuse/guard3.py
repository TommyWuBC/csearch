"""Reuse guard v3 (= v2 + only NEW similarity, no same-span aliases, overlap >= 0.6):
Reuse guard v2: precision-first. Speaks only when new code is a near-copy of an existing function
(static-embedding similarity >= SIM AND token-sequence overlap >= OVERLAP), and says what to do.

  python guard2.py hook <index_dir>        (index built by guard.py)
"""

from __future__ import annotations

import difflib
import json
import re
import sys
import time
from pathlib import Path

import numpy as np

from guard import SKIP, _calls, _embed, _functions, _model, _windows

SIM, OVERLAP, TOP_K = 0.80, 0.60, 2
_TOK = re.compile(r"[A-Za-z_$][\w$]*|\d+|\S")


def _overlap(a: str, b: str) -> float:
    ta, tb = _TOK.findall(a)[:1500], _TOK.findall(b)[:1500]
    # best-matching contiguous coverage of the smaller side (copied block inside a bigger function counts)
    sm = difflib.SequenceMatcher(None, ta, tb, autojunk=False)
    matched = sum(blk.size for blk in sm.get_matching_blocks())
    return matched / max(1, min(len(ta), len(tb)))


def hook(index_dir: Path) -> None:
    t0 = time.time()
    data = json.load(sys.stdin)
    tool_input = data.get("tool_input", {})
    path = Path(tool_input.get("file_path", ""))
    project = Path(data.get("cwd") or ".")
    try:
        rel = path.resolve().relative_to(project.resolve()).as_posix()
    except ValueError:
        return
    if SKIP.search(rel) or not path.is_file():
        return
    funcs = json.loads((index_dir / "functions.json").read_text())
    known = {(f["file"], f["name"], f["hash"]) for f in funcs}
    fresh = [f for f in _functions(path, rel) if (f["file"], f["name"], f["hash"]) not in known]
    if data.get("tool_name") == "Edit" and tool_input.get("new_string"):
        src = path.read_text()
        at = src.find(tool_input["new_string"])
        if at >= 0:
            lo = src.count("\n", 0, at) + 1
            hi = lo + tool_input["new_string"].count("\n")
            fresh = [f for f in fresh if f["start"] <= hi and f["end"] >= lo]
    if not fresh:
        return
    model = _model()
    vecs = np.load(index_dir / "vectors_raw.npy")
    out, log = [], []
    prior = {(c["file"], c["name"]): i for i, c in enumerate(funcs)}
    for f in fresh:
        sims = (_embed(model, _windows(f["text"])) @ vecs.T).max(axis=0)
        old_i = prior.get((f["file"], f["name"]))  # this function existed before the edit
        old_sims = vecs[old_i] @ vecs.T if old_i is not None else None
        hits = []
        for i in np.argsort(-sims)[:10]:
            c = funcs[i]
            if sims[i] < SIM:
                break
            if (c["file"] == f["file"] and c["name"] == f["name"]) or (
                    c["short"] != f["short"] and _calls(f["text"], c["short"])):  # own definition is not a call
                continue
            if c["file"] == f["file"] and c["start"] <= f["end"] and f["start"] <= c["end"]:
                continue  # same span under another name (alias / default export)
            if old_sims is not None and old_sims[i] >= SIM:
                continue  # similarity already existed before this edit: not introduced now
            cand_path = project / c["file"]
            if not cand_path.is_file():
                continue
            lines = cand_path.read_text(errors="replace").splitlines()
            ov = _overlap(f["text"], "\n".join(lines[c["start"] - 1 : c["end"]]))
            if ov >= OVERLAP:
                hits.append((float(sims[i]), ov, c))
            if len(hits) == TOP_K:
                break
        log.append({"new": f["name"], "file": rel, "hits": [(round(s, 3), round(o, 2), c["file"], c["name"]) for s, o, c in hits]})
        for _s, ov, c in hits:
            out.append(f"- `{f['name']}` ({rel}:{f['start']}) is a near-copy of `{c['name']}` in {c['file']}:{c['start']} "
                       f"(~{ov:.0%} of its code is the same).")
    with (index_dir / "hook.log").open("a") as fh:
        fh.write(json.dumps({"t": round(time.time() - t0, 2), "tool": data.get("tool_name"), "v": 3, "results": log}) + "\n")
    if out:
        text = ("Duplicate check: code just written duplicates code that already exists in this repository.\n"
                + "\n".join(out)
                + "\nTo keep one copy, import the existing function (exporting it if necessary) or move it to a shared "
                  "module that both places use. If the copy is intentional, e.g. a package boundary, this can be ignored.")
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": text}}))


if __name__ == "__main__":
    hook(Path(sys.argv[2]))
