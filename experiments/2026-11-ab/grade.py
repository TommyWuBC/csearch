"""Grade A/B runs: Sonnet compares the agent's change with the original developer's change for the same task and
answers yes / partial / no. It is never told which arm produced the change. Adds "verdict" to each result file,
then prints the comparison.

  python3 experiments/2026-11-ab/grade.py
"""

from __future__ import annotations

import json
import re
import statistics
import subprocess
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPOS = HERE.parents[2]
PROMPT = """You are grading a coding agent. Task given to the agent:

<task>
{task}
</task>

The original developer's change for this task (reference; only source files shown):
<reference>
{ref}
</reference>

The agent's change:
<candidate>
{cand}
</candidate>

Does the agent's change implement what the task asks, with the same behavior as the reference (style, naming and
extra docs/comments may differ; ignore changelog/doc edits)? Answer "yes" (correct), "partial" (on the right track
but incomplete or with a real bug), or "no" (wrong place, wrong behavior, or no change).
Output only JSON: {{"verdict": "yes"|"partial"|"no", "reason": "<one sentence>"}}"""


def grade(rec: dict, task: dict) -> dict:
    ref = subprocess.run(["git", "-C", str(REPOS / task["repo"]), "show", "--format=", task["commit"], "--",
                          *task["files"]], capture_output=True, text=True).stdout
    out = subprocess.run(["claude", "-p", "--model", "sonnet", "--tools", "", "--no-session-persistence",
                          "--setting-sources", "user", "--output-format", "json", "--",
                          PROMPT.format(task=task["task"], ref=ref[:12000], cand=(rec["diff"] or "(no change)")[:12000])],
                         capture_output=True, text=True, timeout=600)
    try:
        text = json.loads(out.stdout)["result"]
        return json.loads(re.search(r"\{.*\}", text, re.S).group(0))
    except (ValueError, KeyError, AttributeError, TypeError):
        return {}


def main() -> None:
    tasks = {t["id"]: t for t in json.loads((HERE / ".work/picked.json").read_text())}
    files = sorted((HERE / ".work/results").glob("*.json"))
    recs = {f: json.loads(f.read_text()) for f in files}
    todo = [f for f, r in recs.items() if r.get("verdict") not in ("yes", "partial", "no")]
    with ThreadPoolExecutor(4) as pool:
        for f, v in zip(todo, pool.map(lambda f: grade(recs[f], tasks[recs[f]["task"]]), todo)):
            if v.get("verdict") in ("yes", "partial", "no"):
                recs[f].update(verdict=v["verdict"], reason=v.get("reason", ""))
                f.write_text(json.dumps(recs[f]))
    report(list(recs.values()), tasks)


def report(recs: list[dict], tasks: dict) -> None:
    by_arm = defaultdict(list)
    for r in recs:
        if r.get("cost_usd") is not None:
            by_arm[r["arm"]].append(r)
    for arm, rs in sorted(by_arm.items()):
        costs = [r["cost_usd"] for r in rs]
        ok = [r for r in rs if r.get("verdict") == "yes"]
        part = [r for r in rs if r.get("verdict") == "partial"]
        reads = sum(r["reads"].get("whole", 0) for r in rs), sum(r["reads"].get("ranged", 0) for r in rs)
        read_chars = statistics.median(r["result_chars"].get("Read", 0) for r in rs)
        used_cs = sum(r["tools"].get("cs", 0) > 0 for r in rs)
        print(f"{arm:4} runs={len(rs)} correct={len(ok)} partial={len(part)} | cost mean ${statistics.mean(costs):.3f} "
              f"median ${statistics.median(costs):.3f} | turns median {statistics.median(r['turns'] or 0 for r in rs)} | "
              f"reads whole/ranged {reads[0]}/{reads[1]} | median chars read {read_chars:,.0f} | used cs in {used_cs} runs")
    pairs = defaultdict(dict)
    for r in recs:
        if r.get("cost_usd") is not None:
            pairs[r["task"]].setdefault(r["arm"], []).append(r["cost_usd"])
    ratios = [statistics.mean(p["cs"]) / statistics.mean(p["base"]) for p in pairs.values() if "cs" in p and "base" in p]
    if ratios:
        print(f"per-task cost ratio cs/base: median {statistics.median(ratios):.2f}, "
              f"cs cheaper on {sum(x < 1 for x in ratios)}/{len(ratios)} tasks")
    for group in ("flask", "requests", "cue", "buzzboard"):
        g = [x for t, p in pairs.items() if t.startswith(group) and "cs" in p and "base" in p
             for x in [statistics.mean(p["cs"]) / statistics.mean(p["base"])]]
        if g:
            print(f"  {group:10} median ratio {statistics.median(g):.2f} over {len(g)} tasks")


if __name__ == "__main__":
    main()
