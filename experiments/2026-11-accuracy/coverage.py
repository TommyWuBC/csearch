"""Fraction of non-blank source lines that sit inside at least one non-module chunk, per repo.

  uv run python experiments/2026-11-accuracy/coverage.py <repo dir>...
"""

import sys
from pathlib import Path

from csearch.core.chunker.base import chunk_file
from csearch.core.walk import RepoWalker

for repo in map(Path, sys.argv[1:]):
    total = covered = 0
    by_ext: dict[str, list[int]] = {}
    for path in RepoWalker(repo).iter_source_files():
        try:
            found = chunk_file(path)
        except Exception:  # noqa: BLE001 - experiment
            continue
        lines = path.read_text(errors="replace").splitlines()
        inside = set()
        for c in found:
            if c.kind != "module":
                inside.update(range(c.start_line, c.end_line + 1))
        nonblank = [i for i, line in enumerate(lines, 1) if line.strip() and not line.strip().startswith(("import ", "from "))]
        hit = sum(i in inside for i in nonblank)
        total, covered = total + len(nonblank), covered + hit
        slot = by_ext.setdefault(path.suffix, [0, 0])
        slot[0], slot[1] = slot[0] + len(nonblank), slot[1] + hit
    exts = " ".join(f"{e}:{c / max(t, 1):.0%}" for e, (t, c) in sorted(by_ext.items()))
    print(f"{repo.name:<28} covered {covered / max(total, 1):.0%} of {total} lines   {exts}", flush=True)
