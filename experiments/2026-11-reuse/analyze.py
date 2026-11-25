"""Summarize runs/: reuse rate per condition, paired comparison, hook precision, cost."""
import json
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).parent
rows = [json.loads(p.read_text()) for p in sorted(HERE.glob("runs/*/*/result.json"))]
by = defaultdict(dict)
for r in rows:
    by[r["task"]][r["condition"]] = r
conds = sorted({r["condition"] for r in rows})


def pct(n, d):
    return f"{n}/{d} ({100 * n / d:.0f}%)" if d else "-"


print("| condition | tasks | reused helper | added extra functions | mean cost $ | mean tool calls |")
print("|---|---|---|---|---|---|")
for c in conds:
    rs = [r for r in rows if r["condition"] == c and r["g_found"]]
    print(f"| {c} | {len(rs)} | {pct(sum(r['reused'] for r in rs), len(rs))} | "
          f"{pct(sum(bool(r['new_functions']) for r in rs), len(rs))} | "
          f"{sum(r['cost_usd'] or 0 for r in rs) / max(len(rs), 1):.3f} | "
          f"{sum(r['tool_calls'] for r in rs) / max(len(rs), 1):.1f} |")

missing = [r for r in rows if not r["g_found"]]
if missing:
    print(f"\nruns where G was not re-added: {[(r['task'], r['condition']) for r in missing]}")

for other in [c for c in conds if c != "baseline"]:
    pairs = [(t["baseline"], t[other]) for t in by.values() if "baseline" in t and other in t]
    flips_up = [b["task"] for b, o in pairs if not b["reused"] and o["reused"]]
    flips_down = [b["task"] for b, o in pairs if b["reused"] and not o["reused"]]
    print(f"\nbaseline -> {other}: {len(pairs)} paired tasks; fixed by {other}: {len(flips_up)} {flips_up}; "
          f"broken by {other}: {len(flips_down)} {flips_down}")

hook = [r for r in rows if r["condition"] == "hook"]
if hook:
    fired = [r for r in hook if r["hook_fired"]]
    print(f"\nhook: fired in {pct(len(fired), len(hook))} runs; named the target helper in "
          f"{pct(sum(r['hook_named_target'] for r in fired), len(fired))} of those")

if "-v" in sys.argv:
    print("\n| task | " + " | ".join(conds) + " |")
    print("|---|" + "---|" * len(conds))
    for task, cs in sorted(by.items()):
        cells = []
        for c in conds:
            r = cs.get(c)
            cells.append("-" if not r else ("REUSE" if r["reused"] else "dup") + (f" +{len(r['new_functions'])}fn" if r["new_functions"] else "")
                         + (" [hook named it]" if r.get("hook_named_target") else ""))
        print(f"| {task} | " + " | ".join(cells) + " |")
