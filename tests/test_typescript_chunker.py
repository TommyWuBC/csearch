from pathlib import Path

from csearch.core.chunker import chunk_file, chunk_source, get_chunker, language_for_path
from csearch.core.chunker.typescript import chunk_typescript_source

FIXTURE_DIR = Path(__file__).parent / "fixtures" / "typescript"
TSX_FIXTURE = FIXTURE_DIR / "components.tsx"
JS_FIXTURE = FIXTURE_DIR / "utilities.js"


def test_tsx_chunker_returns_exact_spans_for_generics_and_react() -> None:
    chunks = chunk_file(TSX_FIXTURE)

    assert [
        (chunk.kind, chunk.name, chunk.start_line, chunk.end_line)
        for chunk in chunks
    ] == [
        ("module", "components", 1, 2),
        ("type", "RowProps", 4, 7),
        ("function", "DataRow", 9, 14),
        ("function", "CheckoutSummary", 16, 23),
        ("class", "CheckoutController", 25, 29),
        ("method", "CheckoutController.validate", 26, 28),
    ]


def test_javascript_chunker_returns_functions_arrows_classes_and_methods() -> None:
    chunks = chunk_file(JS_FIXTURE)

    assert [
        (chunk.kind, chunk.name, chunk.start_line, chunk.end_line)
        for chunk in chunks
    ] == [
        ("module", "utilities", 1, 1),
        ("function", "calculateDiscount", 3, 5),
        ("function", "formatCurrency", 7, 9),
        ("class", "Receipt", 11, 15),
        ("method", "Receipt.render", 12, 14),
    ]


def test_javascript_chunker_covers_assignments_callbacks_and_top_level_blocks() -> None:
    chunks = chunk_file(FIXTURE_DIR / "server_shapes.js")

    assert [
        (chunk.kind, chunk.name, chunk.start_line, chunk.end_line)
        for chunk in chunks
    ] == [
        ("module", "server_shapes", 1, 1),
        ("function", "res.send", 4, 7),
        ("function", 'app.get("/users/:id")', 9, 14),
        ("function", "POST", 16, 18),
        ("block", "handlers", 20, 24),
        ("function", "onClick", 21, 23),
        ("class", "Store", 26, 30),
        ("method", "Store.reset", 27, 29),
        ("function", "default", 32, 34),
        ("block", 'if (process.env.NODE_ENV !== "test") {', 36, 39),
    ]


def test_typescript_family_chunker_extracts_identifiers_and_stable_hashes() -> None:
    first = {(chunk.kind, chunk.name): chunk for chunk in chunk_file(TSX_FIXTURE)}
    second = {(chunk.kind, chunk.name): chunk for chunk in chunk_file(TSX_FIXTURE)}

    summary = first[("function", "CheckoutSummary")]
    assert {"CheckoutSummary", "total", "formatted", "toFixed"}.issubset(summary.identifiers)
    assert summary.content_hash == second[("function", "CheckoutSummary")].content_hash
    assert len(summary.content_hash) == 64


def test_tsx_chunker_splits_large_functions_with_overlap() -> None:
    source = "\n".join(
        [
            "export function verbose(): number {",
            *[f"  const value{index} = {index};" for index in range(12)],
            "  return value11;",
            "}",
        ]
    )
    pieces = [
        chunk
        for chunk in chunk_typescript_source(
            "verbose.tsx",
            source,
            language="tsx",
            max_tokens=16,
            overlap_tokens=4,
        )
        if chunk.name == "verbose"
    ]

    assert len(pieces) > 1
    assert pieces[0].start_line == 1
    assert pieces[-1].end_line == len(source.splitlines())
    assert pieces[1].start_line <= pieces[0].end_line


def test_typescript_tsx_and_javascript_are_registered_by_suffix() -> None:
    assert get_chunker("typescript") is not None
    assert get_chunker("tsx") is not None
    assert get_chunker("javascript") is not None
    assert language_for_path("example.ts") == "typescript"
    assert language_for_path("example.tsx") == "tsx"
    assert language_for_path("example.js") == "javascript"
    assert chunk_source("javascript", "example.js", "const run = () => 1;")[1].name == "run"


def test_chunking_large_real_world_tsx_does_not_crash_the_process() -> None:
    # Regression: tree-sitter 0.26.0 segfaulted walking this (anonymized, real-world) TSX file.
    import subprocess
    import sys

    fixture = Path(__file__).parent / "fixtures" / "typescript" / "tsx_segfault_repro.tsx"
    code = "import sys; from csearch.core.chunker import chunk_file; print(len(chunk_file(sys.argv[1])))"
    proc = subprocess.run([sys.executable, "-c", code, str(fixture)], capture_output=True, text=True)

    assert proc.returncode == 0, proc.stderr[-500:]
    assert int(proc.stdout) > 10
