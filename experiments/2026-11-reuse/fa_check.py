"""False-alarm check: replay guard v2 on finished runs (ordinary work) -- how often does it fire, and on what?"""
import json, shutil, subprocess, sys, glob
from pathlib import Path
HERE = Path(__file__).parent
G = ["uv", "run", "--quiet", "--project", "/Users/bwu/Repositories/csearch", "--with", "model2vec", "python"]
out = []
for kind, pattern in (("function", "runs/*/baseline"), ("feature", "fruns/*/baseline")):
    for d in sorted(glob.glob(str(HERE / pattern))):
        d = Path(d); task = d.parent.name
        res = json.loads((d / "result.json").read_text())
        if kind == "function":
            meta = json.loads(next(HERE.glob(f"tasks/*/{task}/meta.json")).read_text())
            touched = [meta["file"]]
        else:
            if not res["made_feature"]: continue
            touched = res["changed_files"]
        tmp = HERE / "fa_tmp" / f"{kind}-{task}"
        if tmp.exists(): shutil.rmtree(tmp)
        shutil.copytree(d / "repo", tmp / "repo")
        if kind == "function":  # restore pre-run state of the edited file for the index
            (tmp / "repo" / meta["file"]).write_text((next(HERE.glob(f"tasks/*/{task}/stubbed_file.txt"))).read_text())
        else:
            for rel in touched:  # new files didn't exist before
                p = tmp / "repo" / rel
                src = Path(f"/Users/bwu/Repositories/{json.loads(next(HERE.glob(f'tasks/*/{task}/meta.json')).read_text())['repo']}/{rel}")
                if src.exists(): p.write_text(src.read_text())
                else: p.unlink()
        subprocess.run([*G, str(HERE / "guard.py"), "index", str(tmp / "repo"), str(tmp / "idx")], capture_output=True, check=True)
        fired = []
        for rel in touched:
            inp = json.dumps({"tool_name": "Write", "cwd": str(d / "repo"), "tool_input": {"file_path": str(d / "repo" / rel)}})
            r = subprocess.run([*G, str(HERE / sys.argv[1] if len(sys.argv) > 1 else "guard2.py"), "hook", str(tmp / "idx")], input=inp, capture_output=True, text=True)
            if r.stdout.strip():
                fired.append(json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"].splitlines()[1][:200])
        out.append({"kind": kind, "task": task, "reused": res["reused"], "fired": fired})
        print(kind, task, "reused" if res["reused"] else "MISSED", "->", fired[0] if fired else "(silent)", flush=True)
        shutil.rmtree(tmp)
(HERE / "fa_results_" + (sys.argv[1] if len(sys.argv) > 1 else "guard2.py") + ".json").write_text(json.dumps(out, indent=1))
n = len(out); f = sum(bool(o["fired"]) for o in out)
print(f"\nguard v2 fired on {f}/{n} ordinary runs")
