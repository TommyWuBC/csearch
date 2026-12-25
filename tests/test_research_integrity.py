import importlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest


@pytest.fixture
def fusion_audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "experiments/2026-12-lookup"))
    return importlib.import_module("fusion_audit")


def test_alternation_keeps_first_and_skips_duplicates(fusion_audit):
    first, second = [2, 3, 5, 6, 7], [2, 1, 4, 3]
    assert list(fusion_audit.interleave(first, second)) == [2, 1, 3, 4, 5, 6, 7]
    assert list(fusion_audit.interleave(first, [])) == first


def test_bounded_ranking_distinguishes_code_and_demotes_test_files(fusion_audit):
    rows = [
        dict(id=1, file="tests/test_user.py", vector=1),
        dict(id=2, file="user.py", vector=2),
        dict(id=3, file="user.py", vector=40, lexical=40),
    ]
    orders = fusion_audit.orders("where do we validate input", rows)
    assert orders["shipped"] == orders["balanced"] == [3, 2, 1]
    assert orders["bounded"] == [2, 3, 1]
    for query in ("input", "find check_user", "location of a.js", "parse HTTP"):
        assert fusion_audit.orders(query, rows)["bounded"] == orders["shipped"]


def test_pool_limits_depth_before_deduplication(fusion_audit):
    chunk = dict(file="user.py", symbol="validate", kind="function")
    rows = [dict(chunk, kind="module")] + [chunk] * (fusion_audit.SEARCH_DEPTH - 1)
    assert fusion_audit.pool([*rows, dict(chunk, symbol="other")]) == [chunk]


@pytest.fixture
def captured(fusion_audit, monkeypatch):
    monkeypatch.setattr(fusion_audit, "TOP_K_PER_LEG", 6)
    monkeypatch.setattr(fusion_audit, "SEARCH_DEPTH", 7)
    rows = [
        dict(id=i, file="main.py" if i in (1, 2, 6) else f"{i}.py",
             symbol="target" if i != 2 else "other", kind="function", start_line=i, end_line=i,
             **({"vector": i} if i <= 6 else {"lexical": i - 6}))
        for i in range(1, 13)
    ]
    deep = [dict(c) for c in rows]
    deep[5]["lexical"] = 7
    deep.append(dict(rows[0], id=13, vector=7, start_line=13, end_line=13))
    return {"id": "x", "repo": "fixture", "text": "find target()", "split": "lfresh",
            "gold": [dict(file="main.py", start_line=6, end_line=6)], "6": rows, "7": deep}


def test_evidence_restores_missing_rank_and_counts_only_earlier_siblings(fusion_audit, captured):
    row = fusion_audit.evidence(captured)
    assert row["group"] == "lower" and row["rank"] == 11
    assert row["restored"] == 1 and row["shared_deep"] and not row["shared"]
    assert row["file_top"] == row["file_before"] == 2
    assert row["symbol_top"] == row["symbol_before"] == 1
    assert row["symbol_cap"] is None and row["file_cap"] is None
    captured["gold"][0].update(start_line=13, end_line=13)
    missing = fusion_audit.evidence(captured)
    assert missing["group"] == "absent" and missing["restored"] is None


def test_different_acceptable_spans_do_not_imply_agreement(fusion_audit, captured):
    captured["gold"].append(dict(file="7.py", start_line=7, end_line=7))
    row = fusion_audit.evidence(captured)
    assert row["group"] == "hit" and row["syntax"] and not row["shared"]
    assert row["vector"] == 6 and row["lexical"] == 1
    assert row["target_vector"] is None and row["target_lexical"] == 1


@pytest.mark.parametrize("path,kind,expected", [
    ("src/index.ts", "function", 1), ("src/__init__.py", "module", 6),
    ("tests/index.js", "function", 6),
])
def test_entry_control_is_scoped(fusion_audit, captured, path, kind, expected):
    captured["gold"] = [dict(file=path, start_line=1, end_line=1)]
    for n in (6, 7):
        rows = [dict(c, lexical=c["vector"]) for c in captured[str(n)] if "vector" in c]
        rows[0].update(file=path, kind=kind)
        captured[str(n)] = rows
    row = fusion_audit.evidence(captured)
    assert row["rank"] == 6 and row["entry"] == expected


def test_evidence_fails_on_prefix_drift_or_partial_data(fusion_audit, captured, monkeypatch, tmp_path):
    captured["7"][0]["symbol"] = "changed"
    with pytest.raises(ValueError, match="prefix"):
        fusion_audit.evidence(captured)
    monkeypatch.setattr(fusion_audit, "OUT", tmp_path)
    with pytest.raises(ValueError, match="148 historical"):
        fusion_audit.evidence_pairs()
    (tmp_path / "pair.json").write_text(json.dumps([captured, captured]))
    with pytest.raises(ValueError, match="mismatched pair"):
        fusion_audit.evidence_pairs()


def test_entry_transfer_tracks_enclosing_hits_and_displaced_answers(fusion_audit, captured):
    rows = [dict(c, lexical=c["vector"]) for c in captured["6"] if "vector" in c]
    rows[0].update(file="pkg/__init__.py", kind="class", start_line=1, end_line=100)
    q = dict(id="test", repo="sample", gold=[dict(file="pkg/__init__.py", start=10, end=15)])
    score = fusion_audit.entry_score(q, rows)
    assert score["exposed"] and score["changed"]
    assert score["shipped"] == (6, "enclosing class")
    assert score["lifted"] == (1, "enclosing class")
    assert score["positions"] == ["–", "–"]
    rows[0]["end_line"] = 12
    assert fusion_audit.entry_score(q, rows)["lifted"] == (1, "partial class")
    rows[0]["end_line"] = 100
    q["gold"].append(dict(file="pkg/__init__.py", start=1, end=100))
    assert fusion_audit.entry_score(q, rows)["lifted"] == (1, "class")
    assert fusion_audit.entry_score(q, rows)["positions"] == [6, 1]
    q["gold"] = [dict(file="main.py", start=6, end=6)]
    displaced = fusion_audit.entry_score(q, rows)
    assert displaced["shipped"][0] == 5 and displaced["lifted"][0] == 6
    with pytest.raises(ValueError, match="incomplete vector"):
        fusion_audit.entry_score(q, rows[:-1])


def test_entry_report_rejects_stale_pairs_and_counts_both_directions(
    fusion_audit, captured, tmp_path, monkeypatch, capsys,
):
    rows = [dict(c, lexical=c["vector"]) for c in captured["6"] if "vector" in c]
    rows[0].update(file="index.ts")
    plan = []
    for name, path, line in (("gain", "index.ts", 1), ("loss", "main.py", 6)):
        forms = [dict(id=name, repo=name, split="ltest", gold=[dict(file=path, start=line, end=line)])]
        plan.append(("small", name == "gain", None, forms))
        (tmp_path / f"{name}.json").write_text(json.dumps(dict(forms=forms, legs=[rows])))
    monkeypatch.setattr(fusion_audit, "entry_plan", lambda _: plan)
    monkeypatch.setattr(fusion_audit, "ENTRY", tmp_path)
    fusion_audit.entry_report(None)
    assert "| small | ltest | 2 | 2 | 2 | 2 | 5 | 1 → 1 | 1 | 1 | 1 | 1 |" in capsys.readouterr().out
    forms[0]["repo"] = "stale"
    with pytest.raises(ValueError, match="stale capture"):
        fusion_audit.entry_report(None)


def test_entry_plan_rejects_overlap_and_mismatched_context(fusion_audit, tmp_path, monkeypatch):
    discovery = [dict(message=dict(repo=f"Old/{i}")) for i in range(73)]
    monkeypatch.setattr(fusion_audit, "evidence_pairs", lambda: discovery)
    bench = tmp_path / "bench"
    bench.mkdir()
    titles = [dict(id=str(i), repo="OLD/0", split="ldev" if i < 88 else "ltest",
                   gold=[dict(file="main.py")], commit="a", query="sample") for i in range(177)]
    msg = dict(titles[0], id="0~c", split="ldevc", commit="b")
    (bench / "lookup_ctx.jsonl").write_text(json.dumps(msg))
    (bench / "lookup.jsonl").write_text("\n".join(map(json.dumps, titles)))
    with pytest.raises(ValueError, match="ineligible"):
        fusion_audit.entry_plan(tmp_path)
    discovery[0]["message"]["repo"] = "Other/0"
    with pytest.raises(ValueError, match="mismatched pair"):
        fusion_audit.entry_plan(tmp_path)


@pytest.fixture
def lookup_rerank(research):
    path = Path(__file__).parents[1] / "experiments/2026-12-lookup/rerank.py"
    spec = importlib.util.spec_from_file_location("lookup_rerank", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_lookup_reranker_preserves_answer_suffix_and_limits_logits(lookup_rerank):
    import torch
    from transformers import BatchEncoding

    class Tokenizer:
        def encode(self, text, **kwargs):
            return [ord(c) for c in text]

        def __call__(self, texts, **kwargs):
            return {"input_ids": [self.encode(t)[:kwargs["max_length"]] for t in texts]}

        def pad(self, enc, **kwargs):
            rows = enc["input_ids"]
            size = max(map(len, rows))
            ids = torch.tensor([[0] * (size - len(r)) + r for r in rows])
            return BatchEncoding({"input_ids": ids, "attention_mask": ids != 0})

    def model(input_ids, attention_mask, **kwargs):
        assert kwargs == {"logits_to_keep": 1, "use_cache": False}
        assert input_ids.shape == (2, lookup_rerank.MAX_LENGTH)
        suffix = rr.tok.encode(lookup_rerank.SUFFIX)
        for row in input_ids.tolist():
            assert row[-len(suffix):] == suffix
        assert attention_mask[1, 0] == 0 and attention_mask[:, -1].all()
        return SimpleNamespace(logits=torch.tensor([[[0., 2.]], [[2., 0.]]]))

    rr = object.__new__(lookup_rerank.Reranker)
    rr.tok, rr.dev, rr.no, rr.yes, rr.model = Tokenizer(), "cpu", 0, 1, model
    assert rr.scores("question", ["code " * 1000, "short"]) == pytest.approx([0.880797, 0.119203])


def test_last_position_qwen_logits_match_full_forward():
    import torch
    from transformers import Qwen3Config, Qwen3ForCausalLM

    # A tiny real architecture, initialized locally: verifies the optimization without model downloads.
    cfg = Qwen3Config(vocab_size=32, hidden_size=16, intermediate_size=32, num_hidden_layers=1,
                      num_attention_heads=2, num_key_value_heads=1, head_dim=8)
    model = Qwen3ForCausalLM(cfg).eval()
    ids = torch.tensor([[1, 2, 3, 4]])
    with torch.no_grad():
        full = model(ids, use_cache=True)
        last = model(ids, logits_to_keep=1, use_cache=False)
    torch.testing.assert_close(last.logits[:, 0], full.logits[:, -1])
    assert last.past_key_values is None and last.logits.shape == (1, 1, 32)


def test_lookup_focused_rendering_exposes_late_matching_code_within_budget(lookup_rerank):
    text = "file.py :: handler\ndef handler(request):\n" + "    unrelated()\n" * 90 + "    validate_checkout(cart)"
    assert "validate_checkout" not in lookup_rerank.doc_of(text)
    focused = lookup_rerank.doc_of(text, {"checkout": 2.0}, "handler")
    assert focused.startswith("file.py :: handler\ndef handler(request):")
    assert "validate_checkout" in focused and "..." in focused and len(focused) <= 3000
    assert lookup_rerank.doc_of("x" * 10_000, {"x": 1.0}) == "x" * 3000


def test_agent_citation_prefers_method_over_short_split_class(research):
    u = SimpleNamespace(file=["f.py"] * 3, name=["Trainer", "Trainer.train", "Trainer"],
                        kind=["class", "method", "class"], start=[100, 90, 1], end=[110, 200, 50])
    assert research.agent.locate(u, [0, 1, 2], [("f.py", 105), ("f.py", 95)]) == [1]
    assert research.agent.locate(u, [0, 1, 2], [("f.py", 5)]) == [2]


def test_pool_inspection_reads_full_snapshot_across_split_class_fragments(research, monkeypatch, capsys):
    path = Path(__file__).parents[1] / "experiments/2026-12-lookup/pool.py"
    spec = importlib.util.spec_from_file_location("lookup_pool", path)
    pool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pool)
    q = {"id": "q", "repo": "a/b", "commit": "old", "query": "where?"}
    units = SimpleNamespace(file=["f.py"] * 3, name=["C"] * 3, kind=["class"] * 3,
                            start=[2, 25, 90], end=[20, 42, 99], rows=lambda _: np.array([0, 1]))
    monkeypatch.setattr(pool, "queries", lambda _: [q])
    monkeypatch.setattr(pool.Units, "load", lambda _: units)
    monkeypatch.setattr(pool, "answer_text", lambda q, limit: "complete answer" if limit is None else "short")
    calls = []
    monkeypatch.setattr(pool, "git", lambda *args: calls.append(args) or
                        "\n".join(f"line {i}" for i in range(1, 101)).encode())
    pool.inspect_candidate("ldev", "q", "f.py:C")
    out = capsys.readouterr().out
    assert calls == [("a/b", "show", "old:f.py")]
    assert "complete answer" in out and "2: line 2\n" in out and "42: line 42\n" in out
    assert "INDEXED SPANS: L2-20, L25-42" in out and "distinct same-name definitions" in out
    assert "1: line 1\n" not in out and "43: line 43\n" not in out and "90: line 90\n" not in out
    with pytest.raises(SystemExit, match="Candidate not found"):
        pool.inspect_candidate("ldev", "q", "f.py:missing")
    with pytest.raises(SystemExit, match="Unknown question"):
        pool.inspect_candidate("ldev", "missing", "f.py:C")


def test_lookup_reranker_resumes_and_invalidates_changed_inputs(lookup_rerank, monkeypatch, tmp_path):
    m = lookup_rerank
    (tmp_path / "runs").mkdir()
    monkeypatch.setattr(m, "CACHE", tmp_path)
    monkeypatch.setattr(m, "WORK", tmp_path)
    units = SimpleNamespace(file=["f.py"], name=["f"], start=[1], texts=["f\ncode"], key=[0])
    qs = [{"id": i, "query": i, "repo": "a/b", "commit": "rev", "set": "lookup", "tags": [],
           "gold": [{"file": "f.py", "name": "f"}]} for i in ("a", "b")]
    monkeypatch.setattr(m, "queries", lambda _: qs)
    monkeypatch.setattr(m, "rank", lambda *a, **kw: [0])
    loads, calls = [], []
    monkeypatch.setattr(m, "Repo", lambda name: loads.append(name) or SimpleNamespace(u=units))

    class Scorer:
        revision = "pinned"

        def __init__(self, name):
            pass

        def scores(self, query, docs):
            calls.append(query)
            if query == "b" and calls.count("b") == 1:
                raise RuntimeError("interrupted")
            return [0.8]

    monkeypatch.setattr(m, "Reranker", Scorer)
    monkeypatch.setattr(sys, "argv", ["rerank.py", "ldev"])
    with pytest.raises(RuntimeError, match="interrupted"):
        m.main()
    assert not list((tmp_path / "runs").iterdir())  # Never publish a partial evaluation as complete.
    m.main()
    assert calls == ["a", "b", "b"] and loads == ["a/b", "a/b"]
    qs[0]["query"] = "changed"
    m.main()
    assert calls == ["a", "b", "b", "changed"]
    rows = json.loads(next((tmp_path / "runs").iterdir()).read_text())
    assert len(rows) == 2 and all(r["rank"] == 1 and r["frank"] == 1 for r in rows)


@pytest.fixture
def research(monkeypatch):
    directory = Path(__file__).parents[1] / "experiments/2026-11-research"
    monkeypatch.syspath_prepend(str(directory))
    names = ("lib", "index", "run", "pick", "finalists", "agent", "compare", "confirm_holdout")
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


def test_focus_excerpts_are_identical_across_hash_seeds():
    # Same cause as above, in pick.excerpt's per-line sums: reruns re-asked ~1/4 of hold3's focused picks.
    import os
    import subprocess

    code = ("import random\nfrom pick import excerpt\nrandom.seed(0)\nws = [f'w{k}' for k in range(40)]\n"
            "weight = {w: random.choice([0.1, 0.2, 0.3, 0.7]) for w in ws}\n"
            "rows = [' '.join(random.sample(ws, 6)) for _ in range(300)]\n"
            "print(excerpt('\\n'.join(rows), 10, weight, 'f'))")
    directory = Path(__file__).parents[1] / "experiments/2026-11-research"
    outs = {subprocess.run([sys.executable, "-c", code], cwd=directory, capture_output=True, text=True, check=True,
                           env={**os.environ, "PYTHONHASHSEED": str(seed)}).stdout for seed in range(8)}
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
    monkeypatch.setattr(research.lib.subprocess, "run", lambda *a, **kw: SimpleNamespace(
        returncode=code, stderr="failure", stdout=json.dumps({"result": json.dumps({"best": best})})
    ))
    with pytest.raises((RuntimeError, ValueError)):
        research.pick.ask("question", 5, "haiku")


def test_pick_reads_the_last_answer_after_reasoning_with_braces(research, monkeypatch):
    reply = 'The fix is in `parse() { ... }`, not {"best": [9]}.\n{"best": [4, 3, 2, 1, 0]}'
    monkeypatch.setattr(research.lib.subprocess, "run", lambda *a, **kw: SimpleNamespace(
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
    monkeypatch.setattr(research.lib.subprocess, "run", lambda *a, **kw: SimpleNamespace(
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


def test_pick_retry_counts_cost_and_time_of_the_failed_attempt(research, monkeypatch):
    replies = iter([{"result": '{"best": [0, 0, 1, 2, 3]}', "total_cost_usd": 0.004},
                    {"result": '{"best": [4, 3, 2, 1, 0]}', "total_cost_usd": 0.005}])
    monkeypatch.setattr(research.lib.subprocess, "run", lambda *a, **kw: SimpleNamespace(
        returncode=0, stderr="", stdout=json.dumps(next(replies))))
    got = research.pick.ask("question", 5, "haiku")
    assert got["ids"] == [4, 3, 2, 1, 0] and got["attempts"] == 2
    assert got["cost_usd"] == pytest.approx(0.009)


def test_lean_call_drops_user_settings_and_default_system_prompt(research, monkeypatch):
    seen = []
    monkeypatch.setattr(research.lib.subprocess, "run", lambda cmd, **kw: seen.append(cmd) or SimpleNamespace(
        returncode=0, stderr="", stdout=json.dumps({"result": "ok"})))
    research.lib.claude("q", "haiku", lean=True)
    research.lib.claude("q", "haiku")
    lean, default = seen
    assert lean[lean.index("--setting-sources") + 1] == "" and "--system-prompt" in lean
    assert "--strict-mcp-config" in lean and "--system-prompt" not in default


def test_focus_excerpt_keeps_signature_and_matching_lines_within_budget(research):
    rows = ["def handler(request):", '    """Entry point."""'] + [f"    step_{i}()" for i in range(30)]
    rows[25] = "    validate_checkout_total(cart)"
    text = "\n".join(rows)
    assert research.pick.excerpt(text, 10) == "\n".join(rows[:10])  # default unchanged: old caches stay valid
    got = research.pick.excerpt(text, 6, {"checkout": 3.0, "valid": 2.0}).splitlines()
    shown = [r for r in got if r != "    ..."]
    assert shown[:2] == rows[:2] and rows[25] in shown and len(shown) == 6
    assert got.count("    ...") == 2  # the skipped middle and the skipped end
    assert research.pick.excerpt("a\nb", 6, {"x": 1.0}) == "a\nb"
    doc_first = ["A docstring copied before the code.", "More text.", "class Cart(Base):"] + rows[2:]
    got = research.pick.excerpt("\n".join(doc_first), 6, {"checkout": 3.0}, "Cart").splitlines()
    assert "class Cart(Base):" in got and rows[25] in got


def test_focus_weights_use_only_the_queried_snapshot(research):
    bm = research.index.BM25(["alpha beta", "alpha", "gamma"] + ["beta"] * 20)  # later snapshots full of "beta"
    repo = SimpleNamespace(bm25=lambda with_desc: bm)
    w = research.pick.focus_weights(repo, "alpha beta delta", np.array([0, 1, 2, 1]))
    assert set(w) == {"alpha", "beta"}  # delta is unknown; beta must not look common because of other snapshots
    assert w["beta"] > w["alpha"] > 0


def test_finalists_reorder_only_the_base_top5_and_reject_a_stale_base(research, monkeypatch, tmp_path):
    finalists = importlib.import_module("finalists")
    names = [f"f{i}" for i in range(7)]
    units = SimpleNamespace(file=["a.py"] * 7, name=names, start=list(range(7)), key=list(range(7)),
                            texts=[f"{n}\ndef {n}(): pass" for n in names])
    q = {"id": "a", "repo": "example/repo", "query": "question", "commit": "base", "set": "fresh", "tags": [],
         "gold": [{"file": "a.py", "name": "f6"}]}
    spec = "fuse=bm25"
    for module in (finalists, research.run):
        monkeypatch.setattr(module, "CACHE", tmp_path)
        monkeypatch.setattr(module, "queries", lambda *a: [q])
        monkeypatch.setattr(module, "Repo", lambda *a: SimpleNamespace(u=units))
        monkeypatch.setattr(module, "rank", lambda *a, **kw: list(range(7)))
    monkeypatch.setattr(research.run, "RUNS", tmp_path)
    fingerprint = research.run.candidate_fingerprint(units, q, list(range(7)))
    base = {"a": {"spec": spec, "n": 7, "candidates": fingerprint, "best": [["a.py", n] for n in names[2:7]]}}
    (tmp_path / "pick.base.json").write_text(json.dumps(base))
    monkeypatch.setattr(finalists, "ask", lambda prompt, n, *a: {"ids": [4, 3, 2, 1, 0]})
    monkeypatch.setattr(sys, "argv", ["finalists.py", "fin", "dev", spec, "base=base", "workers=1"])
    finalists.main()
    assert json.loads((tmp_path / "pick.fin.json").read_text())["a"]["best"] == [["a.py", n] for n in names[6:1:-1]]
    ranked = [r["top"] for r in research.run.evaluate("dev", f"{spec} pick=fin")]
    assert ranked == [[f"a.py:{n}" for n in names[6:1:-1]]]
    base["a"]["candidates"] = "old"
    (tmp_path / "pick.base.json").write_text(json.dumps(base))
    with pytest.raises(ValueError, match="Stale base pick"):
        finalists.main()


def test_agent_failure_checkpoints_success_without_reporting_a_partial_score(research, monkeypatch, tmp_path, capsys):
    agent = research.agent
    qs = [{"id": "a", "set": "hold"}, {"id": "b", "set": "hold"}]
    monkeypatch.setattr(agent, "CACHE", tmp_path)
    monkeypatch.setattr(agent, "sample", lambda *a: qs)
    monkeypatch.setattr(agent, "rank_of", lambda *a: 1)
    monkeypatch.setattr(sys, "argv", ["agent.py", "split=hold", "workers=1"])
    calls = []

    def ask(q, *args):
        calls.append(q["id"])
        if q["id"] == "b":
            raise RuntimeError("quota")
        return {"locs": [["file.py", 1]], "wall": 1, "cost": 0.01}

    monkeypatch.setattr(agent, "ask", ask)
    with pytest.raises(SystemExit, match="1/2 missing"):
        agent.main()
    assert "acc@" not in capsys.readouterr().out
    assert set(json.loads((tmp_path / "agent.sonnet.json").read_text())) == {"a"}
    monkeypatch.setattr(agent, "ask", lambda q, *a: calls.append(q["id"]) or {
        "locs": [["file.py", 1]], "wall": 1, "cost": 0.01})
    agent.main()
    assert calls == ["a", "b", "b"]
    assert set(json.loads((tmp_path / "agent.sonnet.json").read_text())) == {"a", "b"}


def test_comparison_refuses_missing_questions(research, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["compare.py", "hold", "base", "new"])
    row = {"rank": 1}
    monkeypatch.setattr(research.compare, "load", lambda spec, split: {"a": row, "b": row} if spec == "base" else {"a": row})
    with pytest.raises(ValueError, match="identical nonempty"):
        research.compare.main()


def test_holdout_report_rejects_missing_and_duplicate_rows(research):
    complete = research.confirm_holdout.complete_rows
    assert set(complete([{"id": "a"}, {"id": "b"}], {"a", "b"})) == {"a", "b"}
    for rows in ([{"id": "a"}], [{"id": "a"}, {"id": "a"}], [{"id": "a"}, {"id": "c"}]):
        with pytest.raises(ValueError, match="Incomplete or duplicate"):
            complete(rows, {"a", "b"})


def test_holdout_coordinator_stops_and_records_failure(research, monkeypatch, tmp_path):
    import subprocess

    module = research.confirm_holdout
    monkeypatch.setattr(module, "STATE", tmp_path / "state")
    monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(module, "validate_inputs", lambda: [])
    monkeypatch.setattr(sys, "argv", ["confirm_holdout.py"])
    monkeypatch.setattr(module, "stages", lambda: iter([
        ("first", "one.py", []), ("failed", "two.py", []), ("never", "three.py", [])]))
    calls = []

    def execute(argv, **kwargs):
        calls.append(Path(argv[1]).name)
        if argv[1].endswith("two.py"):
            raise subprocess.CalledProcessError(1, argv)

    monkeypatch.setattr(module.subprocess, "run", execute)
    monkeypatch.setattr(module, "report", lambda: pytest.fail("Must not publish an incomplete report"))
    with pytest.raises(subprocess.CalledProcessError):
        module.main()
    state = json.loads((tmp_path / "state/state.json").read_text())
    assert state["status"] == "failed" and state["completed"] == ["first"]
    assert state["stage"] == "failed" and calls == ["one.py", "two.py"]


def test_holdout_report_counts_all_model_stages(research, monkeypatch, tmp_path):
    module = research.confirm_holdout
    qs = [{"id": str(i)} for i in range(303)]
    monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(module, "WORK", tmp_path)
    monkeypatch.setattr(module, "CACHE", tmp_path)
    monkeypatch.setattr(module, "validate_inputs", lambda: qs)
    monkeypatch.setattr(module, "sample", lambda *a: qs[:60])
    monkeypatch.setattr(module, "rank_of", lambda *a: 1)
    (tmp_path / "runs").mkdir()
    rows = [{"id": q["id"], "rank": 1, "all5": True, "top": ["a:f", "a:g"]} for q in qs]
    for spec, parts in module.CONFIGS.values():
        safe = module.re.sub(r"[^\w=+.-]+", "_", spec)
        (tmp_path / "runs" / f"{safe}.hold.json").write_text(json.dumps(rows))
        for part in parts:
            (tmp_path / f"{part}.json").write_text(json.dumps({
                q["id"]: {"cost_usd": 0.002, "wall_s": 2} for q in qs}))
    (tmp_path / "agent.sonnet.json").write_text(json.dumps({
        q["id"]: {"cost": 0.1, "wall": 12, "locs": [["a", 1]]} for q in qs[:60]}))
    module.report()
    text = (tmp_path / "HOLDOUT.md").read_text()
    assert "| H4 + Haiku finalist | 303 |" in text
    assert "$0.00600 | 6.00s |" in text
    assert "| Sonnet agent | 100.0% | 100.0% | $0.10000 | 12.00s |" in text


def test_agent_citations_map_to_innermost_unit_and_outside_picks_are_placed(research):
    # rows: 0 module, 1 class (1-50), 2 method inside it (10-20), 3 another file's function
    u = SimpleNamespace(kind=["module", "class", "method", "function"], file=["a.py", "a.py", "a.py", "pkg/b.py"],
                        name=["<module>", "C", "C.m", "f"], start=[1, 1, 10, 5], end=[99, 50, 20, 9])
    rows = [0, 1, 2, 3]
    assert research.agent.locate(u, rows, [("a.py", 12), ("b.py", 6), ("a.py", 15), ("a.py", 70)]) == [2, 3]
    ranked = [1, 3]  # the pool lacks C.m
    assert research.run.apply_pick(u, ranked, [["a.py", "C.m"], ["a.py", "C"]]) == [1, 3]
    assert research.run.apply_pick(u, ranked, [["a.py", "C.m"], ["a.py", "C"]], np.array(rows)) == [2, 1, 3]
