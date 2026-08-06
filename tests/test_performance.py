import importlib.util
import json
import sys
from pathlib import Path

from csearch.core.index.embedder import FakeEmbedder

_SPEC = importlib.util.spec_from_file_location(
    "eval_run_performance",
    Path("evals/run_performance.py"),
)
assert _SPEC is not None
assert _SPEC.loader is not None
run_performance = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = run_performance
_SPEC.loader.exec_module(run_performance)


def test_performance_harness_measures_and_writes_generated_result(tmp_path) -> None:
    repo = tmp_path / "benchmark"
    repo.mkdir()
    source = "\n\n".join(
        f"def operation_{index}():\n    return {index}" for index in range(20)
    )
    (repo / "operations.py").write_text(source, encoding="utf-8")

    result = run_performance.measure_performance(
        repo,
        FakeEmbedder(dims=8),
        "operation 10",
        min_lines=20,
        index_limit_seconds=30,
        query_limit_ms=1_000,
        query_iterations=3,
    )
    output = run_performance.write_result(result, tmp_path / "performance.json")
    payload = json.loads(output.read_text(encoding="utf-8"))

    assert result.passed is True
    assert result.source_lines >= 20
    assert result.chunks > 0
    assert payload["warm_query_ms_p50"] >= 0
