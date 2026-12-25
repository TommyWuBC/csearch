"""Measure a clean index of adjacent JavaScript functions. Run once per fresh process.

HF_HUB_OFFLINE=1 uv run python experiments/2026-12-lookup/chunk_cost.py
uv run python experiments/2026-12-lookup/chunk_cost.py path/to/vue.global.prod.js

An optional bundle is parsed as data with deterministic vectors to isolate indexing
overhead. The synthetic probe uses the default model and checks a real search.
"""
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

from csearch.core.chunker import chunk_file
from csearch.core.config import RepoConfig
from csearch.core.engine import index_repository, query_repository
from csearch.core.index.embedder import FakeEmbedder, LocalEmbedder
from csearch.core.index.lexical import search_bm25
from csearch.core.index.store import IndexStore


def measure(repo, bundle=None):
    config = RepoConfig(repo_root=repo)
    if bundle is None:
        path = repo / "adjacent.js"
        source = "".join(f'function f{i}(){{return "token{i}";}}' for i in range(35))
        path.write_text(source + 'function undock(){return "sextant";}', encoding="utf-8")
        model = LocalEmbedder()
        probes = ["sextant"]
    else:
        path = repo / bundle.name
        shutil.copyfile(bundle, path)
        model = FakeEmbedder(dims=384)
        probes = ["hydration", "teleport", "computed"]

    start = time.perf_counter()
    stats = index_repository(config, model)
    seconds = time.perf_counter() - start
    size = config.db_path.stat().st_size
    if index_repository(config, model).chunks_embedded:
        raise RuntimeError("Unchanged index embedded chunks again")
    with IndexStore(config.db_path) as store:
        hits = {word: len(search_bm25(store, word, limit=stats.chunks_embedded)) for word in probes}
    chunks = chunk_file(path)
    result = dict(model=model.model_id, seconds=seconds, db_bytes=size, source_bytes=path.stat().st_size,
                  text_bytes=sum(len(c.text.encode()) for c in chunks), chunks=len(chunks), matches=hits)
    if bundle is None:
        results = query_repository(config, model, probes[0]).results
        result["top_five"] = [r.symbol for r in results]
    return result


if __name__ == "__main__":
    work = Path(__file__).resolve().parents[2] / ".work/js"
    work.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work) as folder:
        print(json.dumps(measure(Path(folder), Path(sys.argv[1]) if sys.argv[1:] else None)))
