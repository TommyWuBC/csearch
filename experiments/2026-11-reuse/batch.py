"""Run every task under the given conditions, 4 at a time. Skips runs that already have result.json."""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from run_task import HERE, TAG, run

conditions = sys.argv[1].split(",")
tasks = sorted(HERE.glob("tasks/*/*/meta.json"))
jobs = [(t.parent, c) for t in tasks for c in conditions
        if not (HERE / f"runs{TAG}" / t.parent.name / c / "result.json").exists()]


def go(job):
    try:
        r = run(*job)
        return f"{r['task']:45} {r['condition']:8} reused={r['reused']} new={len(r['new_functions'])} cost={r['cost_usd']} err={r['is_error']}"
    except Exception as exc:  # noqa: BLE001
        return f"{job[0].name:45} {job[1]:8} FAILED {exc!r}"


with ThreadPoolExecutor(max_workers=4) as pool:
    for line in pool.map(go, jobs):
        print(line, flush=True)
