"""Python source chunking."""

from __future__ import annotations

import ast
import hashlib
import re
from dataclasses import replace
from pathlib import Path

from csearch.core.chunker.base import Chunk, register_language

DEFAULT_MAX_TOKENS = 1_500
DEFAULT_OVERLAP_TOKENS = 150

_DefinitionNode = ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
_FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)
_DEFINITION_NODES = (*_FUNCTION_NODES, ast.ClassDef)
_IDENTIFIER_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_TOKEN_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*|\S")


def chunk_python_file(
    file_path: str | Path,
    *,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    overlap_tokens: int = DEFAULT_OVERLAP_TOKENS,
) -> list[Chunk]:
    """Read and chunk a Python file."""

    path = Path(file_path)
    source = path.read_text(encoding="utf-8")
    return chunk_python_source(
        file_path,
        source,
        max_tokens=max_tokens,
        overlap_tokens=overlap_tokens,
    )


def chunk_python_source(
    file_path: str | Path,
    source: str,
    *,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    overlap_tokens: int = DEFAULT_OVERLAP_TOKENS,
) -> list[Chunk]:
    """Chunk Python source into module, class, function, and method spans."""

    if max_tokens <= 0:
        raise ValueError("max_tokens must be positive")
    if overlap_tokens < 0:
        raise ValueError("overlap_tokens must not be negative")

    tree = ast.parse(source)
    parent_by_id = _parent_map(tree)
    lines = source.splitlines()
    file_path_text = str(file_path)

    chunks = [_module_chunk(file_path_text, tree, lines)]
    definitions = [
        node for node in ast.walk(tree) if isinstance(node, _DEFINITION_NODES)
    ]
    definitions.sort(key=lambda node: (_start_line(node), _end_line(node), node.name))

    for node in definitions:
        chunk = _definition_chunk(file_path_text, node, parent_by_id, lines)
        chunks.extend(_split_chunk(chunk, max_tokens, overlap_tokens))

    return chunks


def _parent_map(tree: ast.AST) -> dict[int, ast.AST]:
    parents: dict[int, ast.AST] = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            parents[id(child)] = parent
    return parents


def _module_chunk(file_path: str, tree: ast.Module, lines: list[str]) -> Chunk:
    spans: list[tuple[int, int]] = []
    if tree.body and _is_docstring_expr(tree.body[0]):
        spans.append((_start_line(tree.body[0]), _end_line(tree.body[0])))

    for statement in tree.body:
        if isinstance(statement, ast.Import | ast.ImportFrom):
            spans.append((_start_line(statement), _end_line(statement)))

    if spans:
        start_line = min(start for start, _ in spans)
        end_line = max(end for _, end in spans)
        text = _line_range_text(lines, start_line, end_line)
    else:
        start_line = 1
        end_line = 1 if lines else 0
        text = ""

    identifiers = _module_identifiers(tree, Path(file_path).stem)
    return Chunk(
        file_path=file_path,
        start_line=start_line,
        end_line=end_line,
        kind="module",
        name=Path(file_path).stem or "<module>",
        text=text,
        docstring=ast.get_docstring(tree) or "",
        identifiers=identifiers,
        content_hash=_hash_text(text),
    )


def _definition_chunk(
    file_path: str,
    node: _DefinitionNode,
    parent_by_id: dict[int, ast.AST],
    lines: list[str],
) -> Chunk:
    start_line = _start_line(node)
    end_line = _end_line(node)
    text = _line_range_text(lines, start_line, end_line)

    return Chunk(
        file_path=file_path,
        start_line=start_line,
        end_line=end_line,
        kind=_definition_kind(node, parent_by_id),
        name=_qualified_name(node, parent_by_id),
        text=text,
        docstring=ast.get_docstring(node) or "",
        identifiers=_identifiers(node),
        content_hash=_hash_text(text),
    )


def _definition_kind(node: _DefinitionNode, parent_by_id: dict[int, ast.AST]) -> str:
    if isinstance(node, ast.ClassDef):
        return "class"

    parent = parent_by_id.get(id(node))
    if isinstance(parent, ast.ClassDef):
        return "method"
    return "function"


def _qualified_name(node: _DefinitionNode, parent_by_id: dict[int, ast.AST]) -> str:
    parts = [node.name]
    parent = parent_by_id.get(id(node))
    while parent is not None:
        if isinstance(parent, _DEFINITION_NODES):
            parts.append(parent.name)
        parent = parent_by_id.get(id(parent))
    return ".".join(reversed(parts))


def _start_line(node: ast.AST) -> int:
    decorator_lines = [
        decorator.lineno
        for decorator in getattr(node, "decorator_list", [])
        if hasattr(decorator, "lineno")
    ]
    return min([node.lineno, *decorator_lines])


def _end_line(node: ast.AST) -> int:
    end_line = getattr(node, "end_lineno", None)
    if end_line is None:
        return node.lineno
    return end_line


def _line_range_text(lines: list[str], start_line: int, end_line: int) -> str:
    return "\n".join(lines[start_line - 1 : end_line])


def _identifiers(node: ast.AST) -> tuple[str, ...]:
    identifiers: list[str] = []
    seen: set[str] = set()

    for child in ast.walk(node):
        if isinstance(child, _DEFINITION_NODES):
            _add_identifier(child.name, identifiers, seen)
        elif isinstance(child, ast.arg):
            _add_identifier(child.arg, identifiers, seen)
        elif isinstance(child, ast.Name):
            _add_identifier(child.id, identifiers, seen)
        elif isinstance(child, ast.Attribute):
            _add_identifier(child.attr, identifiers, seen)
        elif isinstance(child, ast.alias):
            _add_identifier(child.name, identifiers, seen)
            if child.asname:
                _add_identifier(child.asname, identifiers, seen)

    return tuple(identifiers)


def _module_identifiers(tree: ast.Module, module_name: str) -> tuple[str, ...]:
    identifiers: list[str] = []
    seen: set[str] = set()
    _add_identifier(module_name, identifiers, seen)

    for statement in tree.body:
        if not isinstance(statement, ast.Import | ast.ImportFrom):
            continue
        if isinstance(statement, ast.ImportFrom) and statement.module:
            _add_identifier(statement.module, identifiers, seen)
        for alias in statement.names:
            _add_identifier(alias.name, identifiers, seen)
            if alias.asname:
                _add_identifier(alias.asname, identifiers, seen)

    return tuple(identifiers)


def _add_identifier(value: str, identifiers: list[str], seen: set[str]) -> None:
    for match in _IDENTIFIER_RE.finditer(value):
        identifier = match.group(0)
        if identifier not in seen:
            identifiers.append(identifier)
            seen.add(identifier)


def _is_docstring_expr(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
    )


def _split_chunk(chunk: Chunk, max_tokens: int, overlap_tokens: int) -> list[Chunk]:
    if _token_count(chunk.text) <= max_tokens:
        return [chunk]

    source_lines = chunk.text.splitlines()
    pieces: list[Chunk] = []
    start_index = 0

    while start_index < len(source_lines):
        end_index = _find_split_end(source_lines, start_index, max_tokens)
        piece_lines = source_lines[start_index:end_index]
        piece_text = "\n".join(piece_lines)
        piece_start_line = chunk.start_line + start_index

        pieces.append(
            replace(
                chunk,
                start_line=piece_start_line,
                end_line=piece_start_line + len(piece_lines) - 1,
                text=piece_text,
                content_hash=_hash_text(piece_text),
            )
        )

        if end_index >= len(source_lines):
            break
        start_index = _overlap_start(source_lines, start_index, end_index, overlap_tokens)

    return pieces


def _find_split_end(lines: list[str], start_index: int, max_tokens: int) -> int:
    token_total = 0
    end_index = start_index

    while end_index < len(lines):
        line_tokens = _token_count(lines[end_index])
        if end_index > start_index and token_total + line_tokens > max_tokens:
            break
        token_total += line_tokens
        end_index += 1

    return end_index


def _overlap_start(
    lines: list[str],
    start_index: int,
    end_index: int,
    overlap_tokens: int,
) -> int:
    if overlap_tokens == 0:
        return end_index

    overlap_start = end_index
    token_total = 0
    while overlap_start > start_index:
        previous_line_tokens = _token_count(lines[overlap_start - 1])
        if token_total and token_total + previous_line_tokens > overlap_tokens:
            break
        token_total += previous_line_tokens
        overlap_start -= 1
        if token_total >= overlap_tokens:
            break

    return max(start_index + 1, overlap_start)


def _token_count(text: str) -> int:
    return len(_TOKEN_RE.findall(text))


def _hash_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


register_language("python", chunk_python_source, suffixes=(".py",))
