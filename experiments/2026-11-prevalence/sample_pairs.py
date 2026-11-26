# Draw a random, repo-balanced sample of near-copy pairs and print both functions for hand classification.
# usage: python3 -I sample_pairs.py <results_dir> <repos_dir> <n_per_band> <seed> <repo names...>  -> stdout (text) ; sample CSV to <results_dir>/hand_sample.csv
import csv
import random
import sys
from pathlib import Path

res, repos, n, seed, names = Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), sys.argv[5:]
rng = random.Random(seed)
bands = {"0.6-0.8": (0.6, 0.8), "0.8-1.0": (0.8, 1.01)}
by = {b: {} for b in bands}
for name in names:
    rows = list(csv.DictReader(open(res / name / "pairs.csv")))
    for b, (lo, hi) in bands.items():
        sel = [r for r in rows if lo <= float(r["ratio"]) < hi]
        if sel:
            by[b][name] = sel
out = []
for b in bands:
    for _ in range(n):
        name = rng.choice(sorted(by[b]))
        out.append((b, name, rng.choice(by[b][name])))


def show(repo, f, s, e, cap=16):
    lines = (repos / repo / f).read_text(errors="replace").splitlines()[int(s) - 1:int(e)]
    return "\n".join(lines[:cap]) + (f"\n   ... (+{len(lines) - cap} lines)" if len(lines) > cap else "")


with open(res / "hand_sample.csv", "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["id", "band", "repo", "ratio", "a_file", "a_start", "a_end", "a_name", "b_file", "b_start", "b_end", "b_name", "label", "note"])
    for k, (b, name, r) in enumerate(out):
        w.writerow([k, b, name, r["ratio"], r["a_file"], r["a_start"], r["a_end"], r["a_name"], r["b_file"], r["b_start"], r["b_end"], r["b_name"], "", ""])
        print(f"===== #{k} [{b}] {name} ratio={r['ratio']}\n--- A {r['a_file']}:{r['a_start']}-{r['a_end']} {r['a_name']}")
        print(show(name, r["a_file"], r["a_start"], r["a_end"]))
        print(f"--- B {r['b_file']}:{r['b_start']}-{r['b_end']} {r['b_name']}")
        print(show(name, r["b_file"], r["b_start"], r["b_end"]))
