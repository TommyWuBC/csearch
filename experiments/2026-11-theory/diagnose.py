"""Diagnostic pass for PEER_REVIEW.md step 2: what evidence would each miss need? No model calls.

  uv run python experiments/2026-11-theory/diagnose.py [dev] [hold]      (default: both)
Reads the research caches and runs, recomputes each question's 100-candidate pool locally, reads git history from
the bare clones (history strictly before the snapshot), and prints:
  outcomes   pool miss / dropped by the pick / mis-ordered by the finalist / right, per split
  hidden     does the 10-line excerpt the pick saw hide the request's matching words or the edited lines?
  nearby     are missed answers in the same file as, or one call away from, the five finalists?
  history    do file-level history signals separate the right function from its pool competitors (AUC)?
  fusion     local-only retrieval with a history prior (dev chooses the weight; other splits are checks)
Per-question rows go to experiments/2026-11-research/.work/diag/<split>.json.
"""

from __future__ import annotations

import json
import math
import re
import statistics as st
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "2026-11-research"))
from build import changed_lines  # noqa: E402
from index import BM25, toks  # noqa: E402
from lib import CACHE, WORK, git, queries  # noqa: E402
from pick import candidate, excerpt  # noqa: E402
from run import CALL, Repo, parse, rank  # noqa: E402

S = "model=granite-r2-small hyde=haiku fuse=rrf w=1 prior=1 qx=haiku"
LOCAL = "model=granite-r2-small fuse=rrf w=1 prior=1"
PICK, FINAL = "gh-100x10-think", "fin5nt-sonnet-gh100t"
OUT = WORK / "diag"
OUT.mkdir(exist_ok=True)
DAYS, CAP, MASS = 730, 5000, 100  # history window, commit cap, commits touching more files are bulk changes


def run_file(spec: str, split: str) -> dict[str, dict]:
    path = WORK / "runs" / (re.sub(r"[^\w=+.-]+", "_", spec) + f".{split}.json")
    return {r["id"]: r for r in json.loads(path.read_text())}


def bm25_view(views: list[str], weight: dict[str, float], k1: float = 1.2, b: float = 0.75) -> list[float]:
    """Query-match score of each view (BM25 with the pool's own average length): how visible the request's words are."""
    counts = [Counter(toks(v)) for v in views]
    lens = [sum(c.values()) or 1 for c in counts]
    avg = sum(lens) / len(lens)
    return [sum(w * c[t] * (k1 + 1) / (c[t] + k1 * (1 - b + b * n / avg)) for t, w in weight.items() if c[t])
            for c, n in zip(counts, lens)]


def rank_of(scores: list[float], i: int) -> int:
    """1 + number strictly better; ties count half (mid-rank)."""
    better = sum(s > scores[i] for s in scores)
    ties = sum(s == scores[i] for s in scores) - 1
    return 1 + better + ties // 2


def history(repo: str, commit: str) -> tuple[int, list[tuple[int, str, list[str]]]]:
    t = int(git(repo, "show", "-s", "--format=%ct", commit).decode().strip())
    raw = git(repo, "log", commit, f"-n{CAP}", "--no-merges", "--no-renames", f"--since={t - DAYS * 86400}", "--name-only",
              "--format=%x1e%ct%x1f%s").decode(errors="replace")
    out = []
    for block in raw.split("\x1e")[1:]:
        head, _, files = block.partition("\n")
        ct, _, subject = head.partition("\x1f")
        out.append((int(ct), subject, [f for f in files.split("\n") if f]))
    return t, out


def file_signals(t: int, commits: list, query: str) -> dict[str, dict[str, float]]:
    """Per file: n365 (commits in the last year), recent (-days since last change), simi (BugLocator-style: past
    commits whose subject resembles the request, each spreading its similarity over the files it touched)."""
    n365, last, simi = Counter(), {}, Counter()
    usable = [c for c in commits if 0 < len(c[2]) <= MASS]
    for ct, _, files in usable:
        for f in files:
            last.setdefault(f, ct)  # newest first
            if t - ct <= 365 * 86400:
                n365[f] += 1
    if usable:
        bm = BM25([s for _, s, _ in usable])
        sc = bm.scores(toks(query, drop_stop=True))
        for i in np.argsort(-sc)[:50]:
            if sc[i] > 0:
                for f in usable[i][2]:
                    simi[f] += float(sc[i]) / len(usable[i][2])
    files = set(n365) | set(last) | set(simi)
    return {f: {"n365": n365[f], "recent": -(t - last[f]) / 86400 if f in last else -1e9, "simi": simi[f]}
            for f in files}


def auc(gold_vals: list[float], other_vals: list[float]) -> float:
    if not other_vals:
        return 0.5
    return st.mean(sum((g > o) + 0.5 * (g == o) for o in other_vals) / len(other_vals) for g in gold_vals)


class Graph:
    """Name-based call edges inside one snapshot (same rule as run.expand: names defined more than 5 times ignored)."""

    def __init__(self, repo: Repo, rows: np.ndarray):
        u = repo.u
        self.u = u
        self.units = {}
        for r in rows.tolist():
            if u.kind[r] != "module":
                self.units.setdefault((u.file[r], u.name[r]), r)
        self.by_name, self.by_file = defaultdict(list), defaultdict(list)
        for unit, r in self.units.items():
            self.by_name[unit[1].rsplit(".", 1)[-1]].append(unit)
            self.by_file[unit[0]].append(unit)
        self.calls = {unit: frozenset(CALL.findall(u.texts[u.key[r]].split("\n", 1)[-1])) for unit, r in self.units.items()}
        self.callers = defaultdict(list)
        for unit, names in self.calls.items():
            for nm in names:
                self.callers[nm].append(unit)

    def near(self, unit: tuple[str, str]) -> dict[tuple[str, str], str]:
        out = {x: "same file" for x in self.by_file.get(unit[0], ())}
        for nm in self.calls.get(unit, ()):
            if len(self.by_name.get(nm, ())) <= 5:
                out.update({x: "callee" for x in self.by_name[nm] if x not in out})
        short = unit[1].rsplit(".", 1)[-1]
        if len(self.by_name.get(short, ())) <= 5:
            out.update({x: "caller" for x in self.callers.get(short, ()) if x not in out})
        out.pop(unit, None)
        return out


def full_order(repo: Repo, q: dict, cfg: dict) -> list[int]:
    return rank(repo, q, cfg, k=10**9)


def diagnose(split: str) -> list[dict]:
    qs = queries(split)
    pick_run, final_run = run_file(f"{S} pick={PICK}", split), run_file(f"{S} pick={FINAL}", split)
    finals = json.loads((CACHE / f"pick.{FINAL}.json").read_text())
    cfg, lcfg = parse(S), parse(LOCAL)
    by_repo = defaultdict(list)
    for q in qs:
        by_repo[q["repo"]].append(q)
    rows_out = []
    for name, rq in sorted(by_repo.items()):
        repo = Repo(name)
        u = repo.u
        graphs = {}
        print(f"  {split} {name} ({len(rq)})", file=sys.stderr, flush=True)
        for q in rq:
            pr, fr = pick_run[q["id"]], final_run[q["id"]]
            outcome = ("pool" if pr["rank"] is None else "select" if pr["rank"] > 5
                       else "order" if fr["rank"] != 1 else "ok")
            gold = {(g["file"], g["name"]) for g in q["gold"]}
            ranked = rank(repo, q, cfg, k=100)
            units = [(u.file[r], u.name[r]) for r in ranked]
            fin5 = [tuple(x) for x in finals[q["id"]]["best"]]
            row = {"id": q["id"], "set": q["set"], "repo": name, "outcome": outcome,
                   "names_target": "names_target" in q["tags"], "words": len(q["query"].split()),
                   "pick_rank": pr["rank"], "final_rank": fr["rank"]}
            # hidden evidence: what the pick saw (first 10 lines, <=1200 chars) vs what the finalist saw
            bm = repo.bm25(False)
            weight = {t: math.log(1 + (bm.n - len(bm.post[t][0]) + 0.5) / (len(bm.post[t][0]) + 0.5))
                      for t in set(toks(q["query"], drop_stop=True)) if t in bm.post}
            cands = [candidate(u, r) for r in ranked]
            vis = [excerpt(c["text"], 10)[:1200] for c in cands]
            full = ["\n".join(c["text"].splitlines()[:150])[:8000] for c in cands]
            gi = [i for i, x in enumerate(units) if x in gold]
            if gi and weight:
                sv, sf = bm25_view(vis, weight), bm25_view(full, weight)
                g = gi[0]
                bv = sum(w for t, w in weight.items() if t in set(toks(vis[g])))
                bf = sum(w for t, w in weight.items() if t in set(toks(full[g])))
                row.update(lex_rank_vis=rank_of(sv, g), lex_rank_full=rank_of(sf, g),
                           hidden_share=(1 - bv / bf) if bf else None,
                           gold_lines=len(cands[g]["text"].splitlines()))
                if q.get("change"):  # where the real edit sits, in lines of the text the pick was shown
                    patch = git(name, "diff", "-U0", q["commit"], q["change"], "--", units[g][0]).decode(errors="replace")
                    rem, ins = changed_lines(patch).get(units[g][0], (set(), {}))
                    r = ranked[g]
                    c = cands[g]
                    doc_lines = len(c["text"].splitlines()) - (int(u.end[r]) - int(u.start[r]) + 1)
                    pts = [n for n in rem | set(ins) if u.start[r] <= n <= u.end[r]]
                    if pts:
                        row["first_edit_line"] = min(pts) - int(u.start[r]) + max(doc_lines, 0)
            # nearby: missed answers relative to the five finalists
            if outcome in ("pool", "select"):
                if q["commit"] not in graphs:
                    graphs = {q["commit"]: Graph(repo, u.rows(q["commit"]))}  # one snapshot at a time
                gr = graphs[q["commit"]]
                near = {}
                for f in fin5:
                    for x, how in gr.near(f).items():
                        near.setdefault(x, how)
                for f in fin5:
                    near.pop(f, None)
                hits = [near[x] for x in gold if x in near]
                order = full_order(repo, q, cfg)
                pos = {(u.file[r], u.name[r]): i for i, r in enumerate(order)}
                ranked_near = sorted(near, key=lambda x: pos.get(x, 10**9))
                grank = min((ranked_near.index(x) + 1 for x in gold if x in near), default=None)
                row.update(near_size=len(near), near_hit=hits[0] if hits else None, near_rank=grank,
                           snapshot_units=len(gr.units))
            # history: file-level signals before the snapshot
            t, commits = history(name, q["commit"])
            sig = file_signals(t, commits, q["query"])
            row["history_commits"] = len(commits)
            row["dup_subject"] = any(s.strip().lower() == q["query"].strip().lower() for _, s, _ in commits)
            gfiles = [f for f, _ in gold]
            pool_other = [f for f, n in units if (f, n) not in gold]
            for k in ("n365", "recent", "simi"):
                val = lambda f: sig.get(f, {}).get(k, -1e9 if k == "recent" else 0)  # noqa: E731
                row[f"auc_{k}"] = auc([val(f) for f in gfiles], [val(f) for f in pool_other])
            # fusion: local-only first stage + history prior (file-level), for the dev-chosen weight
            lorder = full_order(repo, q, lcfg)
            lunits = [(u.file[r], u.name[r]) for r in lorder]
            row["local_rank"] = next((i + 1 for i, x in enumerate(lunits) if x in gold), None)
            for k in ("simi", "n365"):
                hs = np.array([sig.get(f, {}).get(k, 0.0) for f, _ in lunits], np.float64)
                hpos = np.empty(len(lunits))
                hpos[np.lexsort((np.arange(len(lunits)), -hs))] = np.arange(len(lunits))
                base = 1 / (60 + np.arange(1, len(lunits) + 1))
                for w in (0.25, 0.5, 1.0):
                    fused = base + np.where(hs > 0, w / (60 + hpos + 1), 0.0)
                    o = np.argsort(-fused, kind="stable")
                    row[f"fuse_{k}_{w}"] = next((i + 1 for i, j in enumerate(o) if lunits[j] in gold), None)
            rows_out.append(row)
    (OUT / f"{split}.json").write_text(json.dumps(rows_out, indent=0))
    return rows_out


def pct(xs) -> str:
    xs = list(xs)
    return f"{sum(xs) / len(xs):.0%}" if xs else "-"


def med(xs) -> str:
    xs = [x for x in xs if x is not None]
    return f"{st.median(xs):.2f}" if xs else "-"


def report(split: str, rows: list[dict]) -> None:
    n = len(rows)
    print(f"\n#### {split} ({n} questions)")
    oc = Counter(r["outcome"] for r in rows)
    print("outcomes: " + ", ".join(f"{k} {oc[k]} ({oc[k] / n:.0%})" for k in ("pool", "select", "order", "ok")))
    sel = [r for r in rows if r["outcome"] == "select"]
    kept = [r for r in rows if r["outcome"] in ("order", "ok")]
    print("hidden evidence (answer in the pool): dropped by pick vs kept in its top 5")
    for label, key, f in (("answer longer than 10 lines", "gold_lines", lambda v: v > 10),
                          ("first real edit beyond line 10", "first_edit_line", lambda v: v >= 10)):
        a = [f(r[key]) for r in sel if r.get(key) is not None]
        b = [f(r[key]) for r in kept if r.get(key) is not None]
        print(f"  {label:34} dropped {pct(a)} (n={len(a)})  kept {pct(b)} (n={len(b)})")
    print(f"  {'share of query-word weight hidden':34} dropped {med(r.get('hidden_share') for r in sel)}  "
          f"kept {med(r.get('hidden_share') for r in kept)}  (median)")
    for label, rs in (("dropped", sel), ("kept", kept)):
        v = [r["lex_rank_vis"] for r in rs if "lex_rank_vis" in r]
        fl = [r["lex_rank_full"] for r in rs if "lex_rank_full" in r]
        print(f"  word-match rank of the answer among 100, {label:7}: 10-line view median {med(v)}, full view "
              f"{med(fl)}; top 5 by full view {pct(x <= 5 for x in fl)} vs 10-line {pct(x <= 5 for x in v)}")
    print("nearby: answer in same file / one call away from the five finalists")
    for oc_ in ("pool", "select"):
        rs = [r for r in rows if r["outcome"] == oc_]
        if not rs:
            continue
        hits = Counter(r["near_hit"] for r in rs if r.get("near_hit"))
        within10 = sum(1 for r in rs if r.get("near_rank") and r["near_rank"] <= 10)
        base = st.median(r["near_size"] / r["snapshot_units"] for r in rs if r.get("snapshot_units"))
        print(f"  {oc_:6} n={len(rs):3}: nearby {sum(hits.values())} ({pct(bool(r.get('near_hit')) for r in rs)}; "
              f"{dict(hits)}), within the 10 best-scored neighbours {within10}; median neighbourhood "
              f"{med(r['near_size'] for r in rs)} units = {base:.1%} of the repo")
    print("history (file level; AUC 0.5 = no signal; same-file competitors tie)")
    for k in ("n365", "recent", "simi"):
        print(f"  {k:7} AUC all {med(r[f'auc_{k}'] for r in rows)} (median), mean {st.mean(r[f'auc_{k}'] for r in rows):.3f}; "
              f"pool misses {st.mean([r[f'auc_{k}'] for r in rows if r['outcome'] == 'pool'] or [0.5]):.3f}")
    print(f"  median history commits {med(r['history_commits'] for r in rows)}; exact duplicate subject in history "
          f"{sum(r['dup_subject'] for r in rows)}")

    def acc(key, k):
        return sum(1 for r in rows if r.get(key) and r[key] <= k) / n

    print("fusion (local only, no model): top-1 / top-5 / top-100")
    keys = ["local_rank"] + [f"fuse_{k}_{w}" for k in ("simi", "n365") for w in (0.25, 0.5, 1.0)]
    for key in keys:
        print(f"  {key:16} {acc(key, 1):.1%} / {acc(key, 5):.1%} / {acc(key, 100):.1%}")


if __name__ == "__main__":
    splits = [a for a in sys.argv[1:] if a in ("dev", "hold")] or ["dev", "hold"]  # finalist runs exist only here
    for s in splits:
        report(s, diagnose(s))
