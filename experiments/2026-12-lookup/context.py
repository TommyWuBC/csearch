"""Context variant of the lookup questions: the asker's title plus their question body (what an agent could pass).

  uv run python experiments/2026-12-lookup/context.py    -> .work/bench/lookup_ctx.jsonl (ldev -> ldevc, lfresh -> lfreshc)
Body cleaning: drop HTML comments/tags, checkbox lines and every URL (a permalink would hand over the location); keep
code (tracebacks and snippets are what a user would paste); collapse whitespace; cap at LIMIT characters.
Ids get a "~c" suffix so caches never mix variants. ltest is spent and gets no variant. No model calls.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "2026-11-research"))
from lib import LOOKUP_CTX, WORK, queries  # noqa: E402

LIMIT = 1200


def body_text(body: str) -> str:
    b = re.sub(r"<!--[\s\S]*?-->|<[^>]+>", " ", body)
    b = re.sub(r"^\s*[-*] \[[xX ]\].*$", " ", b, flags=re.M)
    b = re.sub(r"https?://\S+", " ", b).replace("```", " ")
    return re.sub(r"\s+", " ", b).strip()[:LIMIT]


def main() -> None:
    bodies = {}
    for x in (WORK / "lookup/resolved.jsonl").read_text().splitlines():
        r = json.loads(x)
        bodies[r["url"]] = r["body"]
    out = [{**q, "id": q["id"] + "~c", "split": new, "tags": q["tags"] + ["context"],
            "query": f"{q['query']}\n\n{body_text(bodies[q['url']])}".strip()}
           for split, new in (("ldev", "ldevc"), ("lfresh", "lfreshc")) for q in queries(split)]
    LOOKUP_CTX.write_text("".join(json.dumps(o) + "\n" for o in out))
    print(f"{len(out)} context questions: " + ", ".join(f"{s} {sum(o['split'] == s for o in out)}"
                                                        for s in ("ldevc", "lfreshc")), file=sys.stderr)


assert body_text("see https://x.y/a#L1 now\n- [x] I agree\n<!-- tpl -->\n```py\nfoo()\n```") == "see now py foo()"

if __name__ == "__main__":
    main()
