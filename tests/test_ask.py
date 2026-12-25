from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from csearch.ask import AskError, ask_repository, parse_best, vote
from csearch.core.config import RepoConfig
from csearch.core.engine import index_repository
from csearch.core.index.embedder import FakeEmbedder

FIXTURE_REPO = Path(__file__).parent / "fixture_repo"


class FakeCall:
    """Stands in for a started `claude -p` process; replies are queued per model."""

    replies: dict[str, list[str]] = {}
    prompts: list[str] = []
    cost = None

    def __init__(self, model: str) -> None:
        self.model = model

    def ask(self, prompt: str) -> str:
        FakeCall.prompts.append(prompt)
        reply = FakeCall.replies[self.model].pop(0)
        if reply == "FAIL":
            raise AskError("simulated CLI failure")
        return reply

    def close(self) -> None:
        pass


def _indexed(tmp_path: Path) -> tuple[RepoConfig, FakeEmbedder]:
    repo = tmp_path / "repo"
    shutil.copytree(FIXTURE_REPO, repo, ignore=shutil.ignore_patterns("__pycache__", ".csearch"))
    config, embedder = RepoConfig(repo_root=repo), FakeEmbedder()
    index_repository(config, embedder)
    return config, embedder


def test_ask_orders_the_picked_candidates(tmp_path: Path) -> None:
    config, embedder = _indexed(tmp_path)
    FakeCall.prompts = []
    FakeCall.replies = {"claude-haiku-5-5@low": ['reasons\n{"best": [4, 3, 2, 1, 0]}'],
                        "claude-sonnet-5-5@low": ['{"best": [1, 0, 2, 3, 4]}']}

    result = ask_repository(config, embedder, "parse configuration from environment", limit=3, start=FakeCall,
                            agent=None)

    pick_prompt, order_prompt = FakeCall.prompts
    pool_ids = [line.split()[2] for line in pick_prompt.splitlines() if line.startswith("### id=")]
    order_ids = [line.split()[2] for line in order_prompt.splitlines() if line.startswith("### id=")]
    assert order_ids == [pool_ids[i] for i in (4, 3, 2, 1, 0)]
    assert [f"{r.file_path}:{r.start_line}" for r in result.results] == [order_ids[i] for i in (1, 0, 2)]
    assert [r.rank for r in result.results] == [1, 2, 3]
    assert all(r.matched_via[0] == "ai_pick" for r in result.results)
    assert "module" not in {r.kind for r in result.results}


def test_ask_falls_back_to_plain_search_when_claude_fails(tmp_path: Path) -> None:
    config, embedder = _indexed(tmp_path)
    FakeCall.replies = {"claude-haiku-5-5@low": ["FAIL"], "claude-sonnet-5-5@low": []}

    result = ask_repository(config, embedder, "parse configuration from environment", start=FakeCall, agent=None)

    assert len(result.results) == 5
    assert all("ai_pick" not in r.matched_via for r in result.results)


def test_parse_best_rejects_bad_ids() -> None:
    assert parse_best('think {"best": [9]} then {"best": [2, 0, 1, 3, 4]}', 5) == [2, 0, 1, 3, 4]
    for bad in ('{"best": [1, 1, 2, 3, 4]}', '{"best": [0, 1, 2, 3, 9]}', "no json", '{"best": [0, 1]}'):
        with pytest.raises(AskError):
            parse_best(bad, 5)


class FakeAgent:
    def __init__(self, locations: list[tuple[str, int]] | None) -> None:
        self._locations = locations

    def locations(self) -> list[tuple[str, int]]:
        if self._locations is None:
            raise AskError("simulated agent failure")
        return self._locations

    def close(self) -> None:
        pass


def test_ask_merges_the_agents_five_by_vote(tmp_path: Path) -> None:
    config, embedder = _indexed(tmp_path)
    query = "parse configuration from environment"
    FakeCall.replies = {"claude-haiku-5-5@low": ['{"best": [4, 3, 2, 1, 0]}'] * 3,
                        "claude-sonnet-5-5@low": ['{"best": [1, 0, 2, 3, 4]}'] * 3}
    ours = ask_repository(config, embedder, query, start=FakeCall, agent=None).results
    cited = [("./checkout.py", 20), ("config.py", 17), ("missing.py", 3), ("config.py", 18)]

    merged = ask_repository(config, embedder, query, start=FakeCall, agent=lambda root, q: FakeAgent(cited)).results
    failed = ask_repository(config, embedder, query, start=FakeCall, agent=lambda root, q: FakeAgent(None)).results

    theirs = [("checkout.py", "render_receipt"), ("config.py", "parse_configuration_from_environment")]
    expected = vote(theirs, [(r.file_path, r.symbol) for r in ours])
    assert [(r.file_path, r.symbol) for r in merged] == expected  # unknown file and the repeated unit are dropped
    assert [r.rank for r in merged] == list(range(1, len(expected) + 1))
    assert all("ai_agent" in r.matched_via for r in merged if (r.file_path, r.symbol) in theirs)
    assert [(r.file_path, r.symbol) for r in failed] == [(r.file_path, r.symbol) for r in ours]


def test_vote_puts_shared_units_first() -> None:
    assert vote([("a", "1"), ("b", "2"), ("c", "3")], [("c", "3"), ("d", "4")]) == [
        ("c", "3"), ("a", "1"), ("b", "2"), ("d", "4")]
