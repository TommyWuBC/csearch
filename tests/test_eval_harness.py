from __future__ import annotations

import importlib.util
import shutil
import sys
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location("eval_run_eval", Path("evals/run_eval.py"))
assert _SPEC is not None
assert _SPEC.loader is not None
run_eval = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = run_eval
_SPEC.loader.exec_module(run_eval)


def test_eval_query_suites_load_starter_labels() -> None:
    suites = run_eval.load_suites(Path("evals/queries"))

    assert [suite.name for suite in suites] == ["starter_shop"]
    assert len(suites[0].queries) >= 10
    assert any("vocab_gap" in query.tags for query in suites[0].queries)
    assert suites[0].queries[0].expected[0].file.endswith(".py")


def test_run_eval_writes_report_with_metrics_and_g1(tmp_path: Path) -> None:
    report_path = tmp_path / "REPORT.md"

    run_eval.run_evaluation(Path("evals/queries"), report_path)

    report = report_path.read_text(encoding="utf-8")
    assert "## Metrics" in report
    assert "| ripgrep |" in report
    assert "| lexical |" in report
    assert "| dense |" in report
    assert "| hybrid |" in report
    assert "## Gate G1" in report
    assert "G1 Verdict: **INELIGIBLE**" in report
    assert "Quality criteria result:" in report
    assert "Reason: eligibility requirements unmet" in report


@pytest.mark.skipif(shutil.which("rg") is None, reason="ripgrep not installed")
def test_ripgrep_baseline_ranks_lines_by_distinct_query_words(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text("cart = 1\ncheckout cart total\nnothing here\n")
    (tmp_path / "b.py").write_text("the checkout\n")

    ranked = run_eval._run_ripgrep(tmp_path, ["a.py", "b.py"], "where is the checkout cart")

    assert [(span.file, span.start_line) for span in ranked] == [
        ("a.py", 2),
        ("a.py", 1),
        ("b.py", 1),
    ]


def test_report_renders_generated_m2_performance_evidence() -> None:
    lines = run_eval._performance_lines(
        {
            "passed": True,
            "repo": "example",
            "revision": "abc123",
            "source_lines": 50_000,
            "source_files": 500,
            "chunks": 1_000,
            "embedding_model": "local-model",
            "index_seconds": 120.0,
            "index_limit_seconds": 900.0,
            "warm_query_ms_p50": 40.0,
            "query_limit_ms": 500.0,
            "machine": "test-machine",
            "measured_at": "2026-07-29T00:00:00+00:00",
        }
    )

    assert lines[0] == "M2 performance verdict: **PASS**"
    assert any("50,000 lines" in line for line in lines)
    assert any("40.000ms" in line for line in lines)
