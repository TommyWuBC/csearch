# Clone (untrusted, data only) + measure each selected repo. Never runs repo code: git clone without submodules/LFS, then our scripts read files.
# usage: python3 -I pipeline.py <scratch_dir> <selection.json> <group: ai|control|recent> [workers]
#   ai:      full clone, analyse HEAD, history + blame attribution
#   control: blob-less clone, analyse last commit before 2022-06-01, history (no blame)
#   recent:  blob-less clone, analyse HEAD, history (no blame) — contemporary repos without AI trailers
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
CSEARCH = HERE.parents[1]
S = Path(sys.argv[1])
SEL = json.loads(Path(sys.argv[2]).read_text())
GROUP = sys.argv[3]
WORKERS = int(sys.argv[4]) if len(sys.argv) > 4 else 4
REPOS, RES = S / "repos", HERE / "results" / GROUP  # results live in the repo for hand-off; clones stay in scratch
RES.mkdir(parents=True, exist_ok=True)
ENV = {**os.environ, "GIT_LFS_SKIP_SMUDGE": "1", "GIT_TERMINAL_PROMPT": "0"}


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, env=ENV, **kw)


def one(r):
    name = r["nameWithOwner"]
    d = REPOS / f"{GROUP}__{name.replace('/', '__')}"
    if (RES / d.name / "history.json").exists():
        return name, "cached"
    if not d.exists():
        args = ["git", "clone", "-q", "--no-tags", "--single-branch", "-c", "core.hooksPath=/dev/null"]
        if GROUP != "ai" or r.get("diskUsage", 0) > 400_000:
            args += ["--filter=blob:none", "--no-checkout"]
        p = run(args + [f"https://github.com/{name}.git", str(d)], timeout=1800)
        if p.returncode:
            return name, "clone failed " + p.stderr[-200:]
    if GROUP == "control":
        snap = run(["git", "-C", str(d), "rev-list", "-1", "--before=2022-06-01", "HEAD"]).stdout.strip()
        if not snap:
            return name, "no snapshot commit"
        run(["git", "-C", str(d), "-c", "core.hooksPath=/dev/null", "checkout", "-q", "--detach", snap], timeout=1800)
    elif GROUP == "recent" or r.get("diskUsage", 0) > 400_000:
        run(["git", "-C", str(d), "-c", "core.hooksPath=/dev/null", "checkout", "-q"], timeout=1800)
    py = ["uv", "run", "--directory", str(CSEARCH), "python", "-I"]
    m = run(py + [str(HERE / "measure.py"), str(d), str(RES)], timeout=7200)
    blame = ["--blame"] if GROUP == "ai" and r.get("diskUsage", 0) <= 400_000 else []
    h = run(py + [str(HERE / "history.py"), str(d), str(RES)] + blame, timeout=7200)
    return name, (m.stdout.strip()[-300:] + " | " + h.stdout.strip()[-300:] + (" ERR " + (m.stderr + h.stderr)[-300:] if m.returncode or h.returncode else ""))


with ThreadPoolExecutor(WORKERS) as ex:
    for name, msg in ex.map(one, SEL):
        print(name, msg, flush=True)
