"""Incidental-reuse tasks: a feature request that needs helper H as a small sub-step, never naming it.

For each tasks/<repo>/<id>/meta.json, writes features/<id>/feature.json with
{"request": ..., "new_file": ..., "new_function": ...}. Uses `claude -p --model haiku`, no tools.
"""

from __future__ import annotations

import json
import re
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).parent
PROMPT = """You write realistic feature requests for a software project, for a benchmark about code reuse.

Project: {repo}. An existing helper function in `{h_file}`:

```
{h_code}
```

It is currently used like this, in `{g_file}`:

```
{g_code}
```

Write ONE small, realistic feature request that a developer on this project might ask a coding agent for, where implementing it NATURALLY requires the behaviour of that helper as one small internal step (not the main point of the feature).
Rules:
- The feature must be implemented as ONE new exported function in a NEW file in the `{new_dir}` directory. Choose a descriptive name for it that does NOT contain the helper's name or any word of it.
- Do NOT mention the helper's name ({h_name}), its file, or that a helper exists; never say "reuse" or "existing".
- Describe what the new function takes, returns and does, in 3-5 plain sentences, like a product/engineering ticket.
- Make the helper's behaviour necessary but incidental (e.g. one step of a larger computation).
Output format, exactly:
NAME: <the new function name, a valid identifier>
<the request text, which must say the function is exported from a new file in `{new_dir}`>"""


def new_names(meta: dict) -> tuple[str, str]:
    g_dir = str(Path(meta["file"]).parent)
    ext = Path(meta["file"]).suffix
    short = re.sub(r"[^A-Za-z0-9]", "", meta["target"]["short"]) or "feature"
    fn = "feature" + short[0].upper() + short[1:] if ext != ".py" else "feature_" + re.sub(r"(?<!^)(?=[A-Z])", "_", short).lower()
    return f"{g_dir}/{fn}{ext}" if ext != ".py" else f"{g_dir}/{fn}.py", fn


def make(meta_path: Path) -> str:
    meta = json.loads(meta_path.read_text())
    out = HERE / "features" / meta["task_id"] / "feature.json"
    if out.exists():
        return f"skip {meta['task_id']}"
    h = meta["target"]
    new_dir = str(Path(meta["file"]).parent)
    prompt = PROMPT.format(repo=meta["repo"], h_file=h["file"], h_code=h["text"], g_file=meta["file"],
                           g_code=meta["g_text"], new_dir=new_dir, h_name=h["short"])
    with tempfile.TemporaryDirectory() as empty:
        for _ in range(3):
            proc = subprocess.run(["claude", "-p", prompt, "--model", "haiku", "--tools", "", "--no-session-persistence"],
                                  cwd=empty, capture_output=True, text=True, timeout=300)
            m = re.match(r"\s*NAME:\s*([A-Za-z_$][\w$]*)\s*\n(.+)", proc.stdout, re.S)
            if not m:
                continue
            new_fn, text = m.group(1), m.group(2).strip()
            bad = re.search(re.escape(h["short"]), text + new_fn, re.I) or re.search(r"\b(reuse|existing helper|already exists)\b", text, re.I)
            if text and not bad:
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_text(json.dumps({"request": text, "new_dir": new_dir, "new_function": new_fn}, indent=1))
                return f"ok {meta['task_id']}"
    return f"FAILED {meta['task_id']}"


if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=3) as pool:
        for line in pool.map(make, sorted(HERE.glob("tasks/*/*/meta.json"))):
            print(line, flush=True)
