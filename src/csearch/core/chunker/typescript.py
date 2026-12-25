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

_NAMED_FUNCTIONS = frozenset(
    {"function_declaration", "generator_function_declaration", "method_definition"}
)
_CLASS_NODES = frozenset({"class_declaration", "abstract_class_declaration"})
_TYPE_NODES = frozenset({"interface_declaration", "type_alias_declaration", "enum_declaration"})
_FIELD_NODES = frozenset({"public_field_definition", "field_definition"})
_FUNCTION_VALUES = frozenset({"arrow_function", "function_expression", "generator_function"})
_SKIPPED_TOP_LEVEL = frozenset({"import_statement", "comment", "empty_statement"})
# Inline callbacks (route handlers, test blocks, event listeners) at least this long get their own chunk.
_MIN_CALLBACK_LINES = 5
# Leftover top-level statements / multi-line top-level constants at least this long get a "block" chunk.
_MIN_BLOCK_LINES = 3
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
_INDENT = re.compile(rb"[ \t]*")
_LINE_END = re.compile(rb";?[ \t]*(?://[^\n]*)?(?=\n|\Z)")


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

    source = source.replace("\r\n", "\n").replace("\r", "\n")
    source_bytes = source.encode("utf-8")
    # Parse errors are tolerated: tree-sitter recovers locally, and dropping the whole file loses more.
    root = get_parser(language).parse(source_bytes).root_node

    # Tree-sitter rows advance on LF only, even if a string contains a Unicode line separator.
    lines = source.split("\n") if source else []
    file_path_text = str(file_path)
    chunks = [_module_chunk(file_path_text, root, source_bytes, lines)]

    definitions = _definitions(root, source_bytes)
    definitions += _leftover_blocks(root, definitions, lines)
    definitions.sort(key=lambda item: (item[0].start_point.row, item[0].end_point.row, item[1]))
    for span, kind, name in definitions:
        chunk = _definition_chunk(file_path_text, span, kind, name, source_bytes)
        chunks.extend(_split_chunk(chunk, max_tokens, overlap_tokens))
    return chunks


def _definitions(root: Node, source: bytes) -> list[tuple[Node, str, str]]:
    """Walk the tree and return (span node, kind, name) for every chunkable definition."""

    definitions: list[tuple[Node, str, str]] = []
    pending: list[tuple[Node, bool]] = [(root, False)]
    while pending:
        node, inside_function = pending.pop()
        found = _definition(node, source, inside_function)
        if found is not None:
            definitions.append(found[:3])
        # Callbacks nested in a named function stay part of that function's chunk.
        inside = inside_function or (found is not None and found[3])
        pending.extend((child, inside) for child in reversed(node.named_children))
    return definitions


def _definition(node: Node, source: bytes, inside_function: bool) -> tuple[Node, str, str, bool] | None:
    """Return (span node, kind, name, is a named function) if ``node`` starts a chunk."""

    kind = node.type
    if kind in _NAMED_FUNCTIONS:
        chunk_kind = "method" if kind == "method_definition" else "function"
        return _declaration_span(node), chunk_kind, _qualified_name(node, source), True
    if kind in _CLASS_NODES or kind in _TYPE_NODES:
        chunk_kind = "class" if kind in _CLASS_NODES else "type"
        return _declaration_span(node), chunk_kind, _qualified_name(node, source), False
    if kind == "variable_declarator":
        value = node.child_by_field_name("value")
        if value is None:
            return None
        if value.type in _FUNCTION_VALUES or _has_function_argument(value):
            return _declaration_span(node), "function", _qualified_name(node, source), True
        span = _declaration_span(node)
        top_level = span.parent is not None and span.parent.type == "program"
        if top_level and _line_count(span) >= _MIN_BLOCK_LINES:
            return span, "block", _qualified_name(node, source), False
        return None
    if kind == "assignment_expression":
        right = node.child_by_field_name("right")
        left = node.child_by_field_name("left")
        if right is not None and left is not None and right.type in _FUNCTION_VALUES:
            span = node.parent if node.parent is not None and node.parent.type == "expression_statement" else node
            return span, "function", _node_text(left, source), True
        return None
    if kind in ("pair", *_FIELD_NODES):
        value = node.child_by_field_name("value")
        key = (
            node.child_by_field_name("key")
            or node.child_by_field_name("name")
            or node.child_by_field_name("property")
        )
        if value is not None and key is not None and value.type in _FUNCTION_VALUES:
            chunk_kind = "function" if kind == "pair" else "method"
            name = _node_text(key, source)
            if kind != "pair":
                name = ".".join([*_class_owners(node, source), name])
            return node, chunk_kind, name, True
        return None
    if kind == "export_statement":
        value = node.child_by_field_name("value")
        if value is not None and value.type in _FUNCTION_VALUES:
            return node, "function", "default", True
        return None
    if kind == "call_expression" and not inside_function and _has_function_argument(node):
        callback = next(arg for arg in _arguments(node) if arg.type in _FUNCTION_VALUES)
        if _line_count(callback) < _MIN_CALLBACK_LINES:
            return None
        span = node
        while span.parent is not None and span.parent.type in ("await_expression", "expression_statement"):
            span = span.parent
        return span, "function", _callback_name(node, source), False
    return None


def _arguments(call: Node) -> list[Node]:
    arguments = call.child_by_field_name("arguments")
    return list(arguments.named_children) if arguments is not None else []


def _has_function_argument(node: Node) -> bool:
    return node.type == "call_expression" and any(
        arg.type in _FUNCTION_VALUES for arg in _arguments(node)
    )


def _callback_name(call: Node, source: bytes) -> str:
    function = call.child_by_field_name("function")
    callee = " ".join(_node_text(function, source).split())[:60] if function is not None else "<call>"
    first = next(iter(_arguments(call)), None)
    if first is not None and first.type in ("string", "template_string"):
        return f"{callee}({' '.join(_node_text(first, source).split())[:60]})"
    return callee


def _line_count(node: Node) -> int:
    return node.end_point.row - node.start_point.row + 1


def _leftover_blocks(
    root: Node,
    definitions: list[tuple[Node, str, str]],
    lines: list[str],
) -> list[tuple[Node, str, str]]:
    """Chunk multi-line top-level statements that no definition covers, so no code is unsearchable."""

    covered: set[int] = set()
    for span, _kind, _name in definitions:
        covered.update(range(span.start_point.row, span.end_point.row + 1))
    blocks: list[tuple[Node, str, str]] = []
    for statement in root.named_children:
        if statement.type in _SKIPPED_TOP_LEVEL or _line_count(statement) < _MIN_BLOCK_LINES:
            continue
        rows = range(statement.start_point.row, statement.end_point.row + 1)
        if sum(row in covered for row in rows) * 2 >= len(rows):
            continue
        name = " ".join(lines[statement.start_point.row].split())[:60] or statement.type
        blocks.append((statement, "block", name))
    return blocks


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
        # An import can share its line with a definition. Do not index that code twice.
        parts = []
        for i, node in enumerate(imports):
            if i:
                gap = node.start_point.row - imports[i - 1].end_point.row
                parts.append("\n" * gap if gap else " ")
            parts.append(_span_text(node, source))
        text = "".join(parts)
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


def _span_text(span: Node, source: bytes) -> str:
    """Keep indentation and trailing line comments, excluding adjacent statements."""
    start, end = span.start_byte, span.end_byte
    line_start = start - span.start_point.column
    if _INDENT.fullmatch(source, line_start, start):
        start = line_start
    if tail := _LINE_END.match(source, end):
        end = tail.end()
    return source[start:end].decode("utf-8")


def _definition_chunk(
    file_path: str,
    span: Node,
    kind: str,
    name: str,
    source: bytes,
) -> Chunk:
    start_line = span.start_point.row + 1
    end_line = span.end_point.row + 1
    text = _span_text(span, source)
    identifiers: list[str] = []
    _collect_identifiers(span, source, identifiers, set())
    chunk = _make_chunk(file_path, start_line, end_line, kind, name, text, tuple(identifiers))
    return replace(chunk, docstring=_leading_comment(span, source))


def _leading_comment(span: Node, source: bytes) -> str:
    """Return the comment block directly above a definition (JSDoc etc.), its natural-language summary."""

    comments: list[str] = []
    node, next_row = span.prev_named_sibling, span.start_point.row
    while node is not None and node.type == "comment" and node.end_point.row >= next_row - 2:
        comments.append(_node_text(node, source))
        node, next_row = node.prev_named_sibling, node.start_point.row
    text = "\n".join(reversed(comments))
    return re.sub(r"(?m)^\s*(/\*\*?|\*/|\*|//)\s?", "", text).replace("*/", "").strip()


def _declaration_span(node: Node) -> Node:
    span = node
    if node.type == "variable_declarator" and node.parent is not None:
        # Multiple initializers share a declaration. Expanding each to the parent
        # would duplicate every sibling body and its identifiers in every chunk.
        before, after = node.prev_named_sibling, node.next_named_sibling
        while before is not None and before.type == "comment":
            before = before.prev_named_sibling
        while after is not None and after.type == "comment":
            after = after.next_named_sibling
        if before is not None or after is not None:
            return node
        span = node.parent
    if span.parent is not None and span.parent.type == "export_statement":
        span = span.parent
    return span


def _qualified_name(node: Node, source: bytes) -> str:
    name_node = node.child_by_field_name("name")
    name = _node_text(name_node, source) if name_node is not None else "<anonymous>"
    return ".".join([*_class_owners(node, source), name])


def _class_owners(node: Node, source: bytes) -> list[str]:
    owners: list[str] = []
    parent = node.parent
    while parent is not None:
        if parent.type in _CLASS_NODES:
            owner = parent.child_by_field_name("name")
            if owner is not None:
                owners.append(_node_text(owner, source))
        parent = parent.parent
    return list(reversed(owners))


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

    lines = chunk.text.split("\n")
    counts = [len(_TOKEN_RE.findall(line)) for line in lines]
    pieces: list[Chunk] = []
    start = 0
    while start < len(lines):
        end = start
        tokens = 0
        while end < len(lines):
            line_tokens = counts[end]
            if end > start and tokens + line_tokens > max_tokens:
                break
            tokens += line_tokens
            end += 1
        piece_start = chunk.start_line + start
        # An oversized line is isolated by the loop above. Subdivide it without
        # inventing new source lines (common in generated JS).
        texts = (
            _split_long_line(lines[start], max_tokens, overlap_tokens)
            if tokens > max_tokens
            else ["\n".join(lines[start:end])]
        )
        for text in texts:
            pieces.append(
                replace(
                    chunk,
                    start_line=piece_start,
                    end_line=chunk.start_line + end - 1,
                    text=text,
                    content_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
                )
            )
        if end == len(lines):
            break
        overlap_start = end
        overlap_count = 0
        while overlap_start > start and overlap_count < overlap_tokens:
            # Every new piece needs room for at least one previously unseen line.
            # Otherwise a long next line yields repeated tails of the previous piece.
            if overlap_count + counts[overlap_start - 1] + counts[end] > max_tokens:
                break
            overlap_start -= 1
            overlap_count += counts[overlap_start]
        start = max(start + 1, overlap_start)
    return pieces


def _split_long_line(line: str, limit: int, overlap: int) -> list[str]:
    starts = [match.start() for match in _TOKEN_RE.finditer(line)]
    starts[0] = 0  # preserve indentation
    parts = []
    start = 0
    while start + limit < len(starts):
        end = start + limit
        parts.append(line[starts[start] : starts[end]])
        start = end - overlap if overlap < limit else end
    parts.append(line[starts[start] :])
    return parts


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
