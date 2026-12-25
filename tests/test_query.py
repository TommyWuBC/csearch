from __future__ import annotations

import json
import os
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import pytest
from typer.testing import CliRunner

from csearch.cli.main import app
from csearch.core.config import RepoConfig
from csearch.core.engine import index_repository, query_repository
from csearch.core.index.embedder import Embedding, FakeEmbedder
from csearch.core.search.fuse import RankedCandidate, is_confident, path_prior, reciprocal_rank_fuse

FIXTURE_REPO = Path(__file__).parent / "fixture_repo"
RUNNER = CliRunner()


@dataclass(frozen=True, slots=True)
class RiggedEmbedder:
    """Test embedder that makes one target chunk semantically obvious."""

    model_id: str = "rigged-query-embedder"
    dims: int = 2

    def embed_texts(self, texts: Sequence[str]) -> list[Embedding]:
        return [self._embed_one(text) for text in texts]

    def _embed_one(self, text: str) -> Embedding:
        normalized = text.strip()
        target_function = normalized.startswith("def parse_configuration_from_environment")
        target_query = normalized in {
            "parse configuration from environment",
            "runtime knobs",
        }
        if target_function or target_query:
            return (1.0, 0.0)
        return (0.0, 1.0)


def test_rrf_combines_and_normalizes_sources() -> None:
    hits = reciprocal_rank_fuse(
        dense=[
            RankedCandidate(chunk_id=10, rank=1, matched_via="vector"),
            RankedCandidate(chunk_id=20, rank=2, matched_via="vector"),
        ],
        lexical=[
            RankedCandidate(chunk_id=20, rank=1, matched_via="lexical"),
            RankedCandidate(chunk_id=30, rank=2, matched_via="lexical"),
        ],
        limit=3,
    )

    assert hits[0].chunk_id == 20
    assert hits[0].score == 1.0
    assert hits[0].matched_via == ["vector", "lexical"]


@pytest.mark.parametrize("keyword_id,semantic_id", [(21, 9), (9, 21)])
def test_exact_tie_prefers_keyword_evidence_over_insertion_order(keyword_id, semantic_id) -> None:
    dense = [RankedCandidate(semantic_id, 1, "vector"), RankedCandidate(keyword_id, 2, "vector")]
    lexical = [RankedCandidate(keyword_id, 1, "lexical"), RankedCandidate(semantic_id, 2, "lexical")]

    hits = reciprocal_rank_fuse(dense, lexical, limit=2)

    assert [h.chunk_id for h in hits] == [keyword_id, semantic_id]
    assert hits[0].raw_score == hits[1].raw_score
    assert hits[0].score == hits[1].score == 1.0
    assert reciprocal_rank_fuse(dense, lexical, limit=1) == hits[:1]


@pytest.mark.parametrize("dense_id,lexical_id", [(21, 9), (9, 21)])
def test_single_leg_ties_keep_the_previous_order(dense_id, lexical_id) -> None:
    hits = reciprocal_rank_fuse(
        [RankedCandidate(dense_id, 1, "vector")],
        [RankedCandidate(lexical_id, 1, "lexical")],
        limit=2,
    )
    assert [hit.chunk_id for hit in hits] == [9, 21]


@pytest.mark.slow
@pytest.mark.skipif(os.environ.get("CSEARCH_RUN_SLOW") != "1", reason="needs pinned Granite")
def test_real_cli_opens_the_function_before_the_module(tmp_path: Path) -> None:
    repo = _copy_fixture_repo(tmp_path)
    indexed = RUNNER.invoke(app, ["index", "--repo", str(repo)])
    assert indexed.exit_code == 0, indexed.output
    result = RUNNER.invoke(
        app,
        ["query", "parse configuration from environment", "--repo", str(repo), "--json"],
    )
    assert result.exit_code == 0, result.output
    first = json.loads(result.stdout)["results"][0]
    assert first["file_path"] == "config.py"
    assert first["symbol"] == "parse_configuration_from_environment"
    assert first["start_line"] <= 17 <= first["end_line"]


def test_path_prior_demotes_tests_examples_and_reexports() -> None:
    assert path_prior("src/flask/app.py") == 1.0
    assert path_prior("tests/test_app.py") == 0.3
    assert path_prior("src/checkout/form.test.ts") == 0.3
    assert path_prior("examples/tutorial/app.py") == 0.3
    assert path_prior("src/flask/__init__.py") == 0.6
    assert path_prior("src/index.ts") == 0.6
    assert path_prior("src/latest.py") == 1.0  # "test" inside a name is not a test file


def test_rrf_weights_reorder_but_keep_raw_match_strength() -> None:
    dense = [
        RankedCandidate(chunk_id=1, rank=1, matched_via="vector"),
        RankedCandidate(chunk_id=2, rank=2, matched_via="vector"),
    ]
    lexical = [RankedCandidate(chunk_id=1, rank=1, matched_via="lexical")]

    hits = reciprocal_rank_fuse(dense, lexical, limit=2, weights={1: 0.3})

    assert [hit.chunk_id for hit in hits] == [2, 1]
    assert hits[0].score == 1.0
    assert hits[1].raw_score == 2 / 61  # unweighted, so a demoted strong match still counts as confident
    assert is_confident(hits, floor=hits[1].raw_score)


def test_query_repository_returns_schema_result_spanning_target(tmp_path: Path) -> None:
    repo = _copy_fixture_repo(tmp_path)
    config = RepoConfig(repo_root=repo)
    embedder = RiggedEmbedder()
    index_repository(config, embedder)

    result = query_repository(config, embedder, "parse configuration from environment")

    assert result.schema_version == "1.0"
    assert result.no_confident_match is False
    assert result.results[0].file_path == "config.py"
    assert result.results[0].symbol == "parse_configuration_from_environment"
    assert result.results[0].start_line <= 17 <= result.results[0].end_line
    assert result.results[0].related == []
    assert len(result.results[0].snippet.splitlines()) <= 3


def test_vocab_gap_query_uses_vector_leg(tmp_path: Path) -> None:
    repo = _copy_fixture_repo(tmp_path)
    config = RepoConfig(repo_root=repo)
    embedder = RiggedEmbedder()
    index_repository(config, embedder)

    result = query_repository(config, embedder, "runtime knobs", limit=5)

    symbols = [item.symbol for item in result.results]
    assert "parse_configuration_from_environment" in symbols
    target = next(
        item for item in result.results if item.symbol == "parse_configuration_from_environment"
    )
    assert target.matched_via == ["vector"]


def test_mixed_language_repo_indexes_and_queries_typescript(tmp_path: Path) -> None:
    repo = _copy_fixture_repo(tmp_path)
    config = RepoConfig(repo_root=repo)
    embedder = FakeEmbedder(dims=8)
    stats = index_repository(config, embedder)

    result = query_repository(config, embedder, "calculate cart total", limit=5)

    assert stats.files_scanned == 5
    target = next(item for item in result.results if item.symbol == "calculateCartTotal")
    assert target.file_path == "cart.ts"
    assert target.start_line == 6
    assert target.end_line == 8
    assert target.language == "typescript"


def test_cli_query_json_stdout_is_parseable(
    tmp_path: Path,
    monkeypatch,
) -> None:
    repo = _copy_fixture_repo(tmp_path)
    monkeypatch.setattr(
        "csearch.cli.main.create_embedder",
        lambda _spec: RiggedEmbedder(),
    )
    assert RUNNER.invoke(app, ["index", "--repo", str(repo)]).exit_code == 0

    result = RUNNER.invoke(
        app,
        [
            "query",
            "parse configuration from environment",
            "--repo",
            str(repo),
            "--json",
        ],
    )

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["schema_version"] == "1.0"
    assert payload["results"][0]["symbol"] == "parse_configuration_from_environment"


def test_cli_query_warns_on_stale_index_without_polluting_json(
    tmp_path: Path,
    monkeypatch,
) -> None:
    repo = _copy_fixture_repo(tmp_path)
    monkeypatch.setattr(
        "csearch.cli.main.create_embedder",
        lambda _spec: RiggedEmbedder(),
    )
    assert RUNNER.invoke(app, ["index", "--repo", str(repo)]).exit_code == 0
    config_path = repo / "config.py"
    config_path.write_text(
        config_path.read_text(encoding="utf-8") + "\n# changed after indexing\n",
        encoding="utf-8",
    )

    result = RUNNER.invoke(
        app,
        [
            "query",
            "parse configuration from environment",
            "--repo",
            str(repo),
            "--json",
        ],
    )

    assert result.exit_code == 0
    assert json.loads(result.stdout)["index_meta"]["stale_files"] == 1
    assert "index may be stale" in result.stderr
    assert "run `csearch index" in result.stderr


def test_cli_query_pretty_stdout_is_minimal_file_spans(
    tmp_path: Path,
    monkeypatch,
) -> None:
    repo = _copy_fixture_repo(tmp_path)
    monkeypatch.setattr(
        "csearch.cli.main.create_embedder",
        lambda _spec: RiggedEmbedder(),
    )
    assert RUNNER.invoke(app, ["index", "--repo", str(repo)]).exit_code == 0

    result = RUNNER.invoke(
        app,
        [
            "query",
            "parse configuration from environment",
            "--repo",
            str(repo),
            "-n",
            "1",
        ],
    )

    assert result.exit_code == 0
    assert result.stdout == "config.py:17-20\n"


def test_cli_query_pretty_output_colorizes_only_the_span(
    tmp_path: Path,
    monkeypatch,
) -> None:
    repo = _copy_fixture_repo(tmp_path)
    monkeypatch.setattr(
        "csearch.cli.main.create_embedder",
        lambda _spec: RiggedEmbedder(),
    )
    assert RUNNER.invoke(app, ["index", "--repo", str(repo)]).exit_code == 0

    result = RUNNER.invoke(
        app,
        [
            "query",
            "parse configuration from environment",
            "--repo",
            str(repo),
            "-n",
            "1",
        ],
        color=True,
    )

    assert result.exit_code == 0
    assert result.stdout == "\x1b[36mconfig.py:17-20\x1b[0m\n"


def test_cli_query_embedder_mismatch_exits_4(
    tmp_path: Path,
    monkeypatch,
) -> None:
    repo = _copy_fixture_repo(tmp_path)
    monkeypatch.setattr(
        "csearch.cli.main.create_embedder",
        lambda _spec: FakeEmbedder(model_id="model-a", dims=4),
    )
    assert RUNNER.invoke(app, ["index", "--repo", str(repo)]).exit_code == 0
    monkeypatch.setattr(
        "csearch.cli.main.create_embedder",
        lambda _spec: FakeEmbedder(model_id="model-b", dims=4),
    )

    result = RUNNER.invoke(app, ["query", "anything", "--repo", str(repo)])

    assert result.exit_code == 4
    assert "Re-run `csearch index --force`" in result.output
    assert "Traceback" not in result.output


def test_cli_query_missing_index_exits_2(tmp_path: Path) -> None:
    empty_repo = tmp_path / "empty"
    empty_repo.mkdir()

    result = RUNNER.invoke(app, ["query", "anything", "--repo", str(empty_repo)])

    assert result.exit_code == 2
    assert "run `csearch index` first" in result.output
    assert "Traceback" not in result.output


def _copy_fixture_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "fixture_repo"
    repo.mkdir()
    for source in FIXTURE_REPO.iterdir():
        if source.suffix not in {".py", ".ts", ".tsx", ".js", ".jsx"}:
            continue
        (repo / source.name).write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
    return repo
