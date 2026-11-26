"""Pick real past commits to replay as coding tasks: roll the repo back to the parent, ask the agent for the change.
Keeps commits that touch 1-3 source files (tests ignored), change 4-60 source lines, and whose message describes the
change without naming files or code. Writes .work/tasks.json.

  python3 experiments/2026-11-ab/mine_tasks.py
"""

import json
import random
import re
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPOS = {"flask": 5, "requests": 5, "cue": 5, "BuzzBoard": 5}  # repo -> tasks wanted
SRC = re.compile(r"\.(py|ts|tsx|js|jsx|mjs)$")
TEST = re.compile(r"(^|/)(tests?|__tests__)/|\.(test|spec)\.|(^|/)test_[^/]*\.py$|conftest\.py$")
SKIP_MSG = re.compile(r"`|\(\)|\.(py|ts|tsx|js|md)\b|^(merge|bump|release|version|docs?|chore|style|typo|lint|format)\b"
                      r"|changelog|readme|\bwip\b|revert", re.I)


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout


tasks = []
for name, want in REPOS.items():
    repo = HERE.parents[2] / name
    found = []
    for line in git(repo, "log", "--no-merges", "--format=%H%x09%s", "-n", "1500").splitlines():
        sha, subject = line.split("\t", 1)
        body = git(repo, "log", "-1", "--format=%b", sha).strip()
        if SKIP_MSG.search(subject) or len(subject) < 25:
            continue
        stats = [ln.split("\t") for ln in git(repo, "show", "--numstat", "--format=", sha).splitlines() if ln.count("\t") == 2]
        src = [(a, d, f) for a, d, f in stats if SRC.search(f) and not TEST.search(f) and a != "-"]
        changed = sum(int(a) + int(d) for a, d, _ in src)
        if not 1 <= len(src) <= 3 or not 4 <= changed <= 60 or len(stats) > 6:
            continue
        found.append({"repo": name, "commit": sha, "parent": git(repo, "rev-parse", f"{sha}^").strip(),
                      "task": (subject + ("\n\n" + body[:500] if body and not SKIP_MSG.search(body[:500]) else "")).strip(),
                      "files": [f for _, _, f in src], "lines": changed})
    random.Random(7).shuffle(found)
    tasks += found  # all candidates; hand-pick with pick.json
    print(f"{name}: {len(found)} candidates, kept {min(want, len(found))}")
(HERE / ".work").mkdir(exist_ok=True)
(HERE / ".work/tasks.json").write_text(json.dumps(tasks, indent=1))
