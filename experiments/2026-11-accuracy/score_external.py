"""Score another tool's saved results with csearch's rules (span overlap; file = first 5 distinct files).

  uv run python experiments/2026-11-accuracy/score_external.py <tool> <suite sets>
Reads .work/cache/external.<tool>.json = {query id: [[file, start, end], ...]}.
"""

import json
import sys

from common import CACHE, file_hit, first_hit, suites

tool, sets = sys.argv[1], sys.argv[2].split(",")
results = json.loads((CACHE / f"external.{tool}.json").read_text())
for group in sets:
    for suite in suites(group):
        rows = []
        for q in suite.queries:
            ranked = [{"file": f, "start": s, "end": e} for f, s, e in results.get(q.id, [])]
            rows.append((first_hit(ranked, q.expected), file_hit(ranked, q.expected), "vocab_gap" in q.tags))
        n = len(rows)
        r1 = sum(r == 1 for r, _, _ in rows) / n
        r5 = sum(r is not None and r <= 5 for r, _, _ in rows) / n
        r10 = sum(r is not None and r <= 10 for r, _, _ in rows) / n
        f5 = sum(f is not None and f <= 5 for _, f, _ in rows) / n
        print(f"{tool} {group:8} {suite.name:22} n={n:3} top-1 {r1:.2f} top-5 {r5:.2f} top-10 {r10:.2f} file {f5:.2f}")
    print(f"  timing: {results.get('_timing', {})}")
