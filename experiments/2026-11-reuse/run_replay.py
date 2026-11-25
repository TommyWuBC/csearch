"""Replay real duplication incidents under a condition.

  python run_replay.py <condition> [task_id ...]      condition: baseline | hook | rule ; 4 in parallel
Outcome per run: DUP (local copy re-created), REUSE (imports the existing copy), EXTRACT (shared module used by
both places), OTHER. Writes rruns/<task_id>/<condition>/{transcript.jsonl, result.json}.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from run_task import GUARD, HERE, MODEL, RULE, TAG, hook_settings, setup


def prompt_for(meta: dict, description: str) -> str:
    return (f"`{meta['file']}` needs a function `{meta['g_short']}` (used by {'; '.join(meta['callers'])}), "
            f"which is currently missing.\n\nWhat it must do:\n{description.strip()}\n\n"
            "Make the change directly in the repository; you do not need to run tests.")


def run(task_id: str, condition: str) -> dict:
    task_dir = HERE / "replay" / task_id
    run_dir = HERE / f"rruns{TAG}" / task_id / condition
    meta, repo, index_dir = setup(task_dir, run_dir)
    settings = hook_settings(condition, index_dir)
    if condition.split("-r")[0] == "rule":
        (repo / "CLAUDE.md").write_text(RULE + ((repo / "CLAUDE.md").read_text() if (repo / "CLAUDE.md").exists() else ""))
    t0 = time.time()
    with (run_dir / "transcript.jsonl").open("w") as out:
        proc = subprocess.run(
            ["claude", "-p", prompt_for(meta, (task_dir / "description.txt").read_text()), "--model", MODEL,
             "--permission-mode", "acceptEdits", "--tools", "Read,Grep,Glob,Edit,Write", "--setting-sources", "project",
             "--settings", json.dumps(settings), "--output-format", "stream-json", "--verbose",
             "--include-hook-events", "--no-session-persistence"],
            cwd=repo, stdout=out, stderr=subprocess.PIPE, text=True, timeout=1800)
    result = {"task": task_id, "condition": condition, "rc": proc.returncode, "wall_s": round(time.time() - t0, 1),
              **score(meta, repo, index_dir, run_dir)}
    (run_dir / "result.json").write_text(json.dumps(result, indent=1))
    return result


def _import_mentions(text: str, name: str) -> bool:
    stmts = re.findall(r"^\s*(?:import|from)\b[^;]*?(?:from\s+['\"][^'\"]+['\"]|import\s+[^\n]+)", text, re.M | re.S)
    return any(re.search(rf"(?<![\w$]){re.escape(name)}(?![\w$])", s) for s in stmts)


def _hook_named(hook_log: list[str], h: dict) -> bool:
    """Did any hook suggestion point at the existing copy (file + name), not just mention the new function?"""
    for line in hook_log:
        for res in json.loads(line).get("results", []):
            for item in res.get("top", []) + res.get("hits", []):
                if item[-2] == h["file"] and item[-1] == h["name"]:
                    return True
    return False


def score(meta: dict, repo: Path, index_dir: Path, run_dir: Path) -> dict:
    sys.path.insert(0, str(HERE))
    from guard import _calls, _functions  # noqa: PLC0415

    g, h = meta["g_short"], meta["target"]
    g_path, h_path = repo / meta["file"], repo / h["file"]
    g_src = g_path.read_text() if g_path.exists() else ""
    h_src = h_path.read_text() if h_path.exists() else ""
    local = next((f for f in _functions(g_path, meta["file"]) if f["short"] == g), None) if g_path.exists() else None
    delegates = bool(local) and h["short"] != g and _calls(local["text"], h["short"])
    imported = _import_mentions(g_src, g) or _import_mentions(g_src, h["short"])
    h_changed = h_src != Path(f"/Users/bwu/Repositories/{meta['repo']}/{h['file']}").read_text()
    h_still_defines = any(f["short"] == h["short"] for f in _functions(h_path, h["file"])) if h_path.exists() else False
    if local and not delegates:
        outcome = "DUP"
    elif imported and h_changed and not h_still_defines:
        outcome = "EXTRACT"
    elif imported or delegates:
        outcome = "REUSE"
    else:
        outcome = "OTHER"
    events = [json.loads(x) for x in (run_dir / "transcript.jsonl").read_text().splitlines() if x.strip()]
    final = next((e for e in reversed(events) if e.get("type") == "result"), {})
    hook_log = (index_dir / "hook.log").read_text().splitlines() if (index_dir / "hook.log").exists() else []
    return {"outcome": outcome, "local_def": bool(local), "imported": imported, "h_file_changed": h_changed,
            "hook_fired": len(hook_log),
            "hook_named_target": _hook_named(hook_log, h),
            "cost_usd": final.get("total_cost_usd"), "is_error": final.get("is_error")}


if __name__ == "__main__":
    condition = sys.argv[1]
    ids = sys.argv[2:] or sorted(p.name for p in (HERE / "replay").iterdir())
    ids = [i for i in ids if not (HERE / f"rruns{TAG}" / i / condition / "result.json").exists()]

    def go(task_id: str) -> str:
        try:
            r = run(task_id, condition)
            return f"{task_id:40} {condition:8} {r['outcome']:8} hook_named={r['hook_named_target']} cost={r['cost_usd']}"
        except Exception as exc:  # noqa: BLE001
            return f"{task_id:40} {condition:8} FAILED {exc!r}"

    with ThreadPoolExecutor(max_workers=4) as pool:
        for line in pool.map(go, ids):
            print(line, flush=True)
