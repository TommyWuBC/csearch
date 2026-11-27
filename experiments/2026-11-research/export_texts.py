"""Export what a remote GPU needs to embed: per benchmark repo, the unique implementation texts (keyed by the same
text hash embed.py uses), plus every benchmark query and query-expansion snippet. Public-repo code only.

  uv run python experiments/2026-11-research/export_texts.py      -> .work/export/{texts/<repo>.jsonl.gz, queries.jsonl}
Vectors computed remotely land in .work/vec/ in exactly embed.py's format.
"""

from __future__ import annotations

import gzip
import json

import numpy as np
from index import Units, desc_key
from lib import CACHE, WORK, queries, slug

OUT = WORK / "export"


def main() -> None:
    (OUT / "texts").mkdir(parents=True, exist_ok=True)
    qs = queries()
    for repo in sorted({q["repo"] for q in qs}):
        if "apptrack" in repo:  # never export private code (not in this benchmark, but be explicit)
            continue
        u = Units.load(repo)
        path = OUT / "texts" / f"{slug(repo)}.jsonl.gz"
        with gzip.open(path, "wt") as f:
            for k in np.flatnonzero(u.impl_keys):
                f.write(json.dumps({"h": desc_key(u.texts[k]), "t": u.texts[k]}) + "\n")
        print(f"{repo}: {int(u.impl_keys.sum())} texts", flush=True)
    hyde = {}
    for name in ("haiku", "haiku-terms"):
        p = CACHE / f"qx.{name}.json"
        if p.exists():
            hyde[name] = {k: " ".join(v["terms"]) + "\n" + v.get("code", "") for k, v in json.loads(p.read_text()).items()}
    with (OUT / "queries.jsonl").open("w") as f:
        for q in qs:
            f.write(json.dumps({"id": q["id"], "query": q["query"], "hyde": {n: h[q["id"]] for n, h in hyde.items()
                                                                              if q["id"] in h}}) + "\n")
    print(f"{len(qs)} queries", flush=True)


if __name__ == "__main__":
    main()
