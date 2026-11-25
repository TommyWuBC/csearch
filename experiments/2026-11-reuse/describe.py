"""Write a behavior description for each task's deleted function G, never naming its helpers.

Usage: python describe.py   (writes description.txt next to each meta.json; skips existing)
Uses `claude -p --model haiku` with no tools, run from an empty directory.
"""

from __future__ import annotations

import json
import sys
import re
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).parent
PROMPT = """You are writing a task description for a developer who will re-implement a function from scratch.

Here is the original function:

```
{code}
```

Write 2-4 plain sentences describing WHAT the function must do: its inputs, outputs, side effects and important behaviour, so that a developer could rebuild it.
Rules:
- Do NOT mention any of these helper names, or obvious spellings of them: {forbidden}.
- Do not describe HOW it is implemented (no helper calls, no library names); describe the behaviour instead.
- Do not restate the function's own name or signature.
Output only the description."""


def describe(meta_path: Path) -> str:
    out = meta_path.with_name("description.txt")
    if out.exists():
        return f"skip {meta_path.parent.name}"
    meta = json.loads(meta_path.read_text())
    forbidden = sorted(set(meta["all_helpers"] + [meta["target"]["short"]]))
    prompt = PROMPT.format(code=meta["g_text"], forbidden=", ".join(forbidden))
    with tempfile.TemporaryDirectory() as empty:
        for _attempt in range(3):
            proc = subprocess.run(
                ["claude", "-p", prompt, "--model", "haiku", "--tools", "", "--no-session-persistence"],
                cwd=empty, capture_output=True, text=True, timeout=300,
            )
            text = proc.stdout.strip()
            leaked = [n for n in forbidden if re.search(re.escape(n), text, re.I)]
            if text and not leaked:
                out.write_text(text + "\n")
                return f"ok {meta_path.parent.name}"
    return f"FAILED {meta_path.parent.name}: rc={proc.returncode} leaked={leaked} err={proc.stderr[-200:]}"


if __name__ == "__main__":
    metas = sorted(HERE.glob(sys.argv[1] if len(sys.argv) > 1 else "tasks/*/*/meta.json"))
    with ThreadPoolExecutor(max_workers=4) as pool:
        for line in pool.map(describe, metas):
            print(line, flush=True)
