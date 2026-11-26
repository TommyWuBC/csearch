"""Stage 1: chunk every repo referenced by the given suite sets with csearch's own chunker.

  uv run python experiments/2026-11-accuracy/chunk.py dev heldout
"""

import json
import sys

from common import CACHE, suites

from csearch.core.chunker.base import chunk_file
from csearch.core.walk import RepoWalker

for repo in sorted({s.repo_path for s in suites(*sys.argv[1:])}):
    out = CACHE / f"{repo.name}.chunks.json"
    if out.exists():
        continue
    rows, failed = [], 0
    for path in RepoWalker(repo).iter_source_files():
        rel = path.relative_to(repo).as_posix()
        try:
            found = chunk_file(path)
        except Exception:  # noqa: BLE001 - experiment: skip unparsable files
            failed += 1
            continue
        rows += [{"file": rel, "start": c.start_line, "end": c.end_line, "kind": c.kind, "name": c.name,
                  "text": c.text, "doc": c.docstring} for c in found]
    out.write_text(json.dumps(rows))
    print(f"{repo.name}: {len(rows)} chunks, {failed} files failed", flush=True)
