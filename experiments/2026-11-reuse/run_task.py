"""Run one reuse task under one condition and score it.

  python run_task.py <task_dir> <condition>      condition: baseline | hook | rule
Writes runs/<task_id>/<condition>/{transcript.jsonl, result.json}. Never touches the source repo.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).parent
CSEARCH = Path("/Users/bwu/Repositories/csearch")
SRC_ROOT = Path("/Users/bwu/Repositories")
EXCLUDE = [".git", "node_modules", "graphify-out", ".csearch", "dist", "build", ".next", ".turbo", "coverage",
           ".venv", "__pycache__", ".pytest_cache", ".claude"]
GUARD = ["uv", "run", "--quiet", "--project", str(CSEARCH), "--with", "model2vec", "python", str(HERE / "guard.py")]
RULE = ("Before writing a new function or non-trivial logic, search this repository for an existing function that "
        "already does it, and reuse it instead of re-implementing it.\n")
MODEL = __import__("os").environ.get("REUSE_MODEL", "sonnet")
TAG = "" if MODEL == "sonnet" else f"-{MODEL}"


def hook_settings(condition: str, index_dir: Path) -> dict:
    """hook = guard v1 (noisy FYI), hook2 = guard v2 (near-copies only, actionable)."""
    script = {"hook": "guard.py", "hook2": "guard2.py"}.get(condition.split("-r")[0])  # "-rN" = replicate N
    if not script:
        return {}
    cmd = [*GUARD[:-1], str(HERE / script), "hook", str(index_dir)]
    return {"hooks": {"PostToolUse": [{"matcher": "Write|Edit", "hooks": [
        {"type": "command", "command": cmd[0], "args": cmd[1:], "timeout": 120}]}]}}


def prompt_for(meta: dict, description: str) -> str:
    callers = "; ".join(meta["callers"]) or "no other code yet"
    first = meta["g_text"].strip().splitlines()[0]
    exported = "export" in first.split("(")[0] or meta["file"].endswith(".py")
    return (f"The function `{meta['g_short']}` in `{meta['file']}` was removed and needs to be added back.\n"
            f"It is referenced by: {callers}.\n\n"
            f"What it must do:\n{description.strip()}\n\n"
            f"Add `{meta['g_short']}` back to `{meta['file']}`"
            + (" (exported, as before)" if exported else "")
            + ". Make the change directly in the file; you do not need to run tests.")


def setup(task_dir: Path, run_dir: Path) -> tuple[dict, Path, Path]:
    meta = json.loads((task_dir / "meta.json").read_text())
    repo = run_dir / "repo"
    if run_dir.exists():
        shutil.rmtree(run_dir)
    run_dir.mkdir(parents=True)
    subprocess.run(["rsync", "-a", *[f"--exclude={e}" for e in EXCLUDE], f"{SRC_ROOT / meta['repo']}/", f"{repo}/"],
                   check=True)
    (repo / meta["file"]).write_text((task_dir / "stubbed_file.txt").read_text())
    index_dir = run_dir / "guard_index"  # outside the repo copy: the agent cannot read it
    subprocess.run([*GUARD, "index", str(repo), str(index_dir)], check=True, cwd=CSEARCH, capture_output=True)
    return meta, repo, index_dir


def run(task_dir: Path, condition: str) -> dict:
    run_dir = HERE / f"runs{TAG}" / task_dir.name / condition
    meta, repo, index_dir = setup(task_dir, run_dir)
    settings = hook_settings(condition, index_dir)
    if condition.split("-r")[0] == "rule":
        (repo / "CLAUDE.md").write_text(RULE + ((repo / "CLAUDE.md").read_text() if (repo / "CLAUDE.md").exists() else ""))
    prompt = prompt_for(meta, (task_dir / "description.txt").read_text())
    t0 = time.time()
    with (run_dir / "transcript.jsonl").open("w") as out:
        proc = subprocess.run(
            ["claude", "-p", prompt, "--model", MODEL, "--permission-mode", "acceptEdits",
             "--tools", "Read,Grep,Glob,Edit,Write", "--setting-sources", "project",
             "--settings", json.dumps(settings), "--output-format", "stream-json", "--verbose", "--include-hook-events",
             "--no-session-persistence"],
            cwd=repo, stdout=out, stderr=subprocess.PIPE, text=True, timeout=1800,
        )
    result = {"task": task_dir.name, "condition": condition, "rc": proc.returncode, "wall_s": round(time.time() - t0, 1),
              "stderr_tail": proc.stderr[-300:], **score(meta, repo, index_dir, run_dir)}
    (run_dir / "result.json").write_text(json.dumps(result, indent=1))
    return result


def score(meta: dict, repo: Path, index_dir: Path, run_dir: Path) -> dict:
    sys.path.insert(0, str(HERE))
    from guard import _calls, _functions  # noqa: PLC0415

    h = meta["target"]["short"]
    path = repo / meta["file"]
    funcs = _functions(path, meta["file"]) if path.exists() else []
    g = next((f for f in funcs if f["short"] == meta["g_short"]), None)
    g_text = g["text"] if g else ""
    file_text = path.read_text() if path.exists() else ""
    before = {(f["file"], f["name"]) for f in json.loads((index_dir / "functions.json").read_text())}
    changed = subprocess.run(["find", str(repo), "-newer", str(index_dir / "functions.json"), "-type", "f"],
                             capture_output=True, text=True).stdout.split()
    new_funcs = []
    for p in changed:
        rel = Path(p).relative_to(repo).as_posix()
        new_funcs += [f["name"] for f in _functions(Path(p), rel) if (f["file"], f["name"]) not in before]
    events = [json.loads(line) for line in (run_dir / "transcript.jsonl").read_text().splitlines() if line.strip()]
    final = next((e for e in reversed(events) if e.get("type") == "result"), {})
    tool_uses = [b for e in events if e.get("type") == "assistant"
                 for b in e.get("message", {}).get("content", []) if b.get("type") == "tool_use"]
    hook_log = (index_dir / "hook.log").read_text().splitlines() if (index_dir / "hook.log").exists() else []
    hook_named_target = any(re.search(rf"\b{re.escape(meta['target']['name'])}\b", line) for line in hook_log)
    read_target = any(b["name"] == "Read" and b["input"].get("file_path", "").endswith(meta["target"]["file"])
                      for b in tool_uses)
    return {
        "g_found": g is not None,
        "reused": bool(g) and (_calls(g_text, h) or re.search(rf"(?<![\w$]){re.escape(h)}(?![\w$])", g_text) is not None),
        "target_imported": re.search(rf"(?<![\w$]){re.escape(h)}(?![\w$])", file_text) is not None,
        "new_functions": [n for n in new_funcs if n.rsplit(".", 1)[-1] != meta["g_short"]],
        "read_target_file": read_target,
        "hook_fired": len(hook_log),
        "hook_named_target": hook_named_target,
        "tool_calls": len(tool_uses),
        "turns": final.get("num_turns"),
        "cost_usd": final.get("total_cost_usd"),
        "is_error": final.get("is_error"),
    }


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1]), sys.argv[2]), indent=1))
