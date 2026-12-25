"""Check complete JSON and wall time of fresh CLI processes against a warmed reference.

Run from the root with the labeled repos and pinned model cached. Optionally pass an
older checkout's src directory to measure both versions on exactly the same index.
    HF_HUB_OFFLINE=1 uv run python experiments/2026-12-lookup/cold_query.py [../old/src]
"""
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from csearch.core.config import RepoConfig
from csearch.core.engine import index_repository, query_repository
from csearch.core.index.embedder import LocalEmbedder, embed_query

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "evals"))
from run_eval import load_suites  # noqa: E402


def measure(repo, query, expected, src):
    cli = Path(sys.executable).with_name("csearch")
    cmd = [str(cli), "query", query, "--repo", str(repo), "--json"]
    if sys.platform == "darwin":
        cmd = ["/usr/bin/time", "-l", *cmd]
    start = time.perf_counter()
    proc = subprocess.run(cmd, check=True, capture_output=True, text=True,
                          env={**os.environ, "PYTHONPATH": str(src)})
    elapsed = time.perf_counter() - start
    rss = re.search(r"(\d+)\s+maximum resident set size", proc.stderr)
    return dict(seconds=elapsed, equal=json.loads(proc.stdout) == expected,
                peak_mib=int(rss[1])/2**20 if rss else None)


def compare(out, workspace):
    sources = {"current": ROOT / "src"}
    if len(sys.argv) > 1:
        sources["before"] = Path(sys.argv[1]).resolve(strict=True)
        if not (sources["before"] / "csearch/cli/main.py").is_file():
            raise ValueError("Pass the old checkout's src directory")
    reference, cold = LocalEmbedder(), LocalEmbedder()
    reference._load_model()
    rows = []
    for suite in load_suites(ROOT / "evals/labeled_queries"):
        repo = workspace / suite.name
        ignore = shutil.ignore_patterns(".git", ".venv", "__pycache__", ".csearch")
        shutil.copytree(suite.repo_path, repo, ignore=ignore)
        config = RepoConfig(repo_root=repo)
        print(suite.name, index_repository(config, reference), flush=True)
        for q in suite.queries:
            ref = query_repository(config, reference, q.query).model_dump(mode="json")
            a, b = embed_query(reference, q.query), embed_query(cold, q.query)
            if cold._model is not None:
                raise RuntimeError("Acceleration unavailable")
            error = max(abs(x - y) for x, y in zip(a, b, strict=True))
            row = dict(id=q.id, max_error=error)
            # Alternate order to share any filesystem cache and machine-load effects.
            for name in list(sources)[::(-1 if len(rows) % 2 else 1)]:
                row[name] = measure(repo, q.query, ref, sources[name])
            rows.append(row)
            (out / "comparison.json").write_text(json.dumps(rows, indent=2))
        print("checked", len(rows), flush=True)
    print("max vector error", max(r["max_error"] for r in rows))
    for name in sources:
        times = [r[name]["seconds"] for r in rows]
        peaks = [r[name]["peak_mib"] for r in rows if r[name]["peak_mib"]]
        changes = [r["id"] for r in rows if not r[name]["equal"]]
        print(name, "median", statistics.median(times), "p90", statistics.quantiles(times, n=10)[8],
              "median peak MiB", statistics.median(peaks) if peaks else None, "changed JSON", changes)
        if changes:
            raise SystemExit(1)


if __name__ == "__main__":
    output = ROOT / ".work/instant"
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output) as folder:
        compare(output, Path(folder))
