"""Tree-sitter chunking for TypeScript, TSX, and JavaScript."""

from __future__ import annotations

import hashlib
import re
from dataclasses import replace
from functools import partial
from pathlib import Path

from tree_sitter import Node
from tree_sitter_language_pack import get_parser

from csearch.core.chunker.base import Chunk, language_for_path, register_language

DEFAULT_MAX_TOKENS = 1_500
DEFAULT_OVERLAP_TOKENS = 150

_DIRECT_DEFINITIONS = frozenset(
    {
        "class_declaration",
        "function_declaration",
        "generator_function_declaration",
        "method_definition",
    }
)
_FUNCTION_VALUES = frozenset({"arrow_function", "function_expression", "generator_function"})
_IDENTIFIER_NODES = frozenset(
    {
        "identifier",
        "jsx_identifier",
        "property_identifier",
        "shorthand_property_identifier",
        "shorthand_property_identifier_pattern",
        "type_identifier",
    }
)
_TOKEN_RE = re.compile(r"[A-Za-z_$][A-Za-z0-9_$]*|\S")


def chunk_typescript_source(
    file_path: str | Path,
    source: str,
    *,
    language: str | None = None,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    overlap_tokens: int = DEFAULT_OVERLAP_TOKENS,
) -> list[Chunk]:
    """Chunk TypeScript-family source using a path-derived or explicit grammar."""

    if max_tokens <= 0:
        raise ValueError("max_tokens must be positive")
    if overlap_tokens < 0:
        raise ValueError("overlap_tokens must not be negative")
    language = language or language_for_path(file_path)
    if language not in {"typescript", "tsx", "javascript"}:
        raise ValueError(f"unsupported Tree-sitter language: {language}")

    source_bytes = source.encode("utf-8")
    root = get_parser(language).parse(source_bytes).root_node
    if root.has_error:
        raise SyntaxError(f"tree-sitter could not parse {file_path} as {language}")

    lines = source.splitlines()
    file_path_text = str(file_path)
    chunks = [_module_chunk(file_path_text, root, source_bytes, lines)]

    definitions = _definitions(root)
    definitions.sort(key=lambda node: (node.start_point.row, node.end_point.row, node.type))
    for node in definitions:
        chunk = _definition_chunk(file_path_text, node, source_bytes, lines)
        chunks.extend(_split_chunk(chunk, max_tokens, overlap_tokens))
    return chunks


def _definitions(root: Node) -> list[Node]:
    definitions: list[Node] = []
    pending = [root]
    while pending:
        node = pending.pop()
        if node.type in _DIRECT_DEFINITIONS:
            definitions.append(node)
        elif node.type == "variable_declarator":
            value = node.child_by_field_name("value")
            if value is not None and value.type in _FUNCTION_VALUES:
                definitions.append(node)
        pending.extend(reversed(node.named_children))
    return definitions


def _module_chunk(
    file_path: str,
    root: Node,
    source: bytes,
    lines: list[str],
) -> Chunk:
    imports = [child for child in root.named_children if child.type == "import_statement"]
    if imports:
        start_line = imports[0].start_point.row + 1
        end_line = imports[-1].end_point.row + 1
        text = _line_range_text(lines, start_line, end_line)
    else:
        start_line = 1
        end_line = 1 if lines else 0
        text = ""

    identifiers = [Path(file_path).stem]
    seen = set(identifiers)
    for node in imports:
        _collect_identifiers(node, source, identifiers, seen)
    return _make_chunk(
        file_path,
        start_line,
        end_line,
        "module",
        Path(file_path).stem or "<module>",
        text,
        tuple(identifiers),
    )


def _definition_chunk(
    file_path: str,
    node: Node,
    source: bytes,
    lines: list[str],
) -> Chunk:
    span = _declaration_span(node)
    start_line = span.start_point.row + 1
    end_line = span.end_point.row + 1
    text = _line_range_text(lines, start_line, end_line)
    identifiers: list[str] = []
    _collect_identifiers(span, source, identifiers, set())
    return _make_chunk(
        file_path,
        start_line,
        end_line,
        _definition_kind(node),
        _qualified_name(node, source),
        text,
        tuple(identifiers),
    )


def _declaration_span(node: Node) -> Node:
    span = node
    if node.type == "variable_declarator" and node.parent is not None:
        span = node.parent
    if span.parent is not None and span.parent.type == "export_statement":
        span = span.parent
    return span


def _definition_kind(node: Node) -> str:
    if node.type == "class_declaration":
        return "class"
    if node.type == "method_definition":
        return "method"
    return "function"


def _qualified_name(node: Node, source: bytes) -> str:
    name_node = node.child_by_field_name("name")
    name = _node_text(name_node, source) if name_node is not None else "<anonymous>"
    owners: list[str] = []
    parent = node.parent
    while parent is not None:
        if parent.type == "class_declaration":
            owner = parent.child_by_field_name("name")
            if owner is not None:
                owners.append(_node_text(owner, source))
        parent = parent.parent
    return ".".join([*reversed(owners), name])


def _collect_identifiers(
    root: Node,
    source: bytes,
    identifiers: list[str],
    seen: set[str],
) -> None:
    pending = [root]
    while pending:
        node = pending.pop()
        if node.type in _IDENTIFIER_NODES:
            value = _node_text(node, source)
            if value not in seen:
                identifiers.append(value)
                seen.add(value)
        pending.extend(reversed(node.named_children))


def _node_text(node: Node, source: bytes) -> str:
    return source[node.start_byte : node.end_byte].decode("utf-8")


def _make_chunk(
    file_path: str,
    start_line: int,
    end_line: int,
    kind: str,
    name: str,
    text: str,
    identifiers: tuple[str, ...],
) -> Chunk:
    return Chunk(
        file_path=file_path,
        start_line=start_line,
        end_line=end_line,
        kind=kind,
        name=name,
        text=text,
        docstring="",
        identifiers=identifiers,
        content_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
    )


def _split_chunk(chunk: Chunk, max_tokens: int, overlap_tokens: int) -> list[Chunk]:
    if len(_TOKEN_RE.findall(chunk.text)) <= max_tokens:
        return [chunk]

    lines = chunk.text.splitlines()
    pieces: list[Chunk] = []
    start = 0
    while start < len(lines):
        end = start
        tokens = 0
        while end < len(lines):
            line_tokens = len(_TOKEN_RE.findall(lines[end]))
            if end > start and tokens + line_tokens > max_tokens:
                break
            tokens += line_tokens
            end += 1
        text = "\n".join(lines[start:end])
        piece_start = chunk.start_line + start
        pieces.append(
            replace(
                chunk,
                start_line=piece_start,
                end_line=piece_start + len(lines[start:end]) - 1,
                text=text,
                content_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
            )
        )
        if end == len(lines):
            break
        overlap_start = end
        overlap_count = 0
        while overlap_start > start and overlap_count < overlap_tokens:
            overlap_start -= 1
            overlap_count += len(_TOKEN_RE.findall(lines[overlap_start]))
        start = max(start + 1, overlap_start)
    return pieces


def _line_range_text(lines: list[str], start_line: int, end_line: int) -> str:
    return "\n".join(lines[start_line - 1 : end_line])


register_language(
    "typescript",
    partial(chunk_typescript_source, language="typescript"),
    suffixes=(".ts",),
)
register_language("tsx", partial(chunk_typescript_source, language="tsx"), suffixes=(".tsx",))
register_language(
    "javascript",
    partial(chunk_typescript_source, language="javascript"),
    suffixes=(".js", ".jsx"),
)
