"""Chunk a directory with csearch's tree-sitter chunker and print JSON (separate process from torch).

  uv run python experiments/2026-11-ab/chunk_dir.py <dir>
"""

import json
import sys
from pathlib import Path

from csearch.core.chunker.base import chunk_file
from csearch.core.walk import RepoWalker

root = Path(sys.argv[1])
rows = []
for path in RepoWalker(root).iter_source_files():
    try:
        found = chunk_file(path)
    except Exception:  # noqa: BLE001 - experiment: skip unparsable files
        continue
    rel = path.relative_to(root).as_posix()
    rows += [{"file": rel, "start": c.start_line, "end": c.end_line, "kind": c.kind, "name": c.name,
              "text": c.text, "doc": c.docstring} for c in found]
print(json.dumps(rows))
