"""Run Semble (competitor) on our blind question sets; writes .work/cache/external.semble.json.
Runs in its own env (Semble pins model2vec, which clashes with ours):

  .work/semble-env/bin/python experiments/2026-11-accuracy/semble_run.py dev heldout
Scored with the same rules as csearch by: uv run python experiments/2026-11-accuracy/score_external.py semble dev,heldout
"""

import json
import sys
import time
from pathlib import Path

from semble import SembleIndex

HERE = Path(__file__).resolve().parent
DIRS = {"dev": HERE.parents[1] / "evals/labeled_queries", "heldout": HERE / ".work/suites/heldout",
        "semble": HERE / ".work/suites/semble"}
out_path = HERE / ".work/cache/external.semble.json"
out = json.loads(out_path.read_text()) if out_path.exists() else {}
timing = out.setdefault("_timing", {})
for name in sys.argv[1:]:
    for yaml in sorted(DIRS[name].glob("*.yaml")):
        suite = json.loads(yaml.read_text())
        repo = (yaml.parent / suite["repo"]).resolve()
        if all(q["id"] in out for q in suite["queries"]):
            continue
        t0 = time.time()
        index = SembleIndex.from_path(repo)
        t_index = time.time() - t0
        latencies = []
        for q in suite["queries"]:
            t1 = time.time()
            hits = index.search(q["query"], top_k=30)
            latencies.append(time.time() - t1)
            out[q["id"]] = [[h.chunk.file_path, h.chunk.start_line, h.chunk.end_line] for h in hits]
        timing[suite["suite"]] = {"index_s": round(t_index, 2), "median_query_s": round(sorted(latencies)[len(latencies) // 2], 4)}
        out_path.write_text(json.dumps(out))
        print(f"{suite['suite']}: indexed in {t_index:.1f}s, {len(suite['queries'])} queries", flush=True)
