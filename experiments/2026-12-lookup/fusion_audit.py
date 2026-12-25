"""Paired offline fusion diagnostic. Read historical snapshots, never run their code.

From the project root with the prior research cache and model available:
  HF_HUB_OFFLINE=1 uv run python experiments/2026-12-lookup/fusion_audit.py collect <research .work>
  uv run python experiments/2026-12-lookup/fusion_audit.py report
  uv run python experiments/2026-12-lookup/fusion_audit.py evidence [--jsonl]
  HF_HUB_OFFLINE=1 uv run python experiments/2026-12-lookup/fusion_audit.py entry-collect <research .work>
  uv run python experiments/2026-12-lookup/fusion_audit.py entry-report <research .work>

Use a fresh output directory when the code, model, or input data changes.
"""
import json
import re
import shutil
import sys
import tempfile
from collections import Counter, defaultdict
from itertools import groupby
from pathlib import Path

from csearch.ask import CANDIDATES, SEARCH_DEPTH
from csearch.core.config import RepoConfig
from csearch.core.engine import index_repository
from csearch.core.index.embedder import LocalEmbedder
from csearch.core.index.store import IndexStore
from csearch.core.search.fuse import RRF_K, RankedCandidate, path_prior, reciprocal_rank_fuse
from csearch.core.search.retrieve import TOP_K_PER_LEG, retrieve_candidates

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / ".work/rank/native"
sys.path.insert(0, str(ROOT / "evals"))
from run_eval import (  # noqa: E402
    ExpectedSpan, RankedSpan, _compute_metrics, _first_relevant_rank, load_suites,
)


def capture(db, model, text, depth):
    legs = retrieve_candidates(db, model, text, limit_per_leg=depth)
    rows = {}
    for key, hits in (("vector", legs.dense), ("lexical", legs.lexical)):
        for hit in hits:
            cid = hit.chunk_id
            if cid not in rows:
                c = db.get_chunk(cid).chunk
                rows[cid] = dict(id=cid, file=c.file_path, symbol=c.name, kind=c.kind,
                                 start_line=c.start_line, end_line=c.end_line)
            rows[cid][key] = hit.rank
    return list(rows.values())


def save(path, config, encoder, questions):
    with IndexStore(config.db_path) as db:
        for q in questions:
            for depth in (TOP_K_PER_LEG, SEARCH_DEPTH):
                q[str(depth)] = capture(db, encoder, q["text"], depth)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(questions))
    tmp.replace(path)


def historical(source):
    for split, base, full in (("lfresh", "lookup_fresh", "lookup_ctx"),
                              ("lheld", "lookup_held", "lookup_held_ctx")):
        def read(name, tag):
            for line in (source / "bench" / f"{name}.jsonl").read_text().splitlines():
                q = json.loads(line)
                if q["split"] == tag:
                    yield q
        ctx = {q["id"].split("~")[0]: q for q in read(full, split + "c")}
        for q in read(base, split):
            other = ctx.pop(q["id"])
            if any(q[k] != other[k] for k in ("repo", "commit", "gold")):
                raise ValueError(f"mismatched pair {q['id']}")
            yield q, other
        if ctx:
            raise ValueError(f"unpaired questions {list(ctx)}")


def collect(source):
    from product_eval import sync
    import lib

    lib.REPOS = source / "repos"  # read_blobs uses git cat-file with lazy fetching disabled
    OUT.mkdir(parents=True, exist_ok=True)
    indexer, encoder = LocalEmbedder(), LocalEmbedder()
    rows = sorted(historical(source), key=lambda pair: (pair[0]["repo"], pair[0]["created"]),
                  reverse=True)
    for repo, group in groupby(rows, lambda pair: pair[0]["repo"]):
        slug = lib.slug(repo)
        cache = source / "lookup/ask"
        state = json.loads((cache / f"{slug}.state.json").read_text())
        have = state
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            tree = Path(tmp) / "copy"
            for title, full in group:
                path = OUT / f"{title['id']}.json"
                if path.parent != OUT or not path.is_relative_to(OUT):
                    raise ValueError(title["id"])
                if path.exists():
                    continue
                if not tree.exists():
                    shutil.copytree(cache / slug, tree)
                manifest = source / "snap" / slug / (title["commit"] + ".json")
                if any(not (tree / p).resolve().is_relative_to(tree) for p in have):
                    raise ValueError(repo)
                have = sync(repo, tree, json.loads(manifest.read_text()), have)
                config = RepoConfig(repo_root=tree)
                stats = index_repository(config, indexer)
                questions = []
                for q in (title, full):
                    gold = [dict(file=g["file"], start_line=g["start"], end_line=g["end"])
                            for g in q["gold"]]
                    questions.append(dict(id=q["id"], repo=repo, split=q["split"], text=q["query"],
                                          gold=gold, cached=have == state))
                save(path, config, encoder, questions)
                print(title["id"], stats.chunks_embedded, flush=True)

    for suite in load_suites(ROOT / "evals/labeled_queries"):
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            tree = Path(tmp) / "copy"
            shutil.copytree(suite.repo_path, tree, ignore=shutil.ignore_patterns(".git", ".venv"))
            config = RepoConfig(repo_root=tree)
            index_repository(config, indexer)
            for q in suite.queries:
                gold = [dict(file=g.file, start_line=g.start_line, end_line=g.end_line)
                        for g in q.expected]
                save(OUT / f"{q.id}.json", config, encoder, [
                    dict(id=q.id, repo=suite.name, split="labeled", text=q.query, gold=gold,
                         gap="vocab_gap" in q.tags)])
            print(suite.name, len(suite.queries), flush=True)


def interleave(first, second):
    """Take turns, consuming a slot only when a new chunk was selected."""
    queues = [iter(first), iter(second)]
    seen = set()
    while queues:
        queue = queues.pop(0)
        for cid in queue:
            if cid not in seen:
                seen.add(cid)
                yield cid
                queues.append(queue)
                break


CODE = re.compile(r"\w_\w|[a-z][A-Z]|\w(?:\.|/|::)\w+|\w+\(|\b[A-Z][A-Z]+\b|[\[\]{}=]")


def _fuse(rows, weights):
    def leg(key):
        return [RankedCandidate(c["id"], c[key], key) for c in rows if key in c]

    return reciprocal_rank_fuse(leg("vector"), leg("lexical"), limit=len(rows), weights=weights)


def orders(text, rows):
    weights = {c["id"]: path_prior(c["file"]) for c in rows}
    fused = _fuse(rows, weights)
    baseline = [h.chunk_id for h in fused]
    semantic = {c["id"]: 1 / (RRF_K + c["vector"]) for c in rows if "vector" in c}
    shared = {c["id"]: c["lexical"] for c in rows if "lexical" in c and c["id"] in semantic}
    best = sorted(semantic, key=lambda cid: -semantic[cid] * weights[cid])
    bounded = baseline
    if best and any("lexical" in c for c in rows) and len(text.split(None, 1)) == 2 and not CODE.search(text):
        floor = {cid: semantic[cid] + 1 / (RRF_K + 6) for cid in best[:5]}

        def priority(hit):
            cid = hit.chunk_id
            score = max(hit.raw_score, floor.get(cid, 0)) * weights[cid]
            return -score, shared.get(cid, float("inf")), cid

        bounded = [h.chunk_id for h in sorted(fused, key=priority)]
    return dict(shipped=baseline, bounded=bounded, balanced=list(interleave(baseline, best)))


def pool(chunks):
    # ask truncates before deduplication. No AI call is made.
    unique = {}
    for c in chunks[:SEARCH_DEPTH]:
        if c["kind"] != "module":
            unique.setdefault((c["file"], c["symbol"]), c)
    return list(unique.values())[:CANDIDATES]


def outcomes(q, depth):
    rows = q[str(depth)]
    by_id = {c["id"]: c for c in rows}
    gold = tuple(ExpectedSpan(**g) for g in q["gold"])
    for policy, ids in orders(q["text"], rows).items():
        if sorted(ids) != sorted(by_id):
            raise ValueError(f"candidate drift in {policy} for {q['id']}")
        chunks = [by_id[i] for i in ids]
        shortlist = chunks[:5] if depth == TOP_K_PER_LEG else pool(chunks)
        spans = [RankedSpan(c["file"], c["start_line"], c["end_line"], c["symbol"]) for c in shortlist]
        yield policy, _first_relevant_rank(spans, gold)


def report():
    groups = defaultdict(list)
    for path in sorted(OUT.glob("*.json")):
        for q in json.loads(path.read_text()):
            top = dict(outcomes(q, TOP_K_PER_LEG))
            deep = dict(outcomes(q, SEARCH_DEPTH))
            split = q["split"]
            row = (q["id"], top, deep)
            groups[split].append(row)
            if split == "labeled":
                if q["gap"]:
                    groups["vocab_gap"].append(row)
            else:
                form = "message" if split.endswith("c") else "title"
                groups[form].append(row)
                groups[form + ("_cached" if q["cached"] else "_restored")].append(row)
    for split, count in dict(lfresh=86, lfreshc=86, lheld=62, lheldc=62, labeled=52, vocab_gap=14).items():
        if len({qid for qid, _, _ in groups[split]}) != count or len(groups[split]) != count:
            raise ValueError(f"incomplete or duplicate {split} rows")
    print("| Data | n | Policy | First | Top five | Gained | Lost | MRR | Pool |")
    print("|---|---:|---|---:|---:|---:|---:|---:|---:|")
    for split, rows in sorted(groups.items()):
        for policy in ("shipped", "bounded", "balanced"):
            ranks = [top[policy] for _, top, _ in rows]
            wins = sum(not top["shipped"] and bool(top[policy]) for _, top, _ in rows)
            losses = sum(bool(top["shipped"]) and not top[policy] for _, top, _ in rows)
            deep = sum(bool(pool_ranks[policy]) for _, _, pool_ranks in rows)
            print(f"| {split} | {len(rows)} | {policy} | {ranks.count(1)} | {sum(map(bool, ranks))} "
                  f"| {wins} | {losses} | {_compute_metrics(ranks).mrr:.3f} | {deep} |")


def _check_legs(q, rows, depth):
    if len({c["id"] for c in rows}) != len(rows) or any(
        "vector" not in c and "lexical" not in c for c in rows
    ):
        raise ValueError(f"invalid candidates for {q['id']}")
    for key in ("vector", "lexical"):
        ranks = sorted(c[key] for c in rows if key in c)
        expected = depth if key == "vector" else min(depth, len(ranks))
        if ranks != list(range(1, expected + 1)):
            raise ValueError(f"incomplete {key} ranks for {q['id']}")


def _verified_lists(q):
    """Ensure the deep replay only adds ranks. IDs must still refer to the same chunk."""
    shallow, deep = q[str(TOP_K_PER_LEG)], q[str(SEARCH_DEPTH)]
    for rows, depth in ((shallow, TOP_K_PER_LEG), (deep, SEARCH_DEPTH)):
        _check_legs(q, rows, depth)
    prefix = {}
    for row in deep:
        c = row.copy()
        for key in ("vector", "lexical"):
            if c.get(key, 0) > TOP_K_PER_LEG:
                del c[key]
        if "vector" in c or "lexical" in c:
            prefix[c["id"]] = c
    if prefix != {c["id"]: c for c in shallow}:
        raise ValueError(f"depth prefix mismatch for {q['id']}")
    return shallow, {c["id"]: c for c in deep}


def _entry_orders(rows):
    weights = {c["id"]: path_prior(c["file"]) for c in rows}
    ids = [h.chunk_id for h in _fuse(rows, weights)]
    lifted = weights.copy()
    for c in rows:
        if weights[c["id"]] == 0.6 and c["kind"] != "module":
            lifted[c["id"]] = 1.0
    neutral = [h.chunk_id for h in _fuse(rows, lifted)]
    return ids, neutral, weights, weights != lifted


def evidence(q):
    """Diagnose one query. Rank every list without labels, then score by span overlap."""
    rows, deep = _verified_lists(q)
    ids, neutral, weights, _ = _entry_orders(rows)
    restored = [h.chunk_id for h in _fuse([deep[i] for i in ids], weights)]

    def distinct(*keys):
        kept = {}
        for i in ids:
            kept.setdefault(tuple(deep[i][k] for k in keys), i)
        return list(kept.values())

    gold = tuple(ExpectedSpan(**g) for g in q["gold"])
    relevant = []
    for c in rows:
        span = RankedSpan(c["file"], c["start_line"], c["end_line"], c["symbol"])
        if _first_relevant_rank([span], gold):
            relevant.append(c)
    hits = {c["id"] for c in relevant}

    def rank(order):
        return next((n for n, i in enumerate(order, 1) if i in hits), None)

    def shared(candidates):
        return any("vector" in c and "lexical" in c for c in candidates)

    position = rank(ids)
    group = "absent" if position is None else "hit" if position <= 5 else "lower"
    row = dict(id=q["id"], repo=q["repo"], group=group, syntax=bool(CODE.search(q["text"])),
               rank=position, shared=shared(relevant), shared_deep=shared(deep[i] for i in hits),
               restored=rank(restored), entry=rank(neutral), file_cap=rank(distinct("file")),
               symbol_cap=rank(distinct("file", "symbol")))
    target = next(c for c in relevant if c["id"] == ids[position - 1]) if position else None
    for key in ("vector", "lexical"):
        row[key] = min((c[key] for c in relevant if key in c), default=None)
        row["target_" + key] = target.get(key) if target else None
    if target:
        earlier = [(n, deep[i]) for n, i in enumerate(ids[:position - 1], 1)]
        siblings = [(n, c) for n, c in earlier if c["file"] == target["file"]]
        pieces = [(n, c) for n, c in siblings if c["symbol"] == target["symbol"]]
        for key, matches in (("file", siblings), ("symbol", pieces)):
            row[key + "_before"] = len(matches)
            row[key + "_top"] = sum(n <= 5 for n, _ in matches)
    return row


def evidence_pairs():
    pairs = {}
    for path in sorted(OUT.glob("*.json")):
        data = json.loads(path.read_text())
        if len(data) == 1 and data[0]["split"] == "labeled":
            continue
        title, full = data
        if (title["id"] in pairs or title["id"] + "~c" != full["id"]
                or title["split"] + "c" != full["split"] or title["repo"] != full["repo"]
                or not title["gold"] or title["gold"] != full["gold"]
                or not full["text"].startswith(title["text"])):
            raise ValueError(f"duplicate or mismatched pair in {path.name}")
        pairs[title["id"]] = (title, full)
    if Counter(t["split"] for t, _ in pairs.values()) != {"lfresh": 86, "lheld": 62}:
        raise ValueError("expected 148 historical pairs")
    return [dict(title=evidence(t), message=evidence(q)) for t, q in pairs.values()]


def evidence_report(pairs):
    print("# Offline ranking evidence\n")
    print("Generated by `uv run python experiments/2026-12-lookup/fusion_audit.py evidence`.")
    print("Historical pairs from the audit recorded in 9587a83, before the JavaScript change.")
    print("A hit means a labeled span overlaps a result in the first five, including enclosing")
    print("classes. Syntax means a marker such as an identifier, acronym or path was detected.")
    print("Plain means none was detected. Titles and full messages describe the same questions.\n")
    print("| Full messages | n | Syntax | Plain | Shared at 40 | Shared at 150 | Title hit |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    groups = {}
    for group in ("hit", "lower", "absent"):
        subset = [p for p in pairs if p["message"]["group"] == group]
        rows = groups[group] = [p["message"] for p in subset]
        code = sum(r["syntax"] for r in rows)
        print(f"| {group} | {len(rows)} | {code} | {len(rows)-code} | {sum(r['shared'] for r in rows)} "
              f"| {sum(r['shared_deep'] for r in rows)} | {sum(p['title']['group']=='hit' for p in subset)} |")
    print("\nLower means below fifth in the combined default lists. Absent means outside both.")
    print("Shared requires both methods to find the same relevant chunk from the default lists.\n")
    print("| Lower matches | n | Vector top five | Keyword top five | Either | Shared at 40 |")
    print("|---|---:|---:|---:|---:|---:|")
    for flag, label in ((True, "Syntax"), (False, "Plain")):
        rows = [r for r in groups["lower"] if r["syntax"] == flag]
        vector, lexical = ({r["id"] for r in rows if r[k] and r[k] <= 5} for k in ("vector", "lexical"))
        print(f"| {label} | {len(rows)} | {len(vector)} | {len(lexical)} | {len(vector | lexical)} "
              f"| {sum(r['shared'] for r in rows)} |")
    print()
    print("| Group | Best matching rank | 1–5 | 6–10 | 11–20 | 21–40 | 41+ | Missing |")
    print("|---|---|---:|---:|---:|---:|---:|---:|")
    for group, rows in groups.items():
        for key in ("rank", "vector", "lexical"):
            ranks = [r[key] for r in rows if r[key]]
            counts = [sum(lo < x <= hi for x in ranks)
                      for lo, hi in ((0, 5), (5, 10), (10, 20), (20, 40), (40, 80))]
            name = "combined" if key == "rank" else key
            print(f"| {group} | {name}", *counts, len(rows) - len(ranks), sep=" | ", end=" |\n")
    print("\nRanks use the first overlap separately in each list. For lower matches only,")
    print("count competitors relative to the first correct combined result. The last column")
    print("removes only those earlier competitors using known labels, an optimistic diagnostic.\n")
    print("| Shares | In first five | Anywhere earlier | Reaches five after removal |")
    print("|---|---:|---:|---:|")
    for key in ("file", "symbol"):
        rows = groups["lower"]
        print(f"| {key} | {sum(bool(r[key+'_top']) for r in rows)} "
              f"| {sum(bool(r[key+'_before']) for r in rows)} "
              f"| {sum(r['rank']-r[key+'_before'] <= 5 for r in rows)} |")
    print("\nEach replay starts with the same candidates. Caps keep the first result per file or")
    print("file and symbol. Restored fills in ranks through 150. Entry removes the 0.6 weight on")
    print("non-module chunks in `__init__.py`, `index.ts`, `index.js` and declaration files (`.d.ts`).")
    print("This hypothesis came from inspecting the misses. Gains and losses count changes")
    print("in top-five hits against the baseline. Repo counts are distinct within each direction.\n")
    print("| Form | Replay | First | Top five | Gained | Lost | Repos gained | Repos lost |")
    print("|---|---|---:|---:|---:|---:|---:|---:|")
    for form in ("message", "title"):
        rows = [p[form] for p in pairs]
        for key in ("rank", "symbol_cap", "file_cap", "restored", "entry"):
            hits = [r for r in rows if r[key] and r[key] <= 5]
            wins = [r["repo"] for r in hits if r["group"] != "hit"]
            losses = [r["repo"] for r in rows if r["group"] == "hit" and (not r[key] or r[key] > 5)]
            name = "baseline" if key == "rank" else key.replace("_", " ")
            print(f"| {form} | {name} | {sum(r[key] == 1 for r in rows)} "
                  f"| {len(hits)} | {len(wins)} | {len(losses)} "
                  f"| {len(set(wins))} | {len(set(losses))} |")


ENTRY = ROOT / ".work/entry/candidates"


def entry_plan(source):
    """Fix membership before ranking. Keep both forms attached to their original snapshot."""
    discovery = {p["message"]["repo"].casefold() for p in evidence_pairs()}

    def read(name):
        return [json.loads(s) for s in (source / "bench" / f"{name}.jsonl").read_text().splitlines()]

    titles = read("lookup")
    messages = [q for q in read("lookup_ctx") if q["split"] == "ldevc"]
    ctx = {q["id"]: q for q in messages}
    if (len(discovery) != 73 or Counter(q["split"] for q in titles) != {"ldev": 88, "ltest": 89}
            or len({q["id"] for q in titles}) != len(titles) or len(ctx) != len(messages)):
        raise ValueError("unexpected archive counts or duplicate questions")
    plan = []
    for t in titles:
        if t["repo"].casefold() in discovery or not t["gold"] or Path(t["id"]).name != t["id"]:
            raise ValueError(f"ineligible question {t['id']}")
        forms = [t]
        if t["split"] == "ldev":
            full = ctx.pop(t["id"] + "~c", None)
            if (not full or any(full[k] != t[k] for k in ("repo", "commit", "gold"))
                    or not full["query"].startswith(t["query"])):
                raise ValueError(f"mismatched pair {t['id']}")
            forms.append(full)
        snap = source / "snap" / t["repo"].replace("/", "__") / (t["commit"] + ".json")
        size = len(json.loads(snap.read_text()))
        possible = any(path_prior(g["file"]) == 0.6 for g in t["gold"])
        group = "small" if size <= 200 else "stress" if possible else "excluded"
        plan.append((group, possible, snap, forms))
    if (ctx or len({t["repo"].casefold() for t in titles}) != 69
            or Counter(a for a, _, _, _ in plan) != {"small": 37, "stress": 2, "excluded": 138}
            or Counter(forms[0]["split"] for _, p, _, forms in plan if p) != {"ltest": 4}):
        raise ValueError("incomplete archive or changed cohort")
    return plan


def entry_collect(source):
    from product_eval import sync
    import lib

    lib.REPOS = source / "repos"
    ENTRY.mkdir(parents=True, exist_ok=True)
    encoder = LocalEmbedder()
    todo = [item for item in entry_plan(source) if item[0] != "excluded"]
    todo.sort(key=lambda item: (item[0], item[3][0]["repo"].casefold(), item[3][0]["created"]))
    for (cohort, repo), group in groupby(todo, lambda item: (item[0], item[3][0]["repo"])):
        # A partial repo needs its full history. Chunk IDs can break exact ties.
        jobs = [(ENTRY / (forms[0]["id"] + ".json"), snap, forms) for _, _, snap, forms in group]
        if all(path.is_file() for path, _, _ in jobs):
            continue
        # A 1,575-character Next.js chunk expands to 4,222 tokens. Padding 16 rows
        # to that length exhausted the GPU budget. Only reduce indexing batch width.
        indexer = LocalEmbedder(batch_size=4) if cohort == "stress" else LocalEmbedder()
        with tempfile.TemporaryDirectory(dir=ENTRY) as tmp:
            tree, have = Path(tmp), {}
            config = RepoConfig(repo_root=tree)
            for path, snap, forms in jobs:
                print("start", path.stem, flush=True)
                have = sync(repo, tree, json.loads(snap.read_text()), have)
                stats = index_repository(config, indexer)
                with IndexStore(config.db_path) as db:
                    legs = [capture(db, encoder, q["query"], TOP_K_PER_LEG) for q in forms]
                tmpfile = path.with_suffix(".tmp")
                tmpfile.write_text(json.dumps(dict(forms=forms, legs=legs)))
                tmpfile.replace(path)
                print("saved", path.stem, stats.chunks_embedded, flush=True)


def entry_score(q, rows):
    _check_legs(q, rows, TOP_K_PER_LEG)
    baseline, lifted, _, exposed = _entry_orders(rows)
    by_id = {c["id"]: RankedSpan(c["file"], c["start_line"], c["end_line"], c["symbol"])
             for c in rows}
    kinds = {c["id"]: c["kind"] for c in rows}
    gold = tuple(ExpectedSpan(g["file"], g["start"], g["end"]) for g in q["gold"])

    def first(order):
        rank = _first_relevant_rank([by_id[i] for i in order], gold)
        if rank is None:
            return None, "absent"
        cid = order[rank - 1]
        span = by_id[cid]
        kind = kinds[cid]
        matching = [g for g in gold if _first_relevant_rank([span], (g,))]
        if kind == "class" and not any((span.start_line, span.end_line) ==
                                       (g.start_line, g.end_line) for g in matching):
            encloses = all(span.start_line <= g.start_line and span.end_line >= g.end_line
                           for g in matching)
            kind = "enclosing class" if encloses else "partial class"
        return rank, kind

    # Per-case inspection only. The hit rule above remains inclusive span overlap.
    exact = {i for i, s in by_id.items() if ExpectedSpan(s.file, s.start_line, s.end_line) in gold}
    positions = [next((n for n, i in enumerate(order, 1) if i in exact), "–")
                 for order in (baseline, lifted)]
    return dict(repo=q["repo"], exposed=exposed, changed=baseline[:5] != lifted[:5],
                shipped=first(baseline), lifted=first(lifted), positions=positions)


def entry_report(source):
    plan = entry_plan(source)
    groups = defaultdict(list)
    opportunities = []
    for group, possible, _, forms in plan:
        if group == "excluded":
            continue
        data = json.loads((ENTRY / (forms[0]["id"] + ".json")).read_text())
        if data["forms"] != forms:
            raise ValueError(f"stale capture for {forms[0]['id']}")
        for q, legs in zip(forms, data["legs"], strict=True):
            row = entry_score(q, legs)
            groups[group, q["split"]].append(row)
            if possible:
                opportunities.append((group, row))

    print("# Does lifting the entry-file penalty transfer?\n")
    print("Generated with `fusion_audit.py entry-report <research .work>`. Historical questions")
    print("were used in earlier research. No repository name overlaps the discovery set.")
    print("Small includes every snapshot with at most 200 files in its source manifest.")
    print("Stress adds only larger snapshots with an answer in a file weighted 0.6.")
    print("After memory exhaustion on Next.js, both stress indexes used batches of up to four")
    print("with GPU allocation limits. See the research record for settings and checks.")
    print("Rows are separate. ldevc repeats ldev with context. ltest has titles only.\n")
    print("| Group | Form | Questions | Repos | Eligible labels | Scored |")
    print("|---|---|---:|---:|---:|---:|")
    for tag in ("ldev", "ldevc", "ltest"):
        qs = [(p, q) for _, p, _, forms in plan for q in forms if q["split"] == tag]
        scored = sum(len(rows) for (_, split), rows in groups.items() if split == tag)
        print(f"| Archive | {tag} | {len(qs)} | {len({q['repo'] for _, q in qs})} "
              f"| {sum(p for p, _ in qs)} | {scored} |")
    print("\nIdentical top 40 per leg. Only non-module weights of 0.6 become 1.")
    print("Exposed means any such candidate. Changed means the ordered top five changed.")
    print("Counts use the first overlapping span. Enclosing means that first hit is a class")
    print("strictly containing all matching labels. Partial counts other non-exact class hits.")
    print("Pairs show shipped → lifted.\n")
    print("| Group | Form | N | Repos | Exposed | Changed | Cutoff | Hits | Gained | Lost "
          "| Repos gained | Repos lost | Enclosing | Partial |")
    print("|---|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---|---|")
    for (group, tag), rows in sorted(groups.items()):
        for cutoff in (1, 5):
            def hits(key):
                return {i for i, r in enumerate(rows) if r[key][0] and r[key][0] <= cutoff}

            before, after = hits("shipped"), hits("lifted")
            wins, losses = after - before, before - after
            old = Counter(rows[i]["shipped"][1] for i in before)
            new = Counter(rows[i]["lifted"][1] for i in after)
            print(f"| {group} | {tag} | {len(rows)} | {len({r['repo'] for r in rows})} "
                  f"| {sum(r['exposed'] for r in rows)} | {sum(r['changed'] for r in rows)} "
                  f"| {cutoff} | {len(before)} → {len(after)} | {len(wins)} | {len(losses)} "
                  f"| {len({rows[i]['repo'] for i in wins})} | {len({rows[i]['repo'] for i in losses})} "
                  f"| {old['enclosing class']} → {new['enclosing class']} "
                  f"| {old['partial class']} → {new['partial class']} |")
    print("\n## All titles with a potentially eligible answer\n")
    print("The last column locates the exact labeled lines in the same lists for inspection.")
    print("A dash means no such candidate. These ranks do not change the hit counts.\n")
    print("| Group | Repo | Shipped rank | First match | Lifted rank | First match | Exact span |")
    print("|---|---|---:|---|---:|---|---|")
    for group, r in opportunities:
        a, b = r["shipped"], r["lifted"]
        x, y = r["positions"]
        print(f"| {group} | {r['repo']} | {a[0] or '–'} | {a[1]} | {b[0] or '–'} | {b[1]} | {x} → {y} |")
    print("\nIncreasing only non-answer scores cannot improve the first answer's rank.")
    print("This bounds possible gains in the archive. Additional losses remain unmeasured.")


if __name__ == "__main__":
    if sys.argv[1:] == ["report"]:
        report()
    elif sys.argv[1:] == ["evidence"]:
        evidence_report(evidence_pairs())
    elif sys.argv[1:] == ["evidence", "--jsonl"]:
        for pair in evidence_pairs():
            print(json.dumps(pair))
    elif len(sys.argv) == 3 and sys.argv[1] == "collect":
        collect(Path(sys.argv[2]).resolve(strict=True))
    elif len(sys.argv) == 3 and sys.argv[1] == "entry-collect":
        entry_collect(Path(sys.argv[2]).resolve(strict=True))
    elif len(sys.argv) == 3 and sys.argv[1] == "entry-report":
        entry_report(Path(sys.argv[2]).resolve(strict=True))
    else:
        raise SystemExit(__doc__)
