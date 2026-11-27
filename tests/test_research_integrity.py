import importlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest


@pytest.fixture
def research(monkeypatch):
    directory = Path(__file__).parents[1] / "experiments/2026-11-research"
    monkeypatch.syspath_prepend(str(directory))
    names = ("lib", "index", "run", "pick")
    for name in names:
        monkeypatch.delitem(sys.modules, name, raising=False)
    modules = SimpleNamespace(**{name: importlib.import_module(name) for name in names})
    yield modules
    for name in names:
        sys.modules.pop(name, None)


def test_bm25_future_snapshots_cannot_change_current_scores(research):
    documents = ["alpha beta", "alpha alpha", "gamma"]
    before = research.index.BM25(documents)
    after = research.index.BM25(documents + ["beta " * 1000] * 20)
    expected = before.scores(["alpha", "beta"])
    actual = after.scores(["alpha", "beta"], np.array([0, 1, 2, 1]))
    np.testing.assert_allclose(actual[:3], expected)
    assert not actual[3:].any()
    assert not after.scores(["alpha"], np.array([], dtype=int)).any()


def test_bm25_scores_are_identical_across_hash_seeds():
    # Set iteration order changes with PYTHONHASHSEED; summing in that order made rankings differ per process.
    import os
    import subprocess

    code = ("import numpy as np, hashlib\nfrom index import BM25\n"
            "docs = [' '.join(f'w{(i * 7 + j) % 50}' for j in range(i % 13 + 3)) for i in range(400)]\n"
            "s = BM25(docs).scores([f'w{k}' for k in range(50)])\n"
            "print(hashlib.sha1(s.tobytes()).hexdigest())")
    directory = Path(__file__).parents[1] / "experiments/2026-11-research"
    outs = {subprocess.run([sys.executable, "-c", code], cwd=directory, capture_output=True, text=True, check=True,
                           env={**os.environ, "PYTHONHASHSEED": str(seed)}).stdout for seed in range(6)}
    assert len(outs) == 1


def test_new_descriptions_invalidate_keyword_cache(research, monkeypatch, tmp_path):
    monkeypatch.setattr(research.index, "CACHE", tmp_path)
    descriptions = [""]
    units = SimpleNamespace(repo="test/repo", commits=["base"], texts=["alpha"],
                            descriptions=lambda: descriptions)
    assert research.index.BM25.load(units, True).scores(["galaxy"])[0] == 0
    descriptions[0] = "galaxy"
    assert research.index.BM25.load(units, True).scores(["galaxy"])[0] > 0


def test_incomplete_pick_run_cannot_shrink_denominator(research, monkeypatch, tmp_path):
    monkeypatch.setattr(research.run, "CACHE", tmp_path)
    monkeypatch.setattr(research.run, "queries", lambda *a: [{"id": "a"}, {"id": "b"}])
    (tmp_path / "pick.test.json").write_text(json.dumps({"a": {"best": []}}))
    with pytest.raises(ValueError, match="1/2 missing"):
        research.run.evaluate("dev", "fuse=bm25 pick=test")


def test_stale_pick_candidates_are_rejected(research, monkeypatch, tmp_path):
    query = {"id": "a", "repo": "example/repo", "query": "question", "commit": "base"}
    units = SimpleNamespace(file=["file.py"], name=["fn"], start=[1], texts=["new source"], key=[0])
    monkeypatch.setattr(research.run, "CACHE", tmp_path)
    monkeypatch.setattr(research.run, "queries", lambda *a: [query])
    monkeypatch.setattr(research.run, "Repo", lambda *a: SimpleNamespace(u=units))
    monkeypatch.setattr(research.run, "rank", lambda *a, **kw: [0])
    (tmp_path / "pick.test.json").write_text(json.dumps({
        "a": {"spec": "fuse=bm25", "n": 1, "candidates": "old", "best": [["file.py", "fn"]]}
    }))
    with pytest.raises(ValueError, match="Stale pick candidates"):
        research.run.evaluate("dev", "fuse=bm25 pick=test")
    before = research.run.candidate_fingerprint(units, query, [0])
    units.texts[0] = "changed source"
    assert research.run.candidate_fingerprint(units, query, [0]) != before


@pytest.mark.parametrize("code,best", [(1, [0, 1, 2, 3, 4]), (0, []), (0, [0, 0, 1, 2, 3]),
                                      (0, [0, 1, 2, 3, 9])])
def test_pick_rejects_failed_short_duplicate_or_unknown_answers(research, monkeypatch, code, best):
    monkeypatch.setattr(research.pick.subprocess, "run", lambda *a, **kw: SimpleNamespace(
        returncode=code, stderr="failure", stdout=json.dumps({"result": json.dumps({"best": best})})
    ))
    with pytest.raises((RuntimeError, ValueError)):
        research.pick.ask("question", 5, "haiku")


def test_pick_reads_the_last_answer_after_reasoning_with_braces(research, monkeypatch):
    reply = 'The fix is in `parse() { ... }`, not {"best": [9]}.\n{"best": [4, 3, 2, 1, 0]}'
    monkeypatch.setattr(research.pick.subprocess, "run", lambda *a, **kw: SimpleNamespace(
        returncode=0, stderr="", stdout=json.dumps({"result": reply})))
    assert research.pick.ask("question", 5, "haiku")["ids"] == [4, 3, 2, 1, 0]
    cands = [(0, {"file": "f.py", "start": 1, "name": "fn", "text": "code"})]
    assert research.pick.THINK in research.pick.prompt_for("repo", "q", cands, 10, think=True)
    assert "Output only JSON:" in research.pick.prompt_for("repo", "q", cands, 10)


def test_minified_code_is_bounded_even_when_it_is_one_line(research):
    candidates = [(i, {"file": "file.js", "start": 1, "name": "handler", "text": "x" * 200_000})
                  for i in range(100)]
    prompt = research.pick.prompt_for("repo", "question", candidates, 10)
    assert prompt.count("### id=") == 100
    assert len(prompt) < research.pick.MAX_CODE_CHARS + 10_000


def test_pick_surfaces_quota_reason_instead_of_trailing_metadata(research, monkeypatch):
    monkeypatch.setattr(research.pick.subprocess, "run", lambda *a, **kw: SimpleNamespace(
        returncode=1, stderr="", stdout=json.dumps({"result": "Usage limit; resets 9pm", "metadata": "x" * 300})
    ))
    with pytest.raises(RuntimeError, match="Usage limit; resets 9pm"):
        research.pick.ask("question", 5, "haiku")


def test_pick_failure_checkpoints_success_and_resumes_missing_only(research, monkeypatch, tmp_path):
    units = SimpleNamespace(file=["file.py"], name=["fn"], start=[1], texts=["fn\ncode"], key=[0])
    qs = [{"id": q, "repo": "example/repo", "query": q, "commit": "base"} for q in ("a", "b")]
    monkeypatch.setattr(research.pick, "CACHE", tmp_path)
    monkeypatch.setattr(research.pick, "queries", lambda *a: qs)
    monkeypatch.setattr(research.pick, "Repo", lambda *a: SimpleNamespace(u=units))
    monkeypatch.setattr(research.pick, "rank", lambda *a, **kw: [0])
    monkeypatch.setattr(sys, "argv", ["pick.py", "test", "dev", "fuse=bm25", "n=1", "workers=1"])
    path = tmp_path / "pick.test.json"
    path.write_text(json.dumps({"b": {"fingerprint": "stale", "best": [["old.py", "old"]]}}))
    calls = []

    def ask(prompt, *args):
        qid = "b" if "\nb\n" in prompt else "a"
        calls.append(qid)
        if qid == "b":
            raise RuntimeError("usage limit")
        return {"ids": [0]}

    monkeypatch.setattr(research.pick, "ask", ask)
    with pytest.raises(SystemExit, match="1"):
        research.pick.main()
    assert list(json.loads(path.read_text())) == ["a"]
    assert calls == ["a", "b"]
    monkeypatch.setattr(research.pick, "ask", lambda *a: calls.append("retry") or {"ids": [0]})
    research.pick.main()
    assert calls == ["a", "b", "retry"]
    assert set(json.loads(path.read_text())) == {"a", "b"}
    research.pick.main()
    assert calls == ["a", "b", "retry"]
