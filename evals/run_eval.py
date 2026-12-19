"""Run the csearch retrieval evaluation harness.

Query suite files use JSON-compatible YAML. YAML accepts JSON syntax, so this
keeps the ticket's ``evals/queries/*.yaml`` layout without adding a runtime YAML
parser dependency before the project has a real labeled corpus.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import subprocess
import tempfile
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from csearch.core.config import RepoConfig
from csearch.core.engine import index_repository
from csearch.core.index.embedder import Embedder, Embedding, LocalEmbedder, create_embedder
from csearch.core.index.lexical import _STOPWORDS, search_bm25, split_identifier
from csearch.core.index.store import IndexStore, StoredChunk
from csearch.core.search.fuse import reciprocal_rank_fuse
from csearch.core.search.retrieve import path_weights, retrieve_candidates

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_QUERIES_DIR = PROJECT_ROOT / "evals" / "queries"
DEFAULT_REPORT_PATH = PROJECT_ROOT / "evals" / "REPORT.md"
PERFORMANCE_RESULTS_PATH = PROJECT_ROOT / "evals" / "performance.json"
RUNNERS = ("ripgrep", "lexical", "dense", "hybrid")
TOKEN_RE = __import__("re").compile(r"[A-Za-z0-9_]+")
WORD_RE = __import__("re").compile(r"[A-Za-z0-9]+")


@dataclass(frozen=True, slots=True)
class ExpectedSpan:
    """One acceptable ground-truth target span."""

    file: str
    start_line: int
    end_line: int


@dataclass(frozen=True, slots=True)
class EvalQuery:
    """One labeled natural-language query."""

    id: str
    query: str
    expected: tuple[ExpectedSpan, ...]
    tags: tuple[str, ...]
    suite: str
    repo_name: str


@dataclass(frozen=True, slots=True)
class EvalSuite:
    """A query suite tied to one repository."""

    name: str
    repo_path: Path
    queries: tuple[EvalQuery, ...]


@dataclass(frozen=True, slots=True)
class RankedSpan:
    """One ranked result span from a baseline runner."""

    file: str
    start_line: int
    end_line: int
    symbol: str


@dataclass(frozen=True, slots=True)
class Metrics:
    """Aggregate retrieval metrics."""

    total: int
    recall_at_1: float
    recall_at_5: float
    mrr: float


class EvalEmbedder:
    """Deterministic token-hashing embedder for zero-key CI evals."""

    model_id = "eval-token-hashing-v1"
    dims = 64

    def embed_texts(self, texts: Sequence[str]) -> list[Embedding]:
        return [self._embed_one(text) for text in texts]

    def _embed_one(self, text: str) -> Embedding:
        vector = [0.0] * self.dims
        for token in _tokens(text):
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            index = int.from_bytes(digest[:2], "little") % self.dims
            sign = 1.0 if digest[2] % 2 == 0 else -1.0
            vector[index] += sign
        magnitude = math.sqrt(sum(value * value for value in vector))
        if magnitude == 0:
            return tuple(vector)
        return tuple(value / magnitude for value in vector)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run csearch retrieval evals.")
    parser.add_argument("--queries-dir", type=Path, default=DEFAULT_QUERIES_DIR)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT_PATH)
    parser.add_argument(
        "--embedder",
        choices=("eval", "local", "jina"),
        default="eval",
        help="eval = fake zero-download CI embedder; local = the shipped model (required for G1); "
        "jina = the default before 2026-12, for before/after comparisons",
    )
    parser.add_argument("--no-prior", action="store_true", help="hybrid without the path prior (ablation)")
    args = parser.parse_args()

    embedder = {
        "eval": EvalEmbedder,
        "local": lambda: create_embedder("local"),
        "jina": lambda: LocalEmbedder("jinaai/jina-embeddings-v2-base-code", 768),
    }[args.embedder]()
    report = run_evaluation(args.queries_dir, args.report, embedder=embedder, prior=not args.no_prior)
    print(f"Wrote {report}")


def run_evaluation(
    queries_dir: Path = DEFAULT_QUERIES_DIR,
    report_path: Path = DEFAULT_REPORT_PATH,
    *,
    embedder: Embedder | None = None,
    prior: bool = True,
) -> Path:
    """Run every suite and write a Markdown report."""

    suites = load_suites(queries_dir)
    all_rows: list[dict[str, object]] = []
    embedder = embedder or EvalEmbedder()
    # A real-model run reuses an existing .csearch index as a cache (paths are repo-relative);
    # the fake embedder must never see one built by a different model.
    ignore = (".git", ".venv", "__pycache__")
    if embedder.model_id == EvalEmbedder.model_id:
        ignore += (".csearch",)

    with tempfile.TemporaryDirectory(prefix="csearch-eval-") as tmp:
        tmp_root = Path(tmp)
        for suite in suites:
            working_repo = tmp_root / suite.name
            shutil.copytree(
                suite.repo_path,
                working_repo,
                ignore=shutil.ignore_patterns(*ignore),
            )
            config = RepoConfig(repo_root=working_repo)
            index_repository(config, embedder)
            with IndexStore(config.db_path) as store:
                store.migrate()
                files = store.list_file_paths()
                runners = {
                    "ripgrep": lambda query: _run_ripgrep(working_repo, files, query),
                    "lexical": lambda query: _run_lexical(store, query),
                    "dense": lambda query: _run_dense(store, embedder, query),
                    "hybrid": lambda query: _run_hybrid(store, embedder, query, prior),
                }
                for eval_query in suite.queries:
                    for runner_name, runner in runners.items():
                        ranked = runner(eval_query.query)
                        all_rows.append(
                            {
                                "runner": runner_name,
                                "query": eval_query,
                                "rank": _first_relevant_rank(ranked, eval_query.expected),
                            }
                        )

    metrics = _metrics_by_runner_and_tag(all_rows)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    performance = (
        json.loads(PERFORMANCE_RESULTS_PATH.read_text(encoding="utf-8"))
        if PERFORMANCE_RESULTS_PATH.is_file()
        else None
    )
    report_path.write_text(
        _render_report(suites, metrics, embedder_id=embedder.model_id, performance=performance, prior=prior),
        encoding="utf-8",
    )
    return report_path


def load_suites(queries_dir: Path) -> list[EvalSuite]:
    """Load all JSON-compatible YAML query suites from a directory."""

    suites: list[EvalSuite] = []
    for path in sorted(queries_dir.glob("*.yaml")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        suite_name = str(payload["suite"])
        repo_path = (path.parent / str(payload["repo"])).resolve()
        queries = tuple(
            EvalQuery(
                id=str(item["id"]),
                query=str(item["query"]),
                expected=tuple(
                    ExpectedSpan(
                        file=str(expected["file"]),
                        start_line=int(expected["start_line"]),
                        end_line=int(expected["end_line"]),
                    )
                    for expected in item["expected"]
                ),
                tags=tuple(str(tag) for tag in item.get("tags", [])),
                suite=suite_name,
                repo_name=repo_path.name,
            )
            for item in payload["queries"]
        )
        suites.append(EvalSuite(name=suite_name, repo_path=repo_path, queries=queries))
    if not suites:
        raise ValueError(f"no query suites found in {queries_dir}")
    return suites


def _run_ripgrep(repo: Path, files: list[str], query: str) -> list[RankedSpan]:
    """Literal ripgrep over the indexed files: case-insensitive fixed-string search for
    every non-stopword query word; lines ranked by how many distinct words they contain."""

    terms = sorted({w.casefold() for w in WORD_RE.findall(query)} - _STOPWORDS)
    if not terms or not files:
        return []
    args = ["rg", "--no-config", "--no-heading", "--line-number", "--ignore-case", "--fixed-strings"]
    for term in terms:
        args += ["-e", term]
    proc = subprocess.run([*args, "--", *files], cwd=repo, capture_output=True, text=True)
    if proc.returncode not in (0, 1):  # 1 = no matches
        raise RuntimeError(f"ripgrep failed: {proc.stderr.strip()}")
    scored: list[tuple[int, str, int]] = []
    for row in proc.stdout.splitlines():
        path, line, text = row.split(":", 2)
        lowered = text.casefold()
        scored.append((sum(term in lowered for term in terms), path, int(line)))
    scored.sort(key=lambda item: (-item[0], item[1], item[2]))
    return [RankedSpan(file=p, start_line=n, end_line=n, symbol="") for _s, p, n in scored[:5]]


def _run_lexical(store: IndexStore, query: str) -> list[RankedSpan]:
    spans: list[RankedSpan] = []
    for hit in search_bm25(store, query, limit=5):
        stored = store.get_chunk(hit.chunk_id)
        if stored is not None:
            spans.append(_span(stored))
    return spans


def _run_dense(store: IndexStore, embedder: Embedder, query: str) -> list[RankedSpan]:
    vector = embedder.embed_texts([query])[0]
    spans: list[RankedSpan] = []
    for chunk_id, _distance in store.search_vectors(vector, limit=5):
        stored = store.get_chunk(chunk_id)
        if stored is not None:
            spans.append(_span(stored))
    return spans


def _run_hybrid(store: IndexStore, embedder: Embedder, query: str, prior: bool = True) -> list[RankedSpan]:
    retrieved = retrieve_candidates(store, embedder, query)
    weights = path_weights(store, retrieved) if prior else None
    hits = reciprocal_rank_fuse(retrieved.dense, retrieved.lexical, limit=5, weights=weights)
    spans: list[RankedSpan] = []
    for hit in hits:
        stored = store.get_chunk(hit.chunk_id)
        if stored is not None:
            spans.append(_span(stored))
    return spans


def _metrics_by_runner_and_tag(rows: list[dict[str, object]]) -> dict[tuple[str, str], Metrics]:
    grouped: dict[tuple[str, str], list[int | None]] = defaultdict(list)
    for row in rows:
        runner = str(row["runner"])
        query = row["query"]
        assert isinstance(query, EvalQuery)
        rank = row["rank"]
        assert rank is None or isinstance(rank, int)
        grouped[(runner, "overall")].append(rank)
        for tag in query.tags:
            grouped[(runner, tag)].append(rank)
    return {key: _compute_metrics(ranks) for key, ranks in grouped.items()}


def _compute_metrics(ranks: list[int | None]) -> Metrics:
    total = len(ranks)
    if total == 0:
        return Metrics(total=0, recall_at_1=0.0, recall_at_5=0.0, mrr=0.0)
    return Metrics(
        total=total,
        recall_at_1=sum(rank == 1 for rank in ranks) / total,
        recall_at_5=sum(rank is not None and rank <= 5 for rank in ranks) / total,
        mrr=sum(0.0 if rank is None else 1.0 / rank for rank in ranks) / total,
    )


def _render_report(
    suites: list[EvalSuite],
    metrics: dict[tuple[str, str], Metrics],
    *,
    embedder_id: str = EvalEmbedder.model_id,
    performance: dict[str, object] | None = None,
    prior: bool = True,
) -> str:
    tags = sorted({tag for suite in suites for query in suite.queries for tag in query.tags})
    sections = [
        "# csearch eval report",
        "",
        "Generated by `uv run python evals/run_eval.py`.",
        "",
        "## Dataset",
        "",
        f"- Suites: {len(suites)}",
        f"- Repositories: {len({suite.repo_path.resolve() for suite in suites})}",
        f"- Queries: {sum(len(suite.queries) for suite in suites)}",
        f"- `vocab_gap` queries: {sum('vocab_gap' in query.tags for suite in suites for query in suite.queries)}",
        f"- Embedder: `{embedder_id}`"
        + (" (fake deterministic CI embedder; not valid for G1)" if embedder_id == EvalEmbedder.model_id else ""),
        f"- Hybrid path prior: {'on (shipped)' if prior else 'off (ablation)'}",
        "- Baseline: `ripgrep` = literal `rg -i -F` for each non-stopword query word over the "
        "indexed files; matching lines ranked by distinct words matched.",
        "- Query files: JSON-compatible YAML to avoid adding a YAML parser dependency.",
        "",
        "## Metrics",
        "",
        _metrics_table(metrics, "overall"),
    ]
    for tag in tags:
        sections.extend(["", f"### Tag: `{tag}`", "", _metrics_table(metrics, tag)])
    sections.extend(["", "## Gate G1", "", *_g1_lines(suites, metrics, embedder_id)])
    if performance is not None:
        sections.extend(["", "## M2 Performance", "", *_performance_lines(performance)])
    return "\n".join(sections).rstrip() + "\n"


def _performance_lines(result: dict[str, object]) -> list[str]:
    verdict = "PASS" if result["passed"] else "FAIL"
    return [
        f"M2 performance verdict: **{verdict}**",
        "",
        f"- Repository: `{result['repo']}` at `{result['revision']}`",
        f"- Supported source: {int(result['source_lines']):,} lines "
        f"across {int(result['source_files']):,} files",
        f"- Indexed chunks: {int(result['chunks']):,}",
        f"- Embedder: `{result['embedding_model']}`",
        f"- Cold index: {float(result['index_seconds']):.3f}s "
        f"(limit: {float(result['index_limit_seconds']):.0f}s)",
        f"- Warm query p50: {float(result['warm_query_ms_p50']):.3f}ms "
        f"(limit: {float(result['query_limit_ms']):.0f}ms)",
        f"- Environment: `{result['machine']}`",
        f"- Measured at: `{result['measured_at']}`",
    ]


def _metrics_table(metrics: dict[tuple[str, str], Metrics], tag: str) -> str:
    lines = [
        "| runner | n | recall@1 | recall@5 | MRR |",
        "|---|---:|---:|---:|---:|",
    ]
    for runner in RUNNERS:
        item = metrics.get((runner, tag), Metrics(0, 0.0, 0.0, 0.0))
        lines.append(
            f"| {runner} | {item.total} | {_fmt(item.recall_at_1)} | "
            f"{_fmt(item.recall_at_5)} | {_fmt(item.mrr)} |"
        )
    return "\n".join(lines)


def _g1_lines(
    suites: list[EvalSuite],
    metrics: dict[tuple[str, str], Metrics],
    embedder_id: str = EvalEmbedder.model_id,
) -> list[str]:
    total_queries = sum(len(suite.queries) for suite in suites)
    repo_count = len({suite.repo_path.resolve() for suite in suites})
    vocab_queries = sum(
        "vocab_gap" in query.tags for suite in suites for query in suite.queries
    )
    overall_hybrid = metrics.get(("hybrid", "overall"), Metrics(0, 0.0, 0.0, 0.0))
    overall_baseline = metrics.get(("ripgrep", "overall"), Metrics(0, 0.0, 0.0, 0.0))
    vocab_hybrid = metrics.get(("hybrid", "vocab_gap"), Metrics(0, 0.0, 0.0, 0.0))
    vocab_baseline = metrics.get(("ripgrep", "vocab_gap"), Metrics(0, 0.0, 0.0, 0.0))

    dataset_ok = total_queries >= 30 and repo_count >= 2 and vocab_queries >= 10
    real_model = embedder_id != EvalEmbedder.model_id
    criteria = [
        (
            "hybrid recall@5 >= ripgrep recall@5 overall",
            overall_hybrid.recall_at_5 >= overall_baseline.recall_at_5,
        ),
        (
            "hybrid recall@5 >= ripgrep recall@5 + 0.15 on vocab_gap",
            vocab_hybrid.recall_at_5 >= vocab_baseline.recall_at_5 + 0.15,
        ),
        (
            "hybrid MRR > ripgrep MRR overall",
            overall_hybrid.mrr > overall_baseline.mrr,
        ),
    ]
    quality_passed = all(passed for _label, passed in criteria)
    if dataset_ok and real_model:
        verdict = "PASS" if quality_passed else "FAIL"
    else:
        verdict = "INELIGIBLE"
    lines = [
        f"G1 Verdict: **{verdict}**",
        f"Quality criteria result: **{'PASS' if quality_passed else 'FAIL'}**",
        "",
        "Eligibility check:",
        f"- >=30 queries: {'yes' if total_queries >= 30 else 'no'} ({total_queries})",
        f"- >=2 repositories: {'yes' if repo_count >= 2 else 'no'} ({repo_count})",
        f"- >=10 vocab_gap queries: {'yes' if vocab_queries >= 10 else 'no'} ({vocab_queries})",
        f"- real embedding model: {'yes' if real_model else 'no'} (`{embedder_id}`)",
        "",
        "Quality criteria:",
    ]
    for label, passed in criteria:
        lines.append(f"- {'PASS' if passed else 'FAIL'} — {label}")
    if verdict == "INELIGIBLE":
        lines.extend(
            [
                "",
                "Reason: eligibility requirements unmet. This run is a smoke test, not an "
                "official G1 pass/fail decision, so product Graphify work remains blocked.",
            ]
        )
    return lines


def _first_relevant_rank(
    ranked: list[RankedSpan],
    expected_spans: tuple[ExpectedSpan, ...],
) -> int | None:
    for rank, result in enumerate(ranked, start=1):
        if any(_overlaps(result, expected) for expected in expected_spans):
            return rank
    return None


def _overlaps(result: RankedSpan, expected: ExpectedSpan) -> bool:
    return (
        result.file == expected.file
        and result.start_line <= expected.end_line
        and result.end_line >= expected.start_line
    )


def _span(stored: StoredChunk) -> RankedSpan:
    chunk = stored.chunk
    return RankedSpan(
        file=chunk.file_path,
        start_line=chunk.start_line,
        end_line=chunk.end_line,
        symbol=chunk.name,
    )


def _tokens(text: str) -> list[str]:
    tokens: list[str] = []
    for raw_token in TOKEN_RE.findall(text):
        split = split_identifier(raw_token)
        tokens.extend(split or [raw_token.casefold()])
    return tokens


def _fmt(value: float) -> str:
    return f"{value:.3f}"


if __name__ == "__main__":
    main()
