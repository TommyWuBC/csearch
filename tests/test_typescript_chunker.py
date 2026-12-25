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


def test_shared_lines_use_byte_offsets_and_keep_doc_comments() -> None:
    source = (
        "import { x } from 'x'; const café = () => '☕'; /** Checkout */ "
        "export function pay() {\n  return x();\n} function cancel() {}"
    )
    module, cafe, pay, cancel = chunk_typescript_source("menu.ts", source)
    assert module.text == "import { x } from 'x';"
    assert cafe.text == "const café = () => '☕';"
    assert pay.text == "export function pay() {\n  return x();\n}"
    assert pay.docstring == "Checkout"
    assert cancel.text == "function cancel() {}"
    assert [(c.start_line, c.end_line) for c in (cafe, pay, cancel)] == [(1, 1), (1, 3), (3, 3)]


def test_same_line_methods_and_multi_declarators_have_independent_bodies() -> None:
    source = (
        "class C {\n  first() {} second() {}\n  third() {} // retained\n}\n"
        "const red = () => 1, blue = () => 2;"
    )
    chunks = {c.name: c for c in chunk_typescript_source("colors.js", source)}
    assert chunks["C.first"].text == "  first() {}"
    assert chunks["C.second"].text == "second() {}"
    assert chunks["C.third"].text == "  third() {} // retained"
    assert chunks["red"].text == "red = () => 1"
    assert chunks["blue"].text == "blue = () => 2;"
    assert "blue" not in chunks["red"].identifiers


def test_bundled_functions_scale_with_source_size() -> None:
    source = "".join(f"function f{i}(){{return {i};}}" for i in range(300))
    chunks = chunk_typescript_source("packed.js", source)
    assert len(chunks) == 301
    assert sum(len(c.text) for c in chunks) == len(source)
    assert chunks[-1].text == "function f299(){return 299;}"


def test_oversized_line_splits_within_its_own_source_line() -> None:
    source = "function big(){\n" + "step();" * 20 + "\n}\n"
    parts = chunk_typescript_source("large.tsx", source, max_tokens=16, overlap_tokens=4)[1:]
    middle = [c for c in parts if c.start_line == 2]
    assert len(middle) > 1
    assert all(c.end_line == 2 and len(c.text) <= len("step();" * 4) for c in middle)
    assert (parts[0].start_line, parts[-1].end_line) == (1, 3)


def test_overlap_never_emits_only_old_lines_before_a_long_line() -> None:
    source = "function big(){\na();\nb();\nc();\n" + "step();" * 20 + "\n}"
    parts = chunk_typescript_source("large.js", source, max_tokens=25, overlap_tokens=12)[1:]
    assert [(p.start_line, p.end_line) for p in parts if p.start_line < 5] == [(1, 4)]
    assert parts[-1].end_line == 6


def test_imports_do_not_duplicate_intervening_declarations() -> None:
    source = (
        "import 'one';\r\n"
        "export const /* public */ read = () => '☕';\r\n"
        "import 'two'; import 'three';"
    )
    module, read = chunk_typescript_source("api.ts", source)
    assert (module.start_line, module.end_line) == (1, 3)
    assert module.text == "import 'one';\n\nimport 'two'; import 'three';"
    assert read.text == "export const /* public */ read = () => '☕';"


def test_chunking_large_real_world_tsx_does_not_crash_the_process() -> None:
    # Regression: tree-sitter 0.26.0 segfaulted walking this (anonymized, real-world) TSX file.
    import subprocess
    import sys

    fixture = Path(__file__).parent / "fixtures" / "typescript" / "tsx_segfault_repro.tsx"
    code = "import sys; from csearch.core.chunker import chunk_file; print(len(chunk_file(sys.argv[1])))"
    proc = subprocess.run([sys.executable, "-c", code, str(fixture)], capture_output=True, text=True)

    assert proc.returncode == 0, proc.stderr[-500:]
    assert int(proc.stdout) > 10
