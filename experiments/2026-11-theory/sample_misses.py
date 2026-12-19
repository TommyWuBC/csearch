"""Compact views of a fixed random sample of holdout misses, for hand-labelling (LABELS.md). No model calls.

  uv run python experiments/2026-11-theory/sample_misses.py [n=30]
Per miss: the request, the real diff of the answer's file (trimmed), and the Sonnet finalist's first choice.
Sample: sha1(id) order within each outcome (pool / select / order), proportional to outcome counts.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "2026-11-research"))
from lib import CACHE, git, queries  # noqa: E402
from run import Repo  # noqa: E402

DIAG = Path(__file__).resolve().parents[1] / "2026-11-research/.work/diag/hold.json"


def main() -> None:
    n = int(dict(a.split("=") for a in sys.argv[1:]).get("n", 30))
    rows = {r["id"]: r for r in json.loads(DIAG.read_text())}
    qs = {q["id"]: q for q in queries("hold")}
    finals = json.loads((CACHE / "pick.fin5nt-sonnet-gh100t.json").read_text())
    misses = [r for r in rows.values() if r["outcome"] != "ok"]
    pick = []
    for oc in ("pool", "select", "order"):
        group = sorted((r for r in misses if r["outcome"] == oc), key=lambda r: hashlib.sha1(r["id"].encode()).hexdigest())
        pick += group[: round(n * len(group) / len(misses))]
    repos = {}
    for r in pick:
        q = qs[r["id"]]
        repo = repos.setdefault(q["repo"], Repo(q["repo"]))
        u = repo.u
        print(f"\n=== {r['id']}  [{r['outcome']}] pick_rank={r['pick_rank']} names_target={r['names_target']}")
        print(f"REQUEST: {q['query'][:300]}")
        print("GOLD: " + "; ".join(f"{g['file']}:{g['name']} ({g['end'] - g['start'] + 1} lines)" for g in q["gold"]))
        files = sorted({g["file"] for g in q["gold"]})
        diff = git(q["repo"], "diff", "-U2", q["commit"], q["change"], "--", *files).decode(errors="replace")
        body = [ln for ln in diff.splitlines() if not ln.startswith(("diff --git", "index ", "--- ", "+++ "))]
        print("DIFF:\n" + "\n".join(body[:28]) + ("\n[...]" if len(body) > 28 else ""))
        best = finals[r["id"]]["best"]
        print("FINALIST CHOSE: " + " | ".join(f"{f}:{nm}" for f, nm in best[:3]))
        rows_ = u.rows(q["commit"])
        top = next((x for x in rows_.tolist() if (u.file[x], u.name[x]) == tuple(best[0])), None)
        if top is not None:
            print("  first choice code:\n" + "\n".join("    " + ln for ln in u.texts[u.key[top]].splitlines()[1:9]))


if __name__ == "__main__":
    main()
