"""Research runs must not turn quota failures into scored search results."""

import importlib.util
import json
import time
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def reranker(monkeypatch):
    directory = Path(__file__).parents[1] / "experiments/2026-11-accuracy"
    monkeypatch.syspath_prepend(str(directory))
    spec = importlib.util.spec_from_file_location("accuracy_rerank", directory / "llm_rerank.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    "returncode,envelope",
    [
        (1, {"result": "usage limit reached"}),
        (0, {"is_error": True, "result": '{"best": [1, 2, 3, 4, 5]}'}),
        (0, {"result": "usage limit reached"}),
        (0, {"result": '{"best": [1, 1, 2, 3, 4]}'}),
        (0, {"result": '{"best": [1, 2, 3, 4, 99]}'}),
        (0, {"result": '{"best": [1, 2]}'}),
    ],
)
def test_rejects_failed_or_invalid_rankings(reranker, monkeypatch, returncode, envelope):
    monkeypatch.setattr(
        reranker.subprocess, "run",
        lambda *a, **kw: SimpleNamespace(
            returncode=returncode, stdout=json.dumps(envelope), stderr=""
        ),
    )
    with pytest.raises(RuntimeError, match="no result cached"):
        reranker.pick("question", [1, 2, 3, 4, 5], "haiku")


def test_valid_ranking_records_usage(reranker, monkeypatch):
    monkeypatch.setattr(
        reranker.subprocess, "run",
        lambda *a, **kw: SimpleNamespace(
            returncode=0, stderr="",
            stdout=json.dumps({"result": '{"best": [5, 4, 3, 2, 1]}', "total_cost_usd": 0.02}),
        ),
    )
    result = reranker.pick("question", [1, 2, 3, 4, 5], "haiku")
    assert result["best"] == [5, 4, 3, 2, 1]
    assert result["cost_usd"] == 0.02
    assert result["wall_seconds"] >= 0


def test_checkpoint_resume_and_configuration_change(reranker, monkeypatch, tmp_path):
    monkeypatch.setattr(reranker, "CACHE", tmp_path)
    monkeypatch.setattr(reranker.sys, "argv", [
        "llm_rerank.py", "haiku", "5", "heldout", "model=fake tpl=doc", "heldout-test"
    ])
    queries = [SimpleNamespace(id=q, query=q) for q in ("first", "second")]
    suite = SimpleNamespace(name="fixture", repo_path=tmp_path, queries=queries)
    monkeypatch.setattr(reranker, "suites", lambda *a: [suite])
    chunks = [{"file": "a.py", "start": 1, "name": "f", "text": "pass"}] * 5
    monkeypatch.setattr(reranker, "Repo", lambda p: SimpleNamespace(name="fixture", chunks=chunks))
    monkeypatch.setattr(reranker.np, "load", lambda p: [0, 0])
    monkeypatch.setattr(reranker, "stage1", lambda *a: [(i, 1) for i in range(5)])

    def interrupted(prompt, ids, model):
        if '"second"' in prompt:
            raise RuntimeError("quota")
        time.sleep(0.02)  # This successful in-flight call finishes after the other call fails.
        return {"best": ids, "wall_seconds": 1, "cost_usd": 0.01}

    monkeypatch.setattr(reranker, "pick", interrupted)
    with pytest.raises(RuntimeError, match="quota"):
        reranker.main()
    output = tmp_path / "rr.heldout-test.json"
    assert set(json.loads(output.read_text())) == {"first"}

    calls = []

    def resumed(prompt, ids, model):
        calls.append(prompt)
        return {"best": ids, "wall_seconds": 1, "cost_usd": 0.01}

    monkeypatch.setattr(reranker, "pick", resumed)
    reranker.main()
    assert len(calls) == 1 and '"second"' in calls[0]
    assert set(json.loads(output.read_text())) == {"first", "second"}
    reranker.sys.argv[4] = "model=fake tpl=doc prior=1"
    reranker.main()
    assert len(calls) == 3  # Same query IDs with changed retrieval settings must be reranked.


def test_report_keeps_top_five_and_gap_denominators_separate(reranker):
    path = Path(reranker.__file__).with_name("report.py")
    spec = importlib.util.spec_from_file_location("accuracy_report", path)
    report = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(report)
    result = report.metrics([
        {"rank": 1, "frank": 1, "gap": False},
        {"rank": 6, "frank": 2, "gap": True},
        {"rank": None, "frank": None, "gap": True},
    ])
    assert result["r5"] == pytest.approx(1 / 3)
    assert result["r30"] == result["file5"] == pytest.approx(2 / 3)
    assert result["gap5"] == 0 and result["ngap"] == 2
