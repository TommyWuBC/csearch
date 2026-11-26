"""A/B test: real past commits replayed as coding tasks, Claude Code (Sonnet) with vs without csearch.
Each run gets a fresh export of the repo at the commit's parent. The "cs" arm gets the `cs` command (needs
cs_server.py running) and a short note on using it; "base" gets Claude Code's normal search tools only.

  python3 experiments/2026-11-ab/ab_run.py [reps=1] [workers=4] [only=<task id>]
Writes .work/results/<task>-<arm>-r<rep>.json (resumable: finished runs are skipped).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPOS = HERE.parents[2]
RESULTS = HERE / ".work/results"
RUNS = Path("/private/tmp/claude-501/-Users-bwu-Repositories-csearch/a662cd93-9497-4ac9-b90b-d1a61a54ef6e/scratchpad/ab")
CS_NOTE = ("This repository has a semantic code search command. Run `cs \"<what you are looking for, in plain words>\"` "
           "with Bash to locate code by what it does: it prints the best-matching functions and classes with exact file "
           "paths and line ranges, best first. Prefer it over Grep/Glob for finding where behavior lives, then Read only "
           "the line ranges you need (Read with offset and limit) rather than whole files. Use Grep for exact names. If "
           "the results don't contain what you need, fall back to Grep/Glob.")
# Both arms get the same shell a normal Claude Code session would use for looking around; cs adds `cs` only.
READ_ONLY_SHELL = [f"Bash({c}:*)" for c in ("rg", "grep", "ls", "find", "cat", "head", "tail", "sed -n", "wc", "tree",
                                            "git log", "git show", "git diff", "git status", "git grep")]
TASK = ("You are working in this repository. Implement the following change:\n\n{task}\n\n"
        "Make the change directly in the code. Don't add or run tests and don't install anything. "
        "When finished, reply with one line summarizing what you changed.")


def sh(*cmd: str, cwd: Path | None = None, data: bytes | None = None) -> bytes:
    env = {**os.environ, "GIT_AUTHOR_NAME": "ab", "GIT_AUTHOR_EMAIL": "ab@local", "GIT_COMMITTER_NAME": "ab",
           "GIT_COMMITTER_EMAIL": "ab@local"}
    return subprocess.run(cmd, cwd=cwd, input=data, capture_output=True, check=True, env=env).stdout


def prepare(task: dict, rundir: Path) -> None:
    if rundir.exists():
        shutil.rmtree(rundir)
    rundir.mkdir(parents=True)
    sh("tar", "-x", "-C", str(rundir), data=sh("git", "-C", str(REPOS / task["repo"]), "archive", task["parent"]))
    sh("git", "init", "-q", cwd=rundir)
    sh("git", "add", "-A", cwd=rundir)
    sh("git", "commit", "-qm", "base", cwd=rundir)


def cs_index(rundir: Path) -> dict:
    req = urllib.request.Request("http://127.0.0.1:8765", data=json.dumps({"root": str(rundir), "index": 1}).encode())
    return json.loads(urllib.request.urlopen(req, timeout=1800).read())


def run(task: dict, arm: str, rep: int) -> dict:
    out = RESULTS / f"{task['id']}-{arm}-r{rep}.json"
    if out.exists():
        return json.loads(out.read_text())
    rundir = RUNS / f"{task['id']}-{arm}-r{rep}"
    prepare(task, rundir)
    index = cs_index(rundir) if arm == "cs" else None
    cmd = ["claude", "-p", "--model", "sonnet", "--output-format", "stream-json", "--verbose",
           "--permission-mode", "acceptEdits", "--setting-sources", "user", "--no-session-persistence",
           "--tools", "Read,Grep,Glob,Edit,Write,Bash", "--allowedTools", *READ_ONLY_SHELL]
    if arm == "cs":
        cmd += ["Bash(cs:*)", "--append-system-prompt", CS_NOTE]
    cmd += ["--", TASK.format(task=task["task"])]  # `--`: --tools takes several values and would swallow the prompt
    env = {**os.environ, "PATH": f"{HERE / 'bin'}:{os.environ['PATH']}"}
    t0 = time.time()
    proc = subprocess.run(cmd, cwd=rundir, env=env, capture_output=True, text=True, timeout=2400)
    wall = time.time() - t0
    events = []
    for line in proc.stdout.splitlines():
        try:
            events.append(json.loads(line))
        except ValueError:
            continue
    result = next((e for e in reversed(events) if e.get("type") == "result"), {})
    tools, reads, chars = Counter(), Counter(), Counter()
    kind_of = {}
    for e in events:
        msg = e.get("message") if isinstance(e.get("message"), dict) else {}
        for block in msg.get("content") or []:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "tool_use":
                name, inp = block.get("name", ""), block.get("input") or {}
                if name == "Bash" and str(inp.get("command", "")).lstrip().startswith("cs "):
                    name = "cs"
                tools[name] += 1
                kind_of[block.get("id")] = name
                if name == "Read":
                    reads["ranged" if inp.get("offset") or inp.get("limit") else "whole"] += 1
            elif block.get("type") == "tool_result":
                chars[kind_of.get(block.get("tool_use_id"), "?")] += len(json.dumps(block.get("content")))
    sh("git", "add", "-A", cwd=rundir)
    diff = sh("git", "diff", "--cached", cwd=rundir).decode(errors="replace")
    rec = {"task": task["id"], "arm": arm, "rep": rep, "wall_s": round(wall, 1), "index": index,
           "cost_usd": result.get("total_cost_usd"), "usage": result.get("usage"), "turns": result.get("num_turns"),
           "is_error": result.get("is_error"), "denials": len(result.get("permission_denials") or []),
           "denied": [f"{d.get('tool_name')}: {str((d.get('tool_input') or {}).get('command', ''))[:80]}"
                      for d in result.get("permission_denials") or []],
           "tools": tools, "reads": reads, "result_chars": chars, "summary": str(result.get("result", ""))[:300],
           "diff": diff, "exit": proc.returncode, "stderr": proc.stderr[-500:]}
    out.write_text(json.dumps(rec))
    print(f"{task['id']:22} {arm:4} r{rep} ${rec['cost_usd'] or 0:.3f} turns={rec['turns']} cs={tools['cs']} "
          f"reads={dict(reads)} diff={len(diff)}B", flush=True)
    return rec


def main() -> None:
    args = dict(a.split("=", 1) for a in sys.argv[1:] if "=" in a)
    tasks = json.loads((HERE / ".work/picked.json").read_text())
    if "only" in args:
        tasks = [t for t in tasks if t["id"] == args["only"]]
    RESULTS.mkdir(parents=True, exist_ok=True)
    jobs = [(t, arm, rep) for rep in range(int(args.get("reps", 1))) for t in tasks for arm in ("base", "cs")]
    with ThreadPoolExecutor(int(args.get("workers", 4))) as pool:
        list(pool.map(lambda j: run(*j), jobs))


if __name__ == "__main__":
    main()
