"""Pooled acceptability judgments for lookup: is a system's top-1 an acceptable answer? (rule: LOG 2026-12-01)

  uv run python experiments/2026-12-lookup/pool.py cards <split> [max]   blind cards for unjudged top-1s (shuffled)
  uv run python experiments/2026-12-lookup/pool.py judge "<codes>"       codes listed = acceptable; the rest of the
                                                                         last batch = not acceptable
  uv run python experiments/2026-12-lookup/pool.py score <split>         strict and pooled acc@1 per configuration
  uv run python experiments/2026-12-lookup/pool.py paired <split> A B    pooled wins/losses and exact sign test
  uv run python experiments/2026-12-lookup/pool.py inspect <split> <qid> <file:symbol>
                                                                         full snapshot source; no judgment writes
Configurations are read from run.py's per-query files (.work/runs/<spec>.<split>.json) listed in CONFIGS, plus the
Haiku agent's first citation mapped to its innermost unit. No model calls.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "2026-11-research"))
from agent import locate  # noqa: E402
from index import Units  # noqa: E402
from lib import CACHE, WORK, git, queries  # noqa: E402

JUDGED = Path(__file__).resolve().parent / "pooled.jsonl"  # committed judgments
SKIP = {"L1"}  # keywords-only is not pooled (far from the target either way); its pooled number stays a lower bound
MAP = WORK / "lookup/pool_map.json"
S = "model=granite-r2-small hyde=haiku fuse=rrf w=1 prior=1 qx=haiku"
CONFIGS = {
    "L1": "fuse=bm25 prior=1", "L3": "model=granite-r2-small fuse=rrf w=1 prior=1", "A1": S,
    "A2": f"{S} pick=gh-100x10-think-focus2", "A4lk": f"{S} pick=fin5nt-sonnet-lk",
    "A5": f"{S} pick=fin-union-haiku", "A5lk": f"{S} pick=fin-union-haiku-lk",
    # Offline with a local open model (O3a/O3b, LOG 2026-12-06/07)
    "O3a": "model=granite-r2-small hyde=local9b fuse=rrf w=1 prior=1 qx=local9b",
    "O3b": "model=granite-r2-small hyde=local9b fuse=rrf w=1 prior=1 qx=local9b pick=local9b-30x10-focus",
    # Offline first stage, AI only picks (D1, LOG 2026-12-08)
    "P0": "model=granite-r2-small fuse=rrf w=1 prior=1 pick=off-100x10-think-focus",
    "P1": "model=granite-r2-small fuse=rrf w=1 prior=1 pick=fin-union-off-lk",
    # R90 fast pipelines, Haiku/Sonnet 5.5 (LOG 2026-12-19): pick, then finalist over the pick's five
    "F1p": "model=granite-r2-small fuse=rrf w=1 prior=1 pick=r90-f1-pick",
    "F1": "model=granite-r2-small fuse=rrf w=1 prior=1 pick=r90-f1-fin",
    "F2p": "model=granite-r2-small fuse=rrf w=1 prior=1 pick=r90-f2-pick",
    "F2": "model=granite-r2-small fuse=rrf w=1 prior=1 pick=r90-f2-fin",
    "G1": "model=granite-r2-small fuse=rrf w=1 prior=1 pick=r90-g1-fin",  # F2 + finalist reasons first
    "G2": "model=granite-r2-small fuse=rrf w=1 prior=1 pick=r90-g2-fin",  # F2 + finalist over 8
    "H1": "model=granite-r2-small fuse=rrf w=1 prior=1 pick=r90-h1-fin",  # F2 + finalist prompt=2 (what counts as the answer)
    "F3": "model=granite-r2-small fuse=rrf w=1 prior=1 pick=r90-f3-fin",  # F2 + expanded stage top 3 to the finalist
    "P1h": "model=granite-r2-small fuse=rrf w=1 prior=1 pick=r90-p1-fin",  # R90 P1 probe: F2 finalist at high effort, reasons first
    "G3": "model=granite-r2-small fuse=rrf w=1 prior=1 pick=r90-g3-fin",  # F2 + call/contain relations among the five
    "O1": "model=granite-r2-small fuse=rrf w=1 prior=1 pick=r90-o1-fin",  # probe: F2 with an Opus 5.5 finalist
    "F4": "model=granite-r2-small fuse=rrf w=1 prior=1 pick=r90-f4-fin",  # R90b: F2 + Haiku 5.5 expansion's top 5 extra
    "F5p": "model=granite-r2-small hyde=h55 fuse=rrf w=1 prior=1 qx=h55 pick=r90-f5-pick",  # R90b: pick over S55
    "F5": "model=granite-r2-small hyde=h55 fuse=rrf w=1 prior=1 qx=h55 pick=r90-f5-fin",  # R90b: F5p + finalist
    "F6p": "model=granite-r2-small fuse=rrf w=1 prior=1 depth=200 pick=r90-f6-pick",  # R90c: pick scans top 200
    "F6": "model=granite-r2-small fuse=rrf w=1 prior=1 depth=200 pick=r90-f6-fin",  # R90c: F6p + finalist
    "K1": "ask-k1",  # R90b: `csearch ask` through the product path (ask_eval.py)
    "K2": "ask-k2",  # R90c: K1 + path/name header in the vectors, 100 distinct candidates, repo-wide idf
    "K3": "ask-k3",  # K2 + the lean Claude Code agent merged by vote (LOG 2026-12-25, set-5 predeclaration)
    "P10": "model=granite-r2-small fuse=rrf w=1 prior=1 pick=r90-p10-fin",  # 2026-12-25: pick of 10, finalist chooses 5
    "F2s": "model=granite-r2-small fuse=rrf w=1 prior=1 pick=r90-f2s-fin",  # V2: F2 with a shuffled candidate order
    "V2": "model=granite-r2-small fuse=rrf w=1 prior=1 pick=r90-v2",  # V2: vote-merge of F2 and F2s
    "T": "vote-t",  # E1L (LOG 2026-12-25): vote of the lean Sonnet agent's five and K2's five (agent first)
}
# Ranks 2-5 of every configuration ("F2#3" = F2's 3rd answer) for success@k (2026-12-24); cards/score skip them unless
# asked for with cards' need=<config>.
RANKS = {f"{c}#{k + 1}": (c, k) for c in CONFIGS for k in range(1, 5)}
AGENTS = {"A3": "agent.haiku", "E1h": "agent.claude-haiku-5-5", "E1": "agent.claude-sonnet-5-5",
          "E1L": "agent.claude-sonnet-5-5.lean"}  # first citation


def tops(split: str) -> dict[str, dict[str, str]]:
    """config -> {question id: 'file:name' of its top-1}."""
    out = {}
    for name, spec in CONFIGS.items():
        path = WORK / "runs" / f"{spec.replace(' ', '_')}.{split}.json"
        if path.exists():
            rows = json.loads(path.read_text())
            out[name] = {r["id"]: (r["top"] or [""])[0] for r in rows}
            for derived, (base, k) in RANKS.items():
                if base == name:
                    out[derived] = {r["id"]: (r["top"] + [""] * 5)[k] for r in rows}
    for name, file in AGENTS.items():
        agent = CACHE / f"{file}.json"
        if not agent.exists():
            continue
        cache, got = json.loads(agent.read_text()), {}
        for q in queries(split):
            if q["id"] in cache:
                u = Units.load(q["repo"])
                hit = locate(u, u.rows(q["commit"]).tolist(), cache[q["id"]]["locs"])
                got[q["id"]] = [f"{u.file[r]}:{u.name[r]}" for r in hit[:5]] + [""] * (5 - len(hit[:5]))
        if got:
            out[name] = {i: v[0] for i, v in got.items()}
            for k in range(1, 5):  # an agent's 2nd-5th distinct cited units, as `name#k` like a config's ranks
                out[f"{name}#{k + 1}"] = {i: v[k] for i, v in got.items()}
    return out


def judged(field: str = "ok") -> dict[tuple[str, str], bool]:
    rows = [json.loads(x) for x in JUDGED.read_text().splitlines()] if JUDGED.exists() else []
    out = {(r["id"], r["unit"]): r.get(field, False) for r in rows}
    # A context variant ("<id>~c") asks the same question: it inherits the title variant's judgment of the same unit
    # unless judged itself (judgments already use the maintainer's answer to fix the question's intent).
    return {(i + "~c", u): v for (i, u), v in out.items() if "~" not in i} | out


def gold_units(q: dict) -> set[str]:
    return {f"{g['file']}:{g['name']}" for g in q["gold"]}


def code_of(q: dict, unit: str, lines: int = 12) -> str:
    u = Units.load(q["repo"])
    rows = [r for r in u.rows(q["commit"]).tolist() if f"{u.file[r]}:{u.name[r]}" == unit and u.kind[r] != "module"]
    if not rows:
        return "(not found)"
    body = u.texts[u.key[rows[0]]].splitlines()[1:]  # line 0 is the "path :: name" header
    total = sum(u.end[r] - u.start[r] + 1 for r in rows)
    more = f"\n... ({total} lines in {len(rows)} span(s): inspect before rejecting)" if len(body) > lines or len(rows) > 1 else ""
    return "\n".join(body[:lines]) + more


def answer_text(q: dict, limit: int | None = 350) -> str:
    rows = {json.loads(x)["url"]: json.loads(x) for x in (WORK / "lookup/resolved.jsonl").read_text().splitlines()}
    r = rows.get(q["url"], {})
    return re.sub(r"\s+", " ", " ".join(a["body"] for a in r.get("answers", [])[:2]))[:limit]


def inspect_candidate(split: str, qid: str, unit: str) -> None:
    """Read complete candidate spans, including all fragments of a split class. Never change labels."""
    q = next((q for q in queries(split) if q["id"] == qid), None)
    if q is None:
        raise SystemExit(f"Unknown question in {split}: {qid}")
    u = Units.load(q["repo"])
    rows = [r for r in u.rows(q["commit"]).tolist()
            if f"{u.file[r]}:{u.name[r]}" == unit and u.kind[r] != "module"]
    if not rows:
        raise SystemExit(f"Candidate not found in question snapshot: {unit}")
    file = u.file[rows[0]]
    start, end = min(u.start[r] for r in rows), max(u.end[r] for r in rows)
    source = git(q["repo"], "show", f"{q['commit']}:{file}").decode(errors="replace").splitlines()
    print(f"QUERY: {q['query']}\nMAINTAINER: {answer_text(q, None)}")
    print(f"SOURCE: {q['repo']}@{q['commit']} {unit} L{start}-{end}")
    print("INDEXED SPANS: " + ", ".join(f"L{u.start[r]}-{u.end[r]}" for r in rows))
    if len(rows) > 1:
        print("Multiple matches: these may be split fragments or distinct same-name definitions (e.g. getter/setter).")
    for n in range(start, end + 1):
        print(f"{n}: {source[n - 1]}")


def cards(split: str, limit: int, need: str = "") -> None:
    # 2026-12-05 procedure (after Codex's label audit) for every new card: longer previews; rejecting a truncated
    # unit needs inspect. Earlier ldev judgments used 12-line / 350-character previews.
    preview_lines, preview_chars = 30, 800
    # "lfresh+lfreshc": one blind pass over both variants; a "~c" unit is judged under the title question it inherits to
    done, by_q, base = judged(), {}, split.split("+")[0]
    for part in split.split("+"):
        for name, conf in tops(part).items():
            if name in SKIP or (name == "O3a" and part == "ldev"):  # O3a strict top 1 fell below L3: not pooled
                continue
            if ("#" in name) != bool(need) or (need and not name.startswith(need + "#")):  # need=F2: only ranks 2.. where no earlier rank is ok
                continue
            if need:
                earlier = [ok_by_question(part, need)] + [
                    ok_by_question(part, f"{need}#{j}") for j in range(2, int(name.split("#")[1]))]
                conf = {i: u for i, u in conf.items() if not any(e.get(i) for e in earlier)}
            for qid, unit in conf.items():
                by_q.setdefault(qid if part == base else qid.split("~")[0], set()).add(unit)
    codes, shown = {}, 0
    for q in queries(base):
        todo = sorted((u for u in by_q.get(q["id"], ()) if u and u not in gold_units(q) and (q["id"], u) not in done),
                      key=lambda u: hashlib.sha1(f"{q['id']}{u}".encode()).hexdigest())  # blind, stable shuffle
        if not todo or shown >= limit:
            continue
        shown += 1
        n = len(codes)
        print(f"==== q{n} {q['query']}\nMAINTAINER: {answer_text(q, preview_chars)}\n"
              f"GOLD: {', '.join(sorted(gold_units(q)))}")
        for j, unit in enumerate(todo):
            code = f"q{n}c{j}"
            codes[code] = [q["id"], unit]
            body = code_of(q, unit, preview_lines).replace("\n", "\n      ")
            print(f"  [{code}] {unit}\n      {body}")
            print(f"      Preview only. Full source: pool.py inspect {base} {q['id']} {unit!r}")
    MAP.write_text(json.dumps(codes))
    print(f"\n{len(codes)} candidates in {shown} questions", file=sys.stderr)


def judge(ok_codes: str, unsure_codes: str = "") -> None:
    """Listed ok codes are acceptable; unsure codes are recorded as not ok (conservative) with uncertain=true."""
    codes, ok, unsure = json.loads(MAP.read_text()), set(ok_codes.split()), set(unsure_codes.split())
    if unknown := (ok | unsure) - set(codes):
        raise SystemExit(f"unknown codes: {sorted(unknown)}")
    if ok & unsure:
        raise SystemExit(f"both ok and uncertain: {sorted(ok & unsure)}")
    with JUDGED.open("a") as f:
        for code, (qid, unit) in codes.items():
            f.write(json.dumps({"id": qid, "unit": unit, "ok": code in ok} | ({"uncertain": True} if code in unsure
                                                                                else {})) + "\n")
    MAP.write_text("{}")  # a batch is judged once


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    p, d = k / n, 1 + z * z / n
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (p + z * z / (2 * n)) / d - half, (p + z * z / (2 * n)) / d + half


def sign_test(wins: int, losses: int) -> float:
    """Exact two-sided binomial p for paired wins vs losses (ties dropped)."""
    n = wins + losses
    tail = sum(math.comb(n, i) for i in range(min(wins, losses) + 1)) / 2 ** n if n else 1.0
    return min(1.0, 2 * tail)


def ok_by_question(split: str, name: str) -> dict[str, bool]:
    qs, done, conf = {q["id"]: q for q in queries(split)}, judged(), tops(split)[name]
    return {i: conf.get(i, "") in gold_units(q) or done.get((i, conf.get(i, ""))) is True for i, q in qs.items()}


def paired(split: str, a: str, b: str) -> None:
    x, y = ok_by_question(split, a), ok_by_question(split, b)
    wins, losses = sum(x[i] and not y[i] for i in x), sum(y[i] and not x[i] for i in x)
    print(f"pooled acc@1 {a} vs {b}: +{wins} / -{losses}, exact sign test p = {sign_test(wins, losses):.4f}")


def topk(split: str, name: str, k: int) -> None:
    """success@k: any of a config's first k answers acceptable (ranks 2.. pooled via RANKS)."""
    hits = [ok_by_question(split, name)] + [ok_by_question(split, f"{name}#{j}") for j in range(2, k + 1)]
    done, conf = judged(), [tops(split)[name]] + [tops(split)[f"{name}#{j}"] for j in range(2, k + 1)]
    qs = {q["id"]: q for q in queries(split)}
    n_ok = sum(any(h[i] for h in hits) for i in qs)
    open_ = sum(not any(h[i] for h in hits) and any(c.get(i) and c[i] not in gold_units(qs[i]) and (i, c[i]) not in done
                                                     for c in conf) for i in qs)
    lo, hi = wilson(n_ok, len(qs))
    print(f"{name} success@{k} {n_ok}/{len(qs)} {n_ok / len(qs):.1%} (95% {lo:.0%}-{hi:.0%})  unjudged misses {open_}")


def score(split: str) -> None:
    qs, done, unsure = {q["id"]: q for q in queries(split)}, judged(), judged("uncertain")
    for name, conf in tops(split).items():
        if "#" in name:
            continue
        strict = sum(conf.get(i, "") in gold_units(q) for i, q in qs.items())
        pooled = sum(conf.get(i, "") in gold_units(q) or done.get((i, conf.get(i, ""))) is True for i, q in qs.items())
        open_ = sum(bool(conf.get(i)) and conf[i] not in gold_units(q) and (i, conf[i]) not in done
                    for i, q in qs.items())
        unsure_n = sum(unsure.get((i, conf.get(i, ""))) is True for i in qs)
        lo, hi = wilson(pooled, len(qs))
        print(f"{name:5} n={len(qs)} strict acc@1 {strict}/{len(qs)} {strict / len(qs):.1%}  pooled acc@1 "
              f"{pooled}/{len(qs)} {pooled / len(qs):.1%} (95% {lo:.0%}-{hi:.0%})  uncertain {unsure_n}  unjudged {open_}")


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "cards":
        cards(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 10**6, sys.argv[4] if len(sys.argv) > 4 else "")
    elif cmd == "judge":
        judge(sys.argv[2] if len(sys.argv) > 2 else "", sys.argv[3] if len(sys.argv) > 3 else "")
    elif cmd == "inspect":
        inspect_candidate(sys.argv[2], sys.argv[3], sys.argv[4])
    elif cmd == "topk":
        topk(sys.argv[2], sys.argv[3], int(sys.argv[4]))
    elif cmd == "paired":
        paired(sys.argv[2], sys.argv[3], sys.argv[4])
    else:
        score(sys.argv[2])
