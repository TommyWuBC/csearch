"""Score retrieval configs on benchmark v1 (see PLAN.md for metrics).

  uv run python experiments/2026-11-research/run.py <dev|test|all> '<spec>' ... [--sets=swe,poly,fresh] [--by=tag]
Spec tokens: model=<m>[+<m2>] tpl=code|desc alt=desc fuse=dense|bm25|rrf w=0.3 prior=1 lexsum=1 pick=<cache name>
Per-query results go to .work/runs/<spec>.<split>.json for analysis.
"""

from __future__ import annotations

import json
import re
import sys
from collections import defaultdict

import numpy as np
from index import BM25, Units, desc_key, toks
from lib import CACHE, VEC, WORK, queries, slug

RUNS = WORK / "runs"
RUNS.mkdir(exist_ok=True)


def parse(spec: str) -> dict:
    cfg = {"tpl": "code", "fuse": "dense"}
    for tok in spec.split():
        k, v = tok.split("=")
        cfg[k] = float(v) if k == "w" else int(v) if k in ("prior", "lexsum", "depth") else v
    return cfg


class Repo:
    """Everything needed to rank one repo's queries, loaded once."""

    def __init__(self, repo: str):
        self.u = Units.load(repo)
        self.hashes = None
        self._bm, self._vec = {}, {}
        self.calls, self.callers = None, None

    def bm25(self, with_desc: bool) -> BM25:
        if with_desc not in self._bm:
            self._bm[with_desc] = BM25.load(self.u, with_desc)
        return self._bm[with_desc]

    def vectors(self, model: str, tpl: str) -> tuple[np.ndarray, np.ndarray]:
        """(matrix float16, unit-key -> matrix row or -1)."""
        if (model, tpl) not in self._vec:
            if self.hashes is None:
                self.hashes = [desc_key(t) for t in self.u.texts]
            z = np.load(VEC / f"{slug(self.u.repo)}.{model}.{tpl}.npz", allow_pickle=True)
            row_of = {h: i for i, h in enumerate(z["keys"].tolist())}
            m = np.array([row_of.get(h, -1) for h in self.hashes], np.int64)
            if tpl == "code":  # a non-implementation text has no code vector
                m[~self.u.impl_keys] = -1
            self._vec[(model, tpl)] = (z["v"].astype(np.float32), m)
        return self._vec[(model, tpl)]


_QV: dict[str, dict[str, np.ndarray]] = {}
_QX: dict[str, dict] = {}


def qx_cache(name: str) -> dict:
    if name not in _QX:
        _QX[name] = json.loads((CACHE / f"qx.{name}.json").read_text())
    return _QX[name]


def qvec(model: str, qid: str, file: str | None = None, missing_ok: bool = False) -> np.ndarray | None:
    name = file or f"q.{model}"
    if name not in _QV:
        z = np.load(VEC / f"{name}.npz", allow_pickle=True)
        _QV[name] = dict(zip(z["ids"].tolist(), z["v"].astype(np.float32)))
    return _QV[name].get(qid) if missing_ok else _QV[name][qid]


def dense_keys(repo: Repo, model: str, tpl: str, qv: np.ndarray) -> np.ndarray:
    mat, m = repo.vectors(model, tpl)
    out = np.full(len(m), -1.0, np.float32)
    ok = m >= 0
    out[ok] = (mat @ qv)[m[ok]]
    return out


def rank(repo: Repo, q: dict, cfg: dict, k: int = 50) -> list[int]:
    """Row indices of the best k distinct (file, name) results for a query."""
    u = repo.u
    rows = u.rows(q["commit"])
    keys = u.key[rows]
    n = len(rows)
    dense = np.zeros(n, np.float32)
    if cfg["fuse"] != "bm25":
        models = cfg["model"].split("+")
        for model in models:
            qv = qvec(model, q["id"])
            if cfg.get("hyde"):  # hyde=<qx name>: average the query with the LLM-guessed snippet (HyDE)
                h = qvec(model, q["id"], f"q.{model}.hyde-{cfg['hyde']}", missing_ok=True)
                if h is not None:  # no expansion for this query (unusable reply, not cached): plain query vector
                    qv = (qv + h) / np.linalg.norm(qv + h)
            d = dense_keys(repo, model, cfg["tpl"], qv)
            if cfg.get("alt"):
                d = np.maximum(d, dense_keys(repo, model, cfg["alt"], qv))
            dense += d[keys] / len(models)
    lex = np.zeros(n, np.float32)
    if cfg["fuse"] != "dense":
        text = q["query"]
        if cfg.get("qx"):  # LLM-guessed identifiers / snippet added to the keyword query
            x = qx_cache(cfg["qx"]).get(q["id"], {})
            text += "\n" + " ".join(x.get("terms", [])) + "\n" + x.get("code", "")
        lex = repo.bm25(bool(cfg.get("lexsum"))).scores(toks(text, drop_stop=True), keys)[keys]
    fuse, w = cfg["fuse"], cfg.get("w", 0.5)
    if fuse == "dense":
        score = dense
    elif fuse == "bm25":
        score = lex
    else:  # reciprocal rank fusion over each leg's top `depth` (default 100)
        score = np.zeros(n, np.float32)
        for vec, weight in ((dense, 1.0), (lex, w)):
            top = np.argsort(-vec)[:cfg.get("depth", 100)]
            score[top] += weight / (60 + np.arange(1, len(top) + 1))
    if cfg.get("prior"):
        p = u.prior[rows]
        score = np.where(score > 0, score * p, score / np.maximum(p, 1e-6))
    out, seen = [], set()
    for i in np.argsort(-score, kind="stable"):
        r = int(rows[i])
        unit = (u.file[r], u.name[r])
        if unit in seen or u.kind[r] == "module":
            continue
        seen.add(unit)
        out.append(r)
        if len(out) >= k:
            break
    if cfg.get("expand"):
        out = expand(repo, rows, score, out, cfg["expand"], k)
    return out


CALL = re.compile(r"(?<![\w$])([A-Za-z_$][\w$]*)\s*\(")


def expand(repo: Repo, rows: np.ndarray, score: np.ndarray, out: list[int], spec: str, k: int) -> list[int]:
    """expand=M:J[:c|r|b]: after each of the top M results, insert up to J of the functions it calls (c), that call
    it (r) or both (b, default), best first-stage score first. Names matching more than 5 functions are ignored."""
    u = repo.u
    m, j, *mode = spec.split(":")
    m, j, mode = int(m), int(j), (mode[0] if mode else "b")
    if repo.calls is None:
        repo.calls = [frozenset(CALL.findall(t.split("\n", 1)[-1])) for t in u.texts]
        callers = defaultdict(list)
        for key, names in enumerate(repo.calls):
            for nm in names:
                callers[nm].append(key)
        repo.callers = callers
    pos = {int(r): i for i, r in enumerate(rows)}
    by_name, by_key = defaultdict(list), defaultdict(list)
    for r in rows.tolist():
        if u.kind[r] != "module":
            by_name[u.name[r].rsplit(".", 1)[-1]].append(r)
            by_key[int(u.key[r])].append(r)
    new, seen = [], set()

    def add(r):
        unit = (u.file[r], u.name[r])
        if unit not in seen:
            seen.add(unit)
            new.append(r)

    for r in out[:m]:
        add(r)
        nb = []
        if mode in "cb":
            nb += [x for c in repo.calls[u.key[r]] if len(by_name.get(c, ())) <= 5 for x in by_name.get(c, ())]
        if mode in "rb":
            mine = u.name[r].rsplit(".", 1)[-1]
            keys = repo.callers.get(mine, ())
            if len(by_name.get(mine, ())) <= 5:
                nb += [x for key in keys for x in by_key.get(key, ())][:50]
        nb = sorted({x for x in nb if x != r}, key=lambda x: -score[pos[x]])
        added = 0
        for x in nb:
            if added >= j:
                break
            if (u.file[x], u.name[x]) not in seen:
                add(x)
                added += 1
    for r in out[m:]:
        add(r)
    return new[:k]


def apply_pick(u: Units, ranked: list[int], picked: list[list[str]], rows: np.ndarray | None = None) -> list[int]:
    """Picked units first, then the rest of `ranked`. With the snapshot's `rows`, picked units from outside the
    pool (a finalist that also read an agent's citations) are placed too; otherwise they are dropped."""
    pos = {(u.file[r], u.name[r]): r for r in ranked}
    if rows is not None and any(tuple(p) not in pos for p in picked):
        for r in rows.tolist():
            if u.kind[r] != "module":
                pos.setdefault((u.file[r], u.name[r]), r)
    first = [pos[tuple(p)] for p in picked if tuple(p) in pos]
    return first + [r for r in ranked if r not in first]


def candidate_fingerprint(u: Units, q: dict, ranked: list[int]) -> str:
    candidates = [(u.file[r], u.name[r], int(u.start[r]), desc_key(u.texts[u.key[r]])) for r in ranked]
    return desc_key(json.dumps([q["query"], q["commit"], candidates]))


def score_query(u: Units, q: dict, ranked: list[int]) -> dict:
    gold = {(g["file"], g["name"]) for g in q["gold"]}
    units = [(u.file[r], u.name[r]) for r in ranked]
    hit = next((i + 1 for i, x in enumerate(units) if x in gold), None)
    files = list(dict.fromkeys(f for f, _ in units))
    gfiles = {f for f, _ in gold}
    fhit = next((i + 1 for i, f in enumerate(files) if f in gfiles), None)
    return {"id": q["id"], "set": q["set"], "repo": q["repo"], "tags": q["tags"], "rank": hit, "frank": fhit,
            "all5": gold <= set(units[:5]), "top": [f"{f}:{n}" for f, n in units[:5]]}


def evaluate(split: str, spec: str, sets: tuple[str, ...] | None = None, by: str | None = None,
             repos: tuple[str, ...] | None = None) -> list[dict]:
    cfg = parse(spec)
    qs = [q for q in queries(None if split == "all" else split, sets) if repos is None or q["repo"] in repos]
    picks = json.loads((CACHE / f"pick.{cfg['pick']}.json").read_text()) if cfg.get("pick") else {}
    for label, data in (("pick", picks), ("qx", qx_cache(cfg["qx"]) if cfg.get("qx") else {})):
        if cfg.get(label):
            missing = [q["id"] for q in qs if q["id"] not in data]
            if missing:
                raise ValueError(f"Incomplete {label} cache: {len(missing)}/{len(qs)} missing; resume the run first")
    results = []
    by_repo = defaultdict(list)
    for q in qs:
        by_repo[q["repo"]].append(q)
    for name, rq in sorted(by_repo.items()):
        repo = Repo(name)
        for q in rq:
            # a pick over a deeper list (R90c F6: n=200) is checked against that many candidates
            ranked = rank(repo, q, cfg, k=max(100, int(picks[q["id"]]["n"])) if cfg.get("pick") else 100)
            if cfg.get("pick"):
                picked = picks[q["id"]]
                if parse(picked["spec"]) != {k: v for k, v in cfg.items() if k != "pick"}:
                    raise ValueError(f"Pick configuration mismatch: {q['id']}")
                expected = candidate_fingerprint(repo.u, q, ranked[:picked["n"]])
                if picked.get("candidates") != expected:
                    raise ValueError(f"Stale pick candidates: {q['id']}; rerun pick.py to refresh the cache")
                inpool = {(repo.u.file[r], repo.u.name[r]) for r in ranked}
                outside = any(tuple(p) not in inpool for p in picked["best"])  # e.g. a union finalist's agent units
                ranked = apply_pick(repo.u, ranked, picked["best"], repo.u.rows(q["commit"]) if outside else None)
            results.append(score_query(repo.u, q, ranked))
    safe = re.sub(r"[^\w=+.-]+", "_", spec) + (f".repos-{len(repos)}-{abs(hash(repos)) % 10**6}" if repos else "")
    (RUNS / f"{safe}.{split}.json").write_text(json.dumps(results))
    report(spec, results, by)
    return results


def summary(rs: list[dict]) -> str:
    n = len(rs)

    def at(k, key="rank"):
        return sum(r[key] is not None and r[key] <= k for r in rs) / max(n, 1)

    mrr = sum(1 / r["rank"] for r in rs if r["rank"]) / max(n, 1)
    return (f"n={n:3} acc@1 {at(1):.2f} acc@5 {at(5):.2f} all@5 {sum(r['all5'] for r in rs) / max(n, 1):.2f} "
            f"MRR {mrr:.2f} file@1 {at(1, 'frank'):.2f} file@5 {at(5, 'frank'):.2f} cov@30 {at(30):.2f} "
            f"cov@100 {at(100):.2f}")


def report(spec: str, rs: list[dict], by: str | None = None) -> None:
    print(f"== {spec}", flush=True)
    for s in sorted({r["set"] for r in rs}):
        print(f"   {s:6} {summary([r for r in rs if r['set'] == s])}")
        if by:
            sel = [r for r in rs if r["set"] == s and by in r["tags"]]
            rest = [r for r in rs if r["set"] == s and by not in r["tags"]]
            print(f"     {by:>14}: {summary(sel)}\n     {'not ' + by:>14}: {summary(rest)}")
    print(f"   {'ALL':6} {summary(rs)}", flush=True)


if __name__ == "__main__":
    split = sys.argv[1]
    opts = dict(a[2:].split("=", 1) for a in sys.argv[2:] if a.startswith("--"))
    sets = tuple(opts["sets"].split(",")) if "sets" in opts else None
    for spec in [a for a in sys.argv[2:] if not a.startswith("--")]:
        evaluate(split, spec, sets, opts.get("by"), tuple(opts["repos"].split(",")) if "repos" in opts else None)
