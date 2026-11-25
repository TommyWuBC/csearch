import json, glob, collections, sys
tag = sys.argv[1] if len(sys.argv) > 1 else ""
rows = [json.load(open(p)) for p in glob.glob(f"rruns{tag}/*/*/result.json")]
by = collections.defaultdict(lambda: collections.defaultdict(list))
for r in rows:
    by[r["task"]][r["condition"].split("-r")[0]].append(r["outcome"])
conds = ["baseline", "hook", "hook2"]
tot = {c: collections.Counter() for c in conds}
print("| incident | " + " | ".join(conds) + " |\n|---|---|---|---|")
for t in sorted(by):
    cells = []
    for c in conds:
        o = by[t][c]; tot[c].update(o)
        cells.append(" ".join(x[0] for x in o) if o else "-")
    print(f"| {t} | " + " | ".join(cells) + " |")
for c in conds:
    n = sum(tot[c].values())
    if n: print(f"{c}: n={n} DUP={tot[c]['DUP']} ({100*tot[c]['DUP']/n:.0f}%) REUSE={tot[c]['REUSE']} EXTRACT={tot[c]['EXTRACT']} OTHER={tot[c]['OTHER']}")
