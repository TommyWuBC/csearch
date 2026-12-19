"""Lookup dev questions through csearch's own index and query path (I8 evidence for the default-model change,
LOG 2026-12-09). No model calls.

  uv run python experiments/2026-12-lookup/product_eval.py run <granite|jina|fake> [repo ...]
  uv run python experiments/2026-12-lookup/product_eval.py score [model ...]
  uv run python experiments/2026-12-lookup/product_eval.py variants [model ...]   fusion variants replayed offline
  uv run python experiments/2026-12-lookup/product_eval.py compare jina+granite:no-prior/granite+lexr:shipped ...

Per repo, the questions (one snapshot commit each) share one working tree that is synced to each snapshot in date
order, so the product's incremental indexing re-embeds only changed files. Each question is asked as its title
(ldev) and with its context (ldevc), each with and without the path prior. Hit = a returned chunk overlapping a
gold span (the eval harness's rule). Snapshot files are data: written and parsed, never run.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "2026-11-research"))
from build import read_blobs  # noqa: E402
from lib import SNAP, WORK, queries, slug  # noqa: E402

from csearch.core.config import RepoConfig  # noqa: E402
from csearch.core.engine import index_repository  # noqa: E402
from csearch.core.index.embedder import FakeEmbedder, LocalEmbedder, create_embedder  # noqa: E402
from csearch.core.index.store import IndexStore  # noqa: E402
from csearch.core.search.fuse import reciprocal_rank_fuse  # noqa: E402
from csearch.core.search.retrieve import RetrievedCandidates, path_weights, retrieve_candidates  # noqa: E402

OUT = WORK / "lookup/product"
def jina_fp16() -> LocalEmbedder:
    """The default until 2026-12, in fp16 for time (disclosed, LOG D3; fp16 vs fp32 cosine checked there)."""
    emb = LocalEmbedder("jinaai/jina-embeddings-v2-base-code", 768)
    emb._load_model().half()
    return emb


def granite_hdr():
    """Proposed model embedding the research harness's text: a 'path :: name' header (and the docstring when it is
    outside the chunk text) before the code. Patched in this process only; keyword search reads chunk identifiers
    and comments, so only the dense leg sees the header."""
    import dataclasses

    from csearch.core import engine

    def with_header(chunk, rel_path):
        doc = f"{chunk.docstring}\n" if chunk.docstring and chunk.docstring not in chunk.text else ""
        return dataclasses.replace(chunk, file_path=rel_path, text=f"{rel_path} :: {chunk.name}\n{doc}{chunk.text}")

    engine._with_relative_path = with_header
    return create_embedder("local")


def lex_research():
    """Keyword index + query built like the research BM25: one column with every code word and its counts, the path
    and name, whole compound words plus their parts, light stemming, the research stopwords. Dense leg is fake: only
    this run's keyword dumps are used (`combo`)."""

    from index import toks  # the research tokenizer (2026-11-accuracy first_stage)

    from csearch.core.index import lexical, store

    def build(chunk):
        words = toks(f"{chunk.file_path} :: {chunk.name}\n{chunk.docstring or ''}\n{chunk.text}")
        return lexical.FtsDocument(name="", identifiers=" ".join(words), docstring="", comments="")

    store.build_fts_document = build
    lexical.prepare_fts_query = lambda q: " OR ".join(f'"{t}"' for t in dict.fromkeys(toks(q, drop_stop=True))) or None
    return FakeEmbedder(model_id="fake-lex", dims=8)


EMBEDDERS = {
    "granite": lambda: create_embedder("local"),  # the proposed default, exactly as shipped
    "granite-hdr": granite_hdr,
    "lexr": lex_research,
    "jina": jina_fp16,
    "fake": lambda: FakeEmbedder(dims=8),  # plumbing smoke test only
}
CELLS = [f"{v}.p{p}" for v in ("title", "context") for p in (0, 1)]


def free_memory_pct() -> int:
    out = subprocess.run(["memory_pressure"], capture_output=True, text=True).stdout
    return int(out.rsplit("free percentage:", 1)[-1].strip().rstrip("%") or 0)


def sync(repo: str, tree: Path, manifest: list, have: dict[str, str]) -> dict[str, str]:
    """Make `tree` hold exactly the snapshot's indexable files (blobs over 1 MB or 400k chars stay absent)."""
    want, root = {p: sha for p, sha, _lang in manifest}, tree.resolve()
    for p in set(have) - set(want):
        (tree / p).unlink(missing_ok=True)
    todo = {p: sha for p, sha in want.items() if have.get(p) != sha}
    shas = sorted(set(todo.values()))
    texts = {}
    for i in range(0, len(shas), 500):
        texts |= read_blobs(repo, shas[i:i + 500])
    for p, sha in todo.items():
        dest = (tree / p).resolve()
        if not dest.is_relative_to(root):  # untrusted path names: never write outside the tree
            raise SystemExit(f"unsafe path in {repo}: {p!r}")
        if sha in texts and len(texts[sha]) < 400_000:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(texts[sha], encoding="utf-8")
        else:
            dest.unlink(missing_ok=True)
    return want


def first_hit(chunks: list, gold: list[dict]) -> int | None:
    for rank, c in enumerate(chunks, 1):
        if any(c.file_path == g["file"] and c.start_line <= g["end"] and c.end_line >= g["start"] for g in gold):
            return rank
    return None


def run(model: str, repos: list[str]) -> None:
    emb, qs = EMBEDDERS[model](), queries("ldev")
    ctx = {q["id"].split("~")[0]: q["query"] for q in queries("ldevc")}
    out = OUT / f"{model}.jsonl"
    OUT.mkdir(parents=True, exist_ok=True)
    done = {json.loads(x)["id"] for x in out.read_text().splitlines()} if out.exists() else set()
    for repo in repos or sorted({q["repo"] for q in qs}):
        todo = sorted((q for q in qs if q["repo"] == repo and q["id"] not in done), key=lambda q: q["created"])
        if not todo:
            continue
        if (free := free_memory_pct()) < int(os.environ.get("MINFREE", 25)):  # lower only for CPU-only runs
            print(f"STOP: free memory {free}% before {repo}", file=sys.stderr)
            sys.exit(3)
        tree, state = OUT / f"{slug(repo)}.{model}", OUT / f"{slug(repo)}.{model}.state.json"
        tree.mkdir(exist_ok=True)
        have = json.loads(state.read_text()) if state.exists() else {}
        for q in todo:
            have = sync(repo, tree, json.loads((SNAP / slug(repo) / f"{q['commit']}.json").read_text()), have)
            state.write_text(json.dumps(have))
            config, t0 = RepoConfig(repo_root=tree), time.time()
            index_repository(config, emb)
            row = {"id": q["id"], "repo": repo, "index_s": round(time.time() - t0, 1)}
            with IndexStore(config.db_path) as store:
                store.migrate()
                for variant, text in (("title", q["query"]), ("context", ctx[q["id"]])):
                    t1 = time.time()
                    deep = retrieve_candidates(store, emb, text, limit_per_leg=200)
                    got = RetrievedCandidates(deep.dense[:40], deep.lexical[:40])  # the shipped depth (same order)
                    weights = path_weights(store, got)
                    for prior in (0, 1):
                        hits = reciprocal_rank_fuse(got.dense, got.lexical, limit=5, weights=weights if prior else None)
                        chunks = [s.chunk for h in hits if (s := store.get_chunk(h.chunk_id))]
                        top = chunks[0] if chunks else None
                        row[f"{variant}.p{prior}"] = {
                            "rank": first_hit(chunks, q["gold"]),
                            "file1": bool(top) and top.file_path in {g["file"] for g in q["gold"]},
                            "top": f"{top.file_path}:{top.name}" if top else "",
                        }
                    row[f"{variant}.ms"] = round((time.time() - t1) * 1000)
                    # Deep candidate lists, so fusion variants (depth, module/test handling) can be scored offline
                    row[f"{variant}.cands"] = {
                        leg: [[c.chunk_id, s.chunk.file_path, s.chunk.start_line, s.chunk.end_line, s.chunk.kind,
                               s.chunk.name] for c in cands if (s := store.get_chunk(c.chunk_id))]
                        for leg, cands in (("dense", deep.dense), ("lexical", deep.lexical[:100]))
                    }
            with out.open("a") as f:
                f.write(json.dumps(row) + "\n")
            print(f"{model} {q['id']} index {row['index_s']}s "
                  + " ".join(f"{c}={row[c]['rank']}" for c in CELLS), file=sys.stderr, flush=True)


def score(models: list[str]) -> None:
    from pool import sign_test, wilson

    rows = {m: {json.loads(x)["id"]: json.loads(x) for x in (OUT / f"{m}.jsonl").read_text().splitlines()}
            for m in models or ("jina", "granite")}
    common = sorted(set.intersection(*(set(r) for r in rows.values())))
    n = len(common)
    print(f"{n} questions in common ({len({rows[next(iter(rows))][i]['repo'] for i in common})} repos)")
    print("| config | acc@1 (95%) | recall@5 | MRR | file@1 |\n|---|---:|---:|---:|---:|")
    for m, r in rows.items():
        for c in CELLS:
            ranks = [r[i][c]["rank"] for i in common]
            k = sum(x == 1 for x in ranks)
            lo, hi = wilson(k, n)
            print(f"| {m} {c} | {k}/{n} {k / n:.1%} ({lo:.0%}-{hi:.0%}) | {sum(x is not None for x in ranks) / n:.1%} "
                  f"| {sum(1 / x for x in ranks if x) / n:.3f} | {sum(r[i][c]['file1'] for i in common) / n:.1%} |")
    if len(rows) == 2:
        (a, ra), (b, rb) = rows.items()
        for v in ("title", "context"):
            for ca, cb in ((f"{v}.p0", f"{v}.p0"), (f"{v}.p1", f"{v}.p1"), (f"{v}.p0", f"{v}.p1")):
                x = [ra[i][ca]["rank"] == 1 for i in common]
                y = [rb[i][cb]["rank"] == 1 for i in common]
                w, lo_ = sum(p and not q for p, q in zip(y, x)), sum(q and not p for p, q in zip(y, x))
                print(f"acc@1 {b} {cb} vs {a} {ca}: +{w} / -{lo_}, p = {sign_test(w, lo_):.4f}")


VARIANTS = {  # name: (leg depth, dense leg = implementation chunks only, never return module chunks, path prior)
    "shipped": (40, False, False, True),
    "no-prior": (40, False, False, False),
    "depth100": (100, False, False, True),
    "no-module": (40, False, True, True),
    "impl-dense": (40, True, False, True),
    "impl+nomod": (40, True, True, True),
    "research-like": (100, True, True, True),
}


def fuse_offline(cands: dict, depth: int, impl: bool, nomod: bool, prior: bool) -> list[list]:
    """Replays reciprocal_rank_fuse on dumped candidates (RRF k=60, ties by chunk id)."""
    from csearch.core.search.fuse import path_prior

    dense = [c for c in cands["dense"] if not impl or (path_prior(c[1]) == 1.0 and c[4] != "module")][:depth]
    total, info = {}, {}
    for leg in (dense, cands["lexical"][:depth]):
        for r, c in enumerate(leg, 1):
            total[c[0]] = total.get(c[0], 0.0) + 1 / (60 + r)
            info[c[0]] = c
    weighted = {i: s * (path_prior(info[i][1]) if prior else 1.0) for i, s in total.items()}
    order = sorted(total, key=lambda i: (-weighted[i], i))
    return [info[i] for i in order if not (nomod and info[i][4] == "module")][:5]


def load_rows(m: str) -> list[dict]:
    """A run's rows with candidate dumps, or for "<dense run>+<keyword run>" one run's dense leg fused with another
    run's keyword leg (rows sorted by id)."""

    def load(m: str) -> dict[str, dict]:
        return {r["id"]: r for x in (OUT / f"{m}.jsonl").read_text().splitlines() if "title.cands" in (r := json.loads(x))}

    if "+" not in m:
        return [r for _, r in sorted(load(m).items())]
    dm, lm = m.split("+")
    d, k = load(dm), load(lm)
    rows = []
    for i in sorted(set(d) & set(k)):
        r = json.loads(json.dumps(d[i]))
        for v in ("title", "context"):
            ids = {tuple(c[1:4]) + (c[5],): c[0] for c in r[f"{v}.cands"]["dense"]}
            r[f"{v}.cands"]["lexical"] = [[ids.get(tuple(c[1:4]) + (c[5],), 10**9 + c[0]), *c[1:]]
                                          for c in k[i][f"{v}.cands"]["lexical"]]  # same chunk, same id
            r[f"{v}.p1"] = {"rank": "combo"}  # no live result to replay
        rows.append(r)
    return rows


def replay(rows: list[dict], v: str, spec: tuple, gold: dict) -> tuple[list, list]:
    """First-hit rank (None = not in top 5) and file@1 per row for one fusion variant."""
    from types import SimpleNamespace

    ranks, file1 = [], []
    for r in rows:
        top = fuse_offline(r[f"{v}.cands"], *spec)
        chunks = [SimpleNamespace(file_path=c[1], start_line=c[2], end_line=c[3]) for c in top]
        ranks.append(first_hit(chunks, gold[r["id"]]))
        file1.append(bool(top) and top[0][1] in {g["file"] for g in gold[r["id"]]})
    return ranks, file1


def compare(pairs: list[str]) -> None:
    """Paired comparisons, each "<run>:<variant>/<run>:<variant>" (B vs A): acc@1 and recall@5 with sign tests."""
    from pool import sign_test

    gold = {q["id"]: q["gold"] for q in queries("ldev")}
    for pair in pairs:
        (ra, va), (rb, vb) = (side.split(":") for side in pair.split("/"))
        a, b = load_rows(ra), load_rows(rb)
        assert [r["id"] for r in a] == [r["id"] for r in b], "different question sets"
        for v in ("title", "context"):
            xa, _ = replay(a, v, VARIANTS[va], gold)
            xb, _ = replay(b, v, VARIANTS[vb], gold)
            out = []
            for label, test in (("acc@1", lambda x: x == 1), ("recall@5", lambda x: x is not None)):
                ha, hb = [test(x) for x in xa], [test(x) for x in xb]
                w, lo = sum(p and not q for p, q in zip(hb, ha)), sum(q and not p for p, q in zip(hb, ha))
                out.append(f"{label} {sum(hb)} vs {sum(ha)} (+{w}/-{lo}, p={sign_test(w, lo):.3f})")
            print(f"{rb}:{vb} vs {ra}:{va} {v:7} n={len(a)}  " + "  ".join(out))


def variants(models: list[str]) -> None:
    from pool import sign_test

    gold = {q["id"]: q["gold"] for q in queries("ldev")}
    for m in models or ("jina", "granite"):
        rows = load_rows(m)
        n = len(rows)
        print(f"\n{m}: {n} questions | variant: acc@1 / recall@5 / file@1 (sign test on acc@1 vs shipped)")
        for v in ("title", "context"):
            base = None
            for name, spec in VARIANTS.items():
                ranks, file1 = replay(rows, v, spec, gold)
                for r, rank in zip(rows, ranks):
                    if name == "shipped" and r[f"{v}.p1"]["rank"] != "combo" and rank != r[f"{v}.p1"]["rank"]:
                        print(f"  REPLAY MISMATCH {r['id']} {v}: {rank} vs {r[f'{v}.p1']['rank']}")
                hit1 = [x == 1 for x in ranks]
                base = base or hit1
                w, lo = sum(a and not b for a, b in zip(hit1, base)), sum(b and not a for a, b in zip(hit1, base))
                print(f"  {v:7} {name:13} {sum(hit1):2}/{n} {sum(hit1) / n:5.1%} / {sum(x is not None for x in ranks) / n:5.1%}"
                      f" / {sum(file1) / n:5.1%}   +{w}/-{lo} p={sign_test(w, lo):.3f}")


if __name__ == "__main__":
    {"run": lambda: run(sys.argv[2], sys.argv[3:]), "variants": lambda: variants(sys.argv[2:]),
     "compare": lambda: compare(sys.argv[2:])}.get(
        sys.argv[1], lambda: score(sys.argv[2:]))()
