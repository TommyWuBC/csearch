from __future__ import annotations

import os
import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from csearch.cli.main import app
from csearch.core.config import RepoConfig
from csearch.core.engine import EmbedderMismatchError, get_index_status, index_repository
from csearch.core.index.embedder import FakeEmbedder, LocalEmbedder
from csearch.core.index.store import IndexStore
from csearch.core.walk import RepoWalker

FIXTURE_REPO = Path(__file__).parent / "fixture_repo"
RUNNER = CliRunner()


def test_repo_walker_skips_hidden_and_gitignored_paths(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / "src").mkdir(parents=True)
    (repo / "src" / "keep.py").write_text("def ok():\n    return 1\n", encoding="utf-8")
    (repo / "src" / "__pycache__").mkdir()
    (repo / "src" / "__pycache__" / "junk.py").write_text("x = 1\n", encoding="utf-8")
    (repo / ".csearch").mkdir()
    (repo / ".csearch" / "skip.py").write_text("x = 1\n", encoding="utf-8")
    (repo / ".gitignore").write_text("ignored/\n", encoding="utf-8")
    (repo / "ignored").mkdir()
    (repo / "ignored" / "secret.py").write_text("x = 1\n", encoding="utf-8")
    (repo / "node_modules").mkdir()
    (repo / "node_modules" / "dependency.js").write_text(
        "export const dependency = 1;\n", encoding="utf-8"
    )
    (repo / "dist").mkdir()
    (repo / "dist" / "bundle.js").write_text(
        "export const bundled = 1;\n", encoding="utf-8"
    )
    (repo / "src" / "generated.min.js").write_text(
        "const generated=1;\n", encoding="utf-8"
    )

    walker = RepoWalker(repo)
    paths = [path.relative_to(repo).as_posix() for path in walker.iter_source_files()]

    assert paths == ["src/keep.py"]
    assert walker._is_ignored(Path("package-lock.json"))
    assert walker._is_ignored(Path("pnpm-lock.yaml"))


def test_repo_walker_discovers_all_v1_languages(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    for name in ("one.py", "two.ts", "three.tsx", "four.js", "five.jsx"):
        (repo / name).write_text("", encoding="utf-8")
    (repo / "ignored.md").write_text("", encoding="utf-8")

    paths = [
        path.relative_to(repo).as_posix() for path in RepoWalker(repo).iter_source_files()
    ]

    assert paths == ["five.jsx", "four.js", "one.py", "three.tsx", "two.ts"]


def test_index_repository_is_idempotent_with_fake_embedder(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "sample.py").write_text(
        "def answer():\n    \"\"\"Return the answer.\"\"\"\n    return 42\n",
        encoding="utf-8",
    )
    config = RepoConfig(repo_root=repo)
    embedder = FakeEmbedder(dims=6)

    first = index_repository(config, embedder)
    second = index_repository(config, embedder)

    assert first.chunks_embedded > 0
    assert second.chunks_embedded == 0
    assert second.files_skipped == first.files_indexed

    with IndexStore(config.db_path) as store:
        store.migrate()
        assert store.count_files() == 1
        assert store.count_chunks() >= 1


def test_index_repository_removes_deleted_files(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    path = repo / "sample.py"
    path.write_text("def one():\n    return 1\n", encoding="utf-8")
    config = RepoConfig(repo_root=repo)
    embedder = FakeEmbedder(dims=4)

    index_repository(config, embedder)
    path.unlink()
    stats = index_repository(config, embedder)

    assert stats.files_removed == 1
    with IndexStore(config.db_path) as store:
        store.migrate()
        assert store.count_files() == 0
        assert store.count_chunks() == 0


def test_index_repository_skips_unparsable_files(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "good.py").write_text("def one():\n    return 1\n", encoding="utf-8")
    (repo / "broken.py").write_text("def broken(:\n    pass\n", encoding="utf-8")
    config = RepoConfig(repo_root=repo)

    stats = index_repository(config, FakeEmbedder(dims=4))

    assert stats.files_indexed == 2
    with IndexStore(config.db_path) as store:
        store.migrate()
        assert store.count_files() == 2  # recorded, so an unchanged broken file is not retried
        assert store.count_chunks() >= 2  # good.py's module and function chunks


class RecordingEmbedder:
    def __init__(self) -> None:
        self._fake = FakeEmbedder(dims=4)
        self.model_id, self.dims = self._fake.model_id, self._fake.dims
        self.seen: list[str] = []

    def embed_texts(self, texts):
        self.seen.extend(texts)
        return self._fake.embed_texts(texts)


def test_vectors_embed_path_and_name_and_old_indexes_are_rebuilt(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "sample.py").write_text("def answer():\n    return 42\n", encoding="utf-8")
    config = RepoConfig(repo_root=repo)
    embedder = RecordingEmbedder()

    first = index_repository(config, embedder)
    assert "sample.py :: answer\ndef answer():\n    return 42" in embedder.seen

    with IndexStore(config.db_path) as store:  # an index from before the header: no embedding_text recorded
        store.migrate()
        store._conn.execute("DELETE FROM meta WHERE key = 'embedding_text'")
        store._conn.commit()
    rebuilt = index_repository(config, embedder)

    assert rebuilt.chunks_embedded == first.chunks_embedded  # unchanged files re-embedded once
    assert index_repository(config, embedder).chunks_embedded == 0


def test_document_frequencies_count_chunks_per_term(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "a.py").write_text("def pay():\n    return charge()\n\ndef refund():\n    return charge()\n", encoding="utf-8")
    config = RepoConfig(repo_root=repo)
    index_repository(config, FakeEmbedder(dims=4))

    with IndexStore(config.db_path) as store:
        store.migrate()
        df = store.document_frequencies(["charge", "refund", "nowhere"])
    assert df["refund"] == 1 and df["charge"] >= 2 and "nowhere" not in df


def test_shared_line_upgrade_reindexes_only_javascript_family_once(tmp_path: Path) -> None:
    import hashlib

    (tmp_path / "keep.py").write_text("def keep(): pass\n")
    source = "function unused() {} function target() { return sextant(); }"
    paths = [tmp_path / ("sample." + suffix) for suffix in ("ts", "tsx", "js", "jsx")]
    for path in paths:
        path.write_text(source)
    config = RepoConfig(tmp_path)
    embedder = RecordingEmbedder()
    index_repository(config, embedder)
    with IndexStore(config.db_path) as store:
        assert store.document_frequencies(["sextant"]) == {"sextant": len(paths)}
        for path in paths:
            store.upsert_file(path.name, hashlib.sha256(path.read_bytes()).hexdigest())

    assert get_index_status(config).stale_files == len(paths)
    embedder.seen.clear()
    upgraded = index_repository(config, embedder)
    assert upgraded.files_indexed == len(paths)
    assert upgraded.files_skipped == 1
    assert all("keep.py" not in text for text in embedder.seen)
    assert get_index_status(config).stale_files == 0
    assert index_repository(config, embedder).chunks_embedded == 0


def test_get_index_status_reports_counts_and_staleness(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    path = repo / "sample.py"
    path.write_text("def one():\n    return 1\n", encoding="utf-8")
    config = RepoConfig(repo_root=repo)
    index_repository(config, FakeEmbedder(dims=4))

    path.write_text("def one():\n    return 2\n", encoding="utf-8")
    snapshot = get_index_status(config)

    assert snapshot.index_exists is True
    assert snapshot.file_count == 1
    assert snapshot.chunk_count >= 1
    assert snapshot.embedding_model == "fake-embedder-v1"
    assert snapshot.embedding_dims == 4
    assert snapshot.stale_files == 1


def test_embedder_mismatch_raises(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "sample.py").write_text("def one():\n    return 1\n", encoding="utf-8")
    config = RepoConfig(repo_root=repo)
    index_repository(config, FakeEmbedder(model_id="model-a", dims=4))

    with pytest.raises(EmbedderMismatchError, match="model-a"):
        index_repository(config, FakeEmbedder(model_id="model-b", dims=4))


def test_force_rebuilds_an_index_for_a_new_model(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "sample.py").write_text("def one():\n    return 1\n", encoding="utf-8")
    config = RepoConfig(repo_root=repo)
    index_repository(config, FakeEmbedder(model_id="model-a", dims=4))

    stats = index_repository(config, FakeEmbedder(model_id="model-b", dims=6), force=True)

    snapshot = get_index_status(config)
    assert stats.chunks_embedded >= 1
    assert (snapshot.embedding_model, snapshot.embedding_dims) == ("model-b", 6)


def _copy_fixture_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "fixture_repo"
    repo.mkdir()
    for source in FIXTURE_REPO.iterdir():
        if source.suffix not in {".py", ".ts", ".tsx", ".js", ".jsx"}:
            continue
        (repo / source.name).write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
    return repo


def test_failed_forced_rebuild_keeps_the_old_index(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "sample.py").write_text("def one():\n    return 1\n", encoding="utf-8")
    config = RepoConfig(repo_root=repo)
    index_repository(config, FakeEmbedder(model_id="model-a", dims=4))

    class FailingEmbedder(FakeEmbedder):
        def embed_texts(self, texts):  # type: ignore[no-untyped-def]
            raise RuntimeError("embedding failed")

    with pytest.raises(RuntimeError, match="embedding failed"):
        index_repository(config, FailingEmbedder(model_id="model-b", dims=6), force=True)

    snapshot = get_index_status(config)
    assert snapshot.embedding_model == "model-a"
    assert snapshot.chunk_count > 0
    assert sorted(p.name for p in config.db_path.parent.iterdir()) == [config.db_path.name]  # no partial rebuild left


def test_cli_index_keeps_stdout_empty(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = _copy_fixture_repo(tmp_path)
    monkeypatch.setattr(
        "csearch.cli.main.create_embedder",
        lambda _spec: FakeEmbedder(dims=4),
    )

    result = RUNNER.invoke(app, ["index", "--repo", str(repo), "-v"])

    assert result.exit_code == 0
    assert result.stdout == ""
    assert "chunks embedded" in result.output


def test_cli_index_second_run_embeds_zero_chunks(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = _copy_fixture_repo(tmp_path)
    monkeypatch.setattr(
        "csearch.cli.main.create_embedder",
        lambda _spec: FakeEmbedder(dims=4),
    )

    first = RUNNER.invoke(app, ["index", "--repo", str(repo), "-v"])
    second = RUNNER.invoke(app, ["index", "--repo", str(repo), "-v"])

    assert first.exit_code == 0
    assert second.exit_code == 0
    assert "0 chunks embedded" in second.output


def test_cli_status_json_reports_model_and_counts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = _copy_fixture_repo(tmp_path)
    monkeypatch.setattr(
        "csearch.cli.main.create_embedder",
        lambda _spec: FakeEmbedder(dims=4),
    )

    index_result = RUNNER.invoke(app, ["index", "--repo", str(repo)])
    status_result = RUNNER.invoke(app, ["status", "--repo", str(repo), "--json"])

    assert index_result.exit_code == 0
    assert status_result.exit_code == 0
    payload = json.loads(status_result.stdout)
    assert payload["index_exists"] is True
    assert payload["file_count"] >= 2
    assert payload["chunk_count"] >= 2
    assert payload["embedding_model"] == "fake-embedder-v1"
    assert payload["stale_files"] == 0


@pytest.mark.slow
@pytest.mark.skipif(
    os.environ.get("CSEARCH_RUN_SLOW") != "1",
    reason="set CSEARCH_RUN_SLOW=1 to download/load the local embedding model",
)
def test_local_embedder_loads_real_model() -> None:
    embedder = LocalEmbedder()
    vectors = embedder.embed_texts(["def hello(): pass"])

    assert len(vectors) == 1
    assert len(vectors[0]) == embedder.dims
