"""Reuse-guard prototype: index a repo's functions; as a Claude Code PostToolUse hook, flag new code
that looks like an existing function.

  python guard.py index <repo_dir> <index_dir>      build index (function chunks + static embeddings)
  python guard.py hook  <index_dir>                 PostToolUse hook: reads hook JSON on stdin
Hook log lines go to <index_dir>/hook.log (for the experiment).
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import time
from pathlib import Path

import numpy as np

SKIP = re.compile(r"(^|/)(tests?|__tests__|migrations|fixtures|vendor)/|\.(test|spec)\.[jt]sx?$|(^|/)test_[^/]*\.py$|\.d\.ts$")
MODEL_ID = "minishlab/potion-code-16M-v2"
MIN_SIM = 0.55  # shortcut: hand-picked floor for the static model; calibrate from hook.log
TOP_K = 3
WINDOW, STRIDE = 10, 5


def _model():
    from model2vec import StaticModel

    return StaticModel.from_pretrained(MODEL_ID)


def _embed(model, texts: list[str]) -> np.ndarray:
    v = np.asarray(model.encode(texts), dtype=np.float32)
    return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)


def _functions(path: Path, rel: str):
    from csearch.core.chunker.base import chunk_file

    try:
        chunks = chunk_file(path)
    except Exception:  # noqa: BLE001 - unparsable/unsupported file
        return []
    return [{"file": rel, "start": c.start_line, "end": c.end_line, "name": c.name,
             "short": c.name.rsplit(".", 1)[-1], "text": c.text,
             "hash": hashlib.sha256(c.text.encode()).hexdigest()}
            for c in chunks if c.kind in ("function", "method") and c.end_line - c.start_line >= 2]


def build_index(repo: Path, index_dir: Path) -> None:
    from csearch.core.walk import RepoWalker

    funcs = []
    for path in RepoWalker(repo).iter_source_files():
        rel = path.relative_to(repo).as_posix()
        if not SKIP.search(rel):
            funcs.extend(_functions(path, rel))
    index_dir.mkdir(parents=True, exist_ok=True)
    model = _model()
    np.save(index_dir / "vectors.npy", _embed(model, [f"{f['file']} :: {f['name']}\n{f['text']}" for f in funcs]))
    np.save(index_dir / "vectors_raw.npy", _embed(model, [f["text"] for f in funcs]))  # code-to-code comparison
    for f in funcs:
        f["signature"] = f["text"].strip().splitlines()[0][:160]
        del f["text"]
    (index_dir / "functions.json").write_text(json.dumps(funcs))
    print(f"indexed {len(funcs)} functions", file=sys.stderr)


def _windows(text: str) -> list[str]:
    lines = text.splitlines()
    if len(lines) <= WINDOW + 2:
        return [text]
    return [text] + ["\n".join(lines[i : i + WINDOW]) for i in range(1, len(lines) - WINDOW + 1, STRIDE)]


def _calls(text: str, name: str) -> bool:
    return re.search(rf"(?<![\w$]){re.escape(name)}\s*(<[^>()]*>)?\s*\(", text) is not None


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
    current = _functions(path, rel)
    fresh = [f for f in current if (f["file"], f["name"], f["hash"]) not in known]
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
    vecs = np.load(index_dir / "vectors.npy")
    lines, log = [], []
    for f in fresh:
        q = _embed(model, _windows(f["text"]))
        sims = (q @ vecs.T).max(axis=0)
        order = np.argsort(-sims)
        picks = []
        for i in order[:50]:
            c = funcs[i]
            if sims[i] < MIN_SIM:
                break
            if (c["file"] == f["file"] and c["name"] == f["name"]) or (
                    c["short"] != f["short"] and _calls(f["text"], c["short"])):  # own definition is not a call
                continue  # itself, or already reused
            picks.append((float(sims[i]), c))
            if len(picks) == TOP_K:
                break
        log.append({"new": f["name"], "file": rel, "top": [(round(s, 3), c["file"], c["name"]) for s, c in picks]})
        if picks:
            lines.append(f"`{f['name']}` ({rel}:{f['start']}) looks similar to existing code:")
            lines += [f"  - `{c['name']}` in {c['file']}:{c['start']}: {c['signature']}  (similarity {s:.2f})"
                      for s, c in picks]
    with (index_dir / "hook.log").open("a") as fh:
        fh.write(json.dumps({"t": round(time.time() - t0, 2), "tool": data.get("tool_name"), "results": log}) + "\n")
    if lines:
        text = ("Reuse check: some code just written resembles functions that already exist in this repository.\n"
                + "\n".join(lines)
                + "\nIf one of them already does what is needed, calling it avoids duplicate logic.")
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": text}}))


if __name__ == "__main__":
    if sys.argv[1] == "index":
        build_index(Path(sys.argv[2]), Path(sys.argv[3]))
    else:
        hook(Path(sys.argv[2]))
