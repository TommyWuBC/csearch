"""Upper bound on change-benchmark gold mislabeled by the old innermost rule (LOG 2026-12-01 integrity note).
A gold class piece C can be wrong only if a function/method chunk M in the same snapshot file overlaps C and is longer
(the old rule takes the smallest containing span, so a longer M around the edited line loses to C)."""
import json
import sys
from collections import Counter

sys.path.insert(0, "/Users/bwu/Repositories/csearch/experiments/2026-11-research")
from build import snapshot_chunks  # noqa: E402
from lib import BENCH, HOLD, HOLD2, HOLD3, chunk_db  # noqa: E402

qs_n, gold_n, cls_n, at_risk, risk_q = Counter(), Counter(), Counter(), Counter(), Counter()
examples = []
for path in (BENCH, HOLD, HOLD2, HOLD3):
    for q in map(json.loads, path.read_text().splitlines()):
        key = f"{q['set']}/{q['split']}"
        qs_n[key] += 1
        gold_n[key] += len(q["gold"])
        classes = [g for g in q["gold"] if g["kind"] == "class"]
        if not classes:
            continue
        cls_n[key] += len(classes)
        db = chunk_db(q["repo"])
        files = snapshot_chunks(q["repo"], q["commit"], db)
        hit = False
        for g in classes:
            sha, lang = files[g["file"]]
            chunks = json.loads(db.execute("SELECT chunks FROM blobs WHERE sha=? AND lang=?", (sha, lang)).fetchone()[0])
            span = g["end"] - g["start"]
            longer = [c for c in chunks if c["kind"] in ("function", "method") and c["start"] <= g["end"]
                      and g["start"] <= c["end"] and c["end"] - c["start"] > span]
            if longer:
                at_risk[key] += 1
                hit = True
                examples.append((q["id"], g["file"], g["name"], longer[0]["name"]))
        risk_q[key] += hit
for k in sorted(qs_n):
    print(f"{k:14} questions {qs_n[k]:4}  gold {gold_n[k]:4}  class gold {cls_n[k]:3}  at risk {at_risk[k]:3}"
          f"  questions at risk {risk_q[k]:3}")
print(f"TOTAL questions {sum(qs_n.values())}, at risk {sum(risk_q.values())}")
for e in examples[:15]:
    print(*e)
