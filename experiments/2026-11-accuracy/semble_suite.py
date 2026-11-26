"""Convert Semble's public benchmark (Python/JS/TS repos) into csearch eval suites.

Clones each repo at Semble's pinned revision, copies only its benchmark_root (Semble searches that subtree only),
and writes suites/semble/<name>.yaml with file-level targets (whole file) or Semble's line spans when given.
  python3 experiments/2026-11-accuracy/semble_suite.py <semble checkout>
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path

from common import CACHE, SUITE_DIRS

semble = Path(sys.argv[1])
repos_dir = CACHE.parent / "repos"
out_dir = SUITE_DIRS["semble"]
out_dir.mkdir(parents=True, exist_ok=True)
for spec in json.loads((semble / "benchmarks/repos.json").read_text()):
    if spec["language"] not in ("python", "javascript", "typescript"):
        continue
    name, root = spec["name"], spec.get("benchmark_root") or ""
    full, dest = repos_dir / f"{name}-checkout", repos_dir / f"semble-{name}"
    if not dest.exists():
        if not full.exists():
            subprocess.run(["git", "init", "-q", str(full)], check=True)
            subprocess.run(["git", "-C", str(full), "fetch", "-q", "--depth", "1", spec["url"], spec["revision"]], check=True)
            subprocess.run(["git", "-C", str(full), "checkout", "-q", "FETCH_HEAD"], check=True)
        shutil.copytree(full / root, dest)
    prefix = f"{root.rstrip('/')}/" if root else ""
    queries = []
    for n, task in enumerate(json.loads((semble / f"benchmarks/annotations/{name}.json").read_text())):
        expected = []
        for t in task["relevant"] + task.get("secondary", []):
            t = {"path": t} if isinstance(t, str) else t
            path = t["path"][len(prefix):] if t["path"].startswith(prefix) else t["path"]
            expected.append({"file": path, "start_line": int(t.get("start_line") or 1),
                             "end_line": int(t.get("end_line") or 10**9)})
        queries.append({"id": f"semble-{name}-{n:02d}", "query": task["query"], "expected": expected,
                        "tags": [spec["language"], task.get("category", "unknown")]})
    payload = {"suite": f"semble-{name}", "repo": f"../../repos/semble-{name}", "queries": queries}
    (out_dir / f"{name}.yaml").write_text(json.dumps(payload, indent=1))
    print(name, len(queries), flush=True)
