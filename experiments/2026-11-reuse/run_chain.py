"""Multi-turn variant: K tasks from one repo, removed up front, re-added one per turn in ONE Claude session.

  python run_chain.py <chain_id> <condition> <task_dir> [<task_dir> ...]
Writes chains/<chain_id>/<condition>/{turn_N.jsonl, result.json}. Never touches the source repo.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

from run_task import EXCLUDE, GUARD, HERE, MODEL, RULE, SRC_ROOT, prompt_for, score


def main() -> None:
    chain_id, condition, task_dirs = sys.argv[1], sys.argv[2], [Path(p) for p in sys.argv[3:]]
    metas = [json.loads((t / "meta.json").read_text()) for t in task_dirs]
    run_dir = HERE / "chains" / chain_id / condition
    if run_dir.exists():
        shutil.rmtree(run_dir)
    repo = run_dir / "repo"
    run_dir.mkdir(parents=True)
    subprocess.run(["rsync", "-a", *[f"--exclude={e}" for e in EXCLUDE], f"{SRC_ROOT / metas[0]['repo']}/", f"{repo}/"],
                   check=True)
    for t, m in zip(task_dirs, metas):
        (repo / m["file"]).write_text((t / "stubbed_file.txt").read_text())
    index_dir = run_dir / "guard_index"
    subprocess.run([*GUARD, "index", str(repo), str(index_dir)], check=True, cwd=HERE, capture_output=True)
    settings: dict = {}
    if condition == "hook":
        settings = {"hooks": {"PostToolUse": [{"matcher": "Write|Edit", "hooks": [
            {"type": "command", "command": GUARD[0], "args": [*GUARD[1:], "hook", str(index_dir)], "timeout": 120}]}]}}
    if condition == "rule":
        (repo / "CLAUDE.md").write_text(RULE + ((repo / "CLAUDE.md").read_text() if (repo / "CLAUDE.md").exists() else ""))

    session_id, results = None, []
    for turn, (t, m) in enumerate(zip(task_dirs, metas), start=1):
        prompt = prompt_for(m, (t / "description.txt").read_text())
        cmd = ["claude", "-p", prompt, "--model", MODEL, "--permission-mode", "acceptEdits",
               "--tools", "Read,Grep,Glob,Edit,Write", "--setting-sources", "project",
               "--settings", json.dumps(settings), "--output-format", "stream-json", "--verbose",
               "--include-hook-events"]
        if session_id:
            cmd += ["--resume", session_id]
        transcript = run_dir / f"turn_{turn}.jsonl"
        log_before = (index_dir / "hook.log").read_text() if (index_dir / "hook.log").exists() else ""
        t0 = time.time()
        with transcript.open("w") as out:
            proc = subprocess.run(cmd, cwd=repo, stdout=out, stderr=subprocess.PIPE, text=True, timeout=1800)
        events = [json.loads(x) for x in transcript.read_text().splitlines() if x.strip()]
        session_id = next((e.get("session_id") for e in events if e.get("session_id")), session_id)
        # score() reads run_dir/transcript.jsonl and the whole hook.log: give it this turn's slice
        (run_dir / "transcript.jsonl").write_text(transcript.read_text())
        full_log = (index_dir / "hook.log").read_text() if (index_dir / "hook.log").exists() else ""
        turn_index = run_dir / f"turn_{turn}_index"
        turn_index.mkdir(exist_ok=True)
        shutil.copy2(index_dir / "functions.json", turn_index / "functions.json")  # keep mtime: score() diffs against it
        (turn_index / "hook.log").write_text(full_log[len(log_before):])
        r = {"chain": chain_id, "turn": turn, "task": t.name, "condition": condition, "rc": proc.returncode,
             "wall_s": round(time.time() - t0, 1), **score(m, repo, turn_index, run_dir)}
        results.append(r)
        print(f"{chain_id} {condition} turn {turn} {t.name}: reused={r['reused']} new={r['new_functions']}", flush=True)
    (run_dir / "result.json").write_text(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()
