"""Paired offline fusion diagnostic. Read historical snapshots, never run their code.

From the project root with the prior research cache and model available:
  HF_HUB_OFFLINE=1 uv run python experiments/2026-12-lookup/fusion_audit.py collect <research .work>
  uv run python experiments/2026-12-lookup/fusion_audit.py report

Use a fresh output directory when the code, model, or input data changes.
"""
import json
import re
import shutil
import sys
import tempfile
from collections import defaultdict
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


def orders(text, rows):
    def leg(key):
        return [RankedCandidate(c["id"], c[key], key) for c in rows if key in c]

    dense, lexical = leg("vector"), leg("lexical")
    weights = {c["id"]: path_prior(c["file"]) for c in rows}
    fused = reciprocal_rank_fuse(dense, lexical, limit=len(rows), weights=weights)
    baseline = [h.chunk_id for h in fused]
    semantic = {h.chunk_id: 1 / (RRF_K + h.rank) for h in dense}
    best = sorted(semantic, key=lambda cid: -semantic[cid] * weights[cid])
    bounded = baseline
    if dense and lexical and len(text.split(None, 1)) == 2 and not CODE.search(text):
        floor = {cid: semantic[cid] + 1 / (RRF_K + 6) for cid in best[:5]}
        shared = {h.chunk_id: h.rank for h in lexical if h.chunk_id in semantic}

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


if __name__ == "__main__":
    if sys.argv[1:] == ["report"]:
        report()
    elif len(sys.argv) == 3 and sys.argv[1] == "collect":
        collect(Path(sys.argv[2]).resolve(strict=True))
    else:
        raise SystemExit(__doc__)
