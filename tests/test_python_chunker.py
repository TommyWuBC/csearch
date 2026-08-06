from pathlib import Path

from csearch.core.chunker import chunk_source, get_chunker
from csearch.core.chunker.python import chunk_python_file, chunk_python_source


FIXTURE_PATH = Path(__file__).parent / "fixtures" / "python" / "nasty.py"


def test_python_chunker_returns_exact_spans_for_nasty_fixture() -> None:
    chunks = chunk_python_file(FIXTURE_PATH)

    assert [
        (chunk.kind, chunk.name, chunk.start_line, chunk.end_line)
        for chunk in chunks
    ] == [
        ("module", "nasty", 1, 6),
        ("function", "top_level", 11, 14),
        ("function", "async_worker", 17, 22),
        ("class", "Outer", 25, 43),
        ("class", "Outer.Inner", 28, 33),
        ("method", "Outer.Inner.collide", 31, 33),
        ("method", "Outer.decorated_prop", 35, 37),
        ("method", "Outer.helper", 39, 43),
        ("function", "Outer.helper.nested", 40, 41),
        ("class", "Alpha", 46, 48),
        ("method", "Alpha.collide", 47, 48),
        ("class", "Beta", 51, 53),
        ("method", "Beta.collide", 52, 53),
    ]


def test_python_chunker_extracts_docstrings_and_identifiers() -> None:
    chunks = {(chunk.kind, chunk.name): chunk for chunk in chunk_python_file(FIXTURE_PATH)}

    assert chunks[("module", "nasty")].docstring == "Module docstring.\nSecond line."
    assert chunks[("class", "Outer")].docstring == "Outer doc."
    assert chunks[("method", "Outer.Inner.collide")].docstring == "Inner collide doc."

    assert chunks[("module", "nasty")].identifiers == (
        "nasty",
        "os",
        "collections",
        "defaultdict",
    )
    assert {
        "async_worker",
        "payload",
        "run",
        "status",
        "decorator_one",
        "decorator_two",
    }.issubset(chunks[("function", "async_worker")].identifiers)


def test_python_chunk_hashes_are_stable_across_runs() -> None:
    first = chunk_python_file(FIXTURE_PATH)
    second = chunk_python_file(FIXTURE_PATH)

    assert [
        (chunk.kind, chunk.name, chunk.start_line, chunk.end_line, chunk.content_hash)
        for chunk in first
    ] == [
        (chunk.kind, chunk.name, chunk.start_line, chunk.end_line, chunk.content_hash)
        for chunk in second
    ]
    assert all(len(chunk.content_hash) == 64 for chunk in first)


def test_python_chunker_splits_large_chunks_with_overlap() -> None:
    source = "\n".join(
        [
            "def verbose():",
            *[f"    value_{index} = value_{index - 1} + {index}" for index in range(1, 10)],
            "    return value_9",
        ]
    )

    function_chunks = [
        chunk
        for chunk in chunk_python_source(
            "split.py",
            source,
            max_tokens=12,
            overlap_tokens=3,
        )
        if chunk.name == "verbose"
    ]

    assert len(function_chunks) > 1
    assert function_chunks[0].start_line == 1
    assert function_chunks[-1].end_line == len(source.splitlines())
    assert function_chunks[1].start_line <= function_chunks[0].end_line


def test_python_chunker_is_registered() -> None:
    assert get_chunker("python") is not None
    assert chunk_source("python", "example.py", "def f():\n    return 1\n")[1].name == "f"
