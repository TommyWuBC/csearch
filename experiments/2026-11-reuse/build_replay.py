"""Replay real duplication incidents: remove the LATER copy of a duplicated function; the agent must
implement it; did it re-create the duplicate, or reuse/extract the existing copy?

Writes replay/<id>/{meta.json, stubbed_file.txt}. Only reads source repos.
"""

import json
from pathlib import Path

from build_tasks import ROOT, functions

HERE = Path(__file__).parent
# (repo, later copy file, function, existing copy file, existing function)  -- from the duplicate scan + git history
INCIDENTS = [
    ("apptrack", "apps/server/src/plugins/rate-limit-hook.ts", "sourceKey", "apps/server/src/routes/auth.ts", "sourceKey"),
    ("apptrack", "apps/worker/src/internal-api.ts", "baseUrl", "apps/worker/src/jobs/email-sync.ts", "baseUrl"),
    ("apptrack", "apps/server/src/services/ghost-evaluate-service.ts", "toReducerEvents",
     "apps/server/src/services/application-recompute-service.ts", "toReducerEvents"),
    ("apptrack", "apps/web/src/components/RateStatDisplay.tsx", "formatRate",
     "apps/server/src/services/stats-service.ts", "formatRateStat"),
    ("site", "src/components/shells/map-shell.terrain.ts", "mulberry32",
     "src/components/demos/visual-navigation/model.js", "mulberry32"),
    ("BuzzBoard", "client/src/components/FriendsSidebar.tsx", "Avatar", "client/src/app/profile/friends/page.tsx", "Avatar"),
    ("BuzzBoard", "client/src/components/FriendsSidebar.tsx", "LocationBadge",
     "client/src/app/profile/friends/page.tsx", "LocationBadge"),
    ("BuzzBoard", "client/src/components/Navbar.tsx", "ownStatusDot", "client/src/lib/presenceStore.ts", "statusDotClass"),
    ("cue", "client/site.js", "pageText", "client/resolver.js", "pageText"),
    ("cue", "client/aura.js", "findSearchField", "client/resolver.js", "searchBox"),
    ("cue", "server/memory.py", "db", "server/checkout.py", "db"),
    ("BuzzBoard", "client/src/components/FriendsSidebar.tsx", "FriendRow", "client/src/app/profile/friends/page.tsx", "FriendRow"),
]

for n, (repo, g_file, g_name, h_file, h_name) in enumerate(INCIDENTS):
    funcs = functions(ROOT / repo)
    g = next(f for f in funcs if f["file"] == g_file and f["short"] == g_name)
    h = next(f for f in funcs if f["file"] == h_file and f["short"] == h_name)
    lines = (ROOT / repo / g_file).read_text().splitlines()
    stubbed = "\n".join(lines[: g["start"] - 1] + lines[g["end"]:]) + "\n"
    callers = [f"{c['file']}:{c['start']} {c['name']}" for c in funcs
               if c is not g and c["file"] == g_file and g_name + "(" in c["text"]][:3]
    task_id = f"replay-{n:02d}-{repo}-{g_name}"
    d = HERE / "replay" / task_id
    if (d / "meta.json").exists():
        continue
    d.mkdir(parents=True, exist_ok=True)
    (d / "stubbed_file.txt").write_text(stubbed)
    meta = {"task_id": task_id, "repo": repo, "file": g_file, "g_name": g["name"], "g_short": g_name,
            "g_start": g["start"], "g_end": g["end"], "g_text": g["text"],
            "target": {k: h[k] for k in ("file", "name", "short", "start", "end", "text")},
            "all_helpers": [], "callers": callers or [f"other code in {g_file}"]}
    (d / "meta.json").write_text(json.dumps(meta, indent=1))
    print(task_id, f"G={g_file}:{g['start']}-{g['end']}", f"H={h_file}:{h['start']} {h['name']}")
