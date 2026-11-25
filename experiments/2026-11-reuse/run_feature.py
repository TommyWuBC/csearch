"""Incidental-reuse runs: unmodified repo copy + a feature request that quietly needs helper H.

  python run_feature.py <condition> [task_id ...]     condition: baseline | hook | rule ; 4 in parallel
Writes fruns/<task_id>/<condition>/{transcript.jsonl, result.json}.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from run_task import EXCLUDE, GUARD, HERE, MODEL, RULE, SRC_ROOT, TAG, hook_settings


def run(task_id: str, condition: str) -> dict:
    meta = json.loads(next(HERE.glob(f"tasks/*/{task_id}/meta.json")).read_text())
    feat = json.loads((HERE / "features" / task_id / "feature.json").read_text())
    run_dir = HERE / f"fruns{TAG}" / task_id / condition
    if run_dir.exists():
        shutil.rmtree(run_dir)
    repo = run_dir / "repo"
    run_dir.mkdir(parents=True)
    subprocess.run(["rsync", "-a", *[f"--exclude={e}" for e in EXCLUDE], f"{SRC_ROOT / meta['repo']}/", f"{repo}/"],
                   check=True)
    index_dir = run_dir / "guard_index"
    subprocess.run([*GUARD, "index", str(repo), str(index_dir)], check=True, cwd=HERE, capture_output=True)
    settings = hook_settings(condition, index_dir)
    if condition.split("-r")[0] == "rule":
        (repo / "CLAUDE.md").write_text(RULE + ((repo / "CLAUDE.md").read_text() if (repo / "CLAUDE.md").exists() else ""))
    prompt = feat["request"].strip() + "\n\nMake the change directly in the repository; you do not need to run tests."
    t0 = time.time()
    with (run_dir / "transcript.jsonl").open("w") as out:
        proc = subprocess.run(
            ["claude", "-p", prompt, "--model", MODEL, "--permission-mode", "acceptEdits",
             "--tools", "Read,Grep,Glob,Edit,Write", "--setting-sources", "project",
             "--settings", json.dumps(settings), "--output-format", "stream-json", "--verbose",
             "--include-hook-events", "--no-session-persistence"],
            cwd=repo, stdout=out, stderr=subprocess.PIPE, text=True, timeout=1800)
    result = {"task": task_id, "condition": condition, "rc": proc.returncode, "wall_s": round(time.time() - t0, 1),
              **score(meta, feat, repo, index_dir, run_dir)}
    (run_dir / "result.json").write_text(json.dumps(result, indent=1))
    return result


def score(meta: dict, feat: dict, repo: Path, index_dir: Path, run_dir: Path) -> dict:
    sys.path.insert(0, str(HERE))
    from guard import _calls, _embed, _functions, _model, _windows  # noqa: PLC0415

    h = meta["target"]
    stamp = index_dir / "functions.json"
    changed = [Path(p) for p in subprocess.run(["find", str(repo), "-newer", str(stamp), "-type", "f"],
                                               capture_output=True, text=True).stdout.split()]
    changed = [p for p in changed if p.suffix in (".py", ".ts", ".tsx", ".js", ".jsx")]
    texts = {p.relative_to(repo).as_posix(): p.read_text(errors="replace") for p in changed}
    reused = any(_calls(t, h["short"]) or re.search(rf"(?<![\w$]){re.escape(h['short'])}(?![\w$])", t) for t in texts.values())
    before = {(f["file"], f["name"]) for f in json.loads(stamp.read_text())}
    new_funcs = [f for rel in texts for f in _functions(repo / rel, rel) if (f["file"], f["name"]) not in before]
    # how close is the closest new code to the helper's own body (re-implementation signal)
    sim_to_helper = 0.0
    if new_funcs:
        model = _model()
        hv = _embed(model, [h["text"]])[0]
        q = _embed(model, [w for f in new_funcs for w in _windows(f["text"])])
        sim_to_helper = float((q @ hv).max())
    events = [json.loads(x) for x in (run_dir / "transcript.jsonl").read_text().splitlines() if x.strip()]
    final = next((e for e in reversed(events) if e.get("type") == "result"), {})
    tool_uses = [b for e in events if e.get("type") == "assistant"
                 for b in e.get("message", {}).get("content", []) if b.get("type") == "tool_use"]
    hook_log = (index_dir / "hook.log").read_text().splitlines() if (index_dir / "hook.log").exists() else []
    return {
        "made_feature": any(re.search(rf"(?<![\w$]){re.escape(feat['new_function'])}(?![\w$])", t) for t in texts.values()),
        "reused": bool(reused),
        "changed_files": sorted(texts),
        "new_functions": [f["name"] for f in new_funcs],
        "sim_to_helper": round(sim_to_helper, 3),
        "read_helper_file": any(b["name"] == "Read" and b["input"].get("file_path", "").endswith(h["file"]) for b in tool_uses),
        "hook_fired": len(hook_log),
        "hook_named_target": any(re.search(rf"`{re.escape(h['name'])}`", line) for line in hook_log),
        "tool_calls": len(tool_uses),
        "cost_usd": final.get("total_cost_usd"),
        "is_error": final.get("is_error"),
    }


if __name__ == "__main__":
    condition = sys.argv[1]
    ids = sys.argv[2:] or sorted(p.name for p in (HERE / "features").iterdir())
    ids = [i for i in ids if not (HERE / f"fruns{TAG}" / i / condition / "result.json").exists()]

    def go(task_id: str) -> str:
        try:
            r = run(task_id, condition)
            return (f"{task_id:45} {condition:8} reused={r['reused']} made={r['made_feature']} "
                    f"sim={r['sim_to_helper']} hook_named={r['hook_named_target']} cost={r['cost_usd']}")
        except Exception as exc:  # noqa: BLE001
            return f"{task_id:45} {condition:8} FAILED {exc!r}"

    with ThreadPoolExecutor(max_workers=4) as pool:
        for line in pool.map(go, ids):
            print(line, flush=True)
