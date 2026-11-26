#!/usr/bin/env python3
"""Claude Code <-> Codex relay: when one agent hits its usage limit, the other takes over from HANDOFF.md.

  python3 scripts/relay.py status            who is running, last log lines
  python3 scripts/relay.py stop              stop the relay and its agent (do this before working interactively)
  python3 scripts/relay.py start [claude|codex] [reason]   start a relay run (next agent = the one given)
  python3 scripts/relay.py hook-claude       Claude Code StopFailure hook (reads hook JSON on stdin)

The relay only ever runs one agent at a time, stops when HANDOFF.md says `Status: DONE` or
`Status: WAITING_FOR_USER`, when .relay/STOP exists, when an agent makes no progress, or after MAX_ROUNDS.
Stdlib only. Runtime files live in .relay/ (gitignored).
"""

from __future__ import annotations

import datetime as dt
import glob
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from zoneinfo import ZoneInfo

REPO = Path(__file__).resolve().parents[1]
RUN = REPO / ".relay"
LOCK, STOP, CHILD = RUN / "lock", RUN / "STOP", RUN / "child.pid"
HANDOFF, USAGE = REPO / "HANDOFF.md", RUN / "usage.json"
MAX_ROUNDS = 8
WARN_AT, HANDOFF_AT, GRACE = 95, 99, 120  # usage %, usage %, seconds Claude gets to finish before Codex starts
# Matches the agents' own limit messages ("You've hit your 5-hour limit · resets 3:50pm", "...usage limit...
# try again at 4:12 PM"), not repo content such as a file called rate-limit-hook.ts.
LIMIT_RE = re.compile(r"hit your [\w -]{0,20}limit|usage limit reached|try again (?:at|in) \d", re.I)
PROMPT = """You are continuing work in this repository after another AI coding agent ({prev}) stopped \
because it hit its usage limit. The human is away; do not wait for them.
1. Read AGENTS.md (follow its "Relay protocol" section), then HANDOFF.md. The "Live" section at the top of \
HANDOFF.md is the source of truth: goal, status, next step, running jobs.
2. Check the jobs listed under "Running jobs" (they may have finished or died), then continue from "Next step".
3. Update HANDOFF.md's Live section after every meaningful step: you may be cut off at any moment too.
4. Never push, merge, or do anything the "Do not" list forbids. If you need a decision only the human can make, \
write it under "Waiting on user", set `Status: WAITING_FOR_USER` and stop."""


def log(msg: str) -> None:
    RUN.mkdir(exist_ok=True)
    line = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    with (RUN / "relay.log").open("a") as fh:
        fh.write(line + "\n")
    print(line, file=sys.stderr)


def notify(msg: str) -> None:
    subprocess.run(["osascript", "-e", f'display notification "{msg}" with title "csearch relay"'],
                   capture_output=True, check=False)


def alive(pid_file: Path) -> int | None:
    try:
        pid = int(pid_file.read_text().strip())
        os.kill(pid, 0)
        return pid
    except (OSError, ValueError):
        return None


def status_line() -> str:
    m = re.search(r"(?m)^Status:\s*`?([A-Z_]+)", HANDOFF.read_text()) if HANDOFF.exists() else None
    return m.group(1) if m else "UNKNOWN"


def reset_time(text: str, now: dt.datetime | None = None) -> dt.datetime | None:
    """Parse '... resets 3:50pm (America/New_York)' or '... try again at 4:12 PM' / 'in 2 hours 5 minutes'."""
    now = now or dt.datetime.now().astimezone()
    m = re.search(r"resets_at=(\S+)", text)  # from Claude Code's statusLine rate_limits (epoch seconds or ISO)
    if m and m.group(1) not in ("None", ""):
        raw = m.group(1)
        try:
            return dt.datetime.fromtimestamp(float(raw)).astimezone()
        except ValueError:
            try:
                return dt.datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone()
            except ValueError:
                pass
    m = re.search(r"(?:resets|try again at)\s+(\d{1,2})(?::(\d{2}))?\s*([ap]m)(?:\s*\(([\w/+-]+)\))?", text, re.I)
    if m:
        hour, minute = int(m.group(1)) % 12 + (12 if m.group(3).lower() == "pm" else 0), int(m.group(2) or 0)
        tz = ZoneInfo(m.group(4)) if m.group(4) else now.tzinfo
        local = now.astimezone(tz)
        at = local.replace(hour=hour, minute=minute, second=0, microsecond=0)
        return at if at > local else at + dt.timedelta(days=1)
    m = re.search(r"try again in\s+(?:(\d+)\s*hours?)?\s*(?:(\d+)\s*min)?", text, re.I)
    if m and (m.group(1) or m.group(2)):
        return now + dt.timedelta(hours=int(m.group(1) or 0), minutes=int(m.group(2) or 0))
    return None


def codex_bin() -> str:
    found = os.environ.get("CODEX_BIN") or shutil.which("codex")
    if found:
        return found
    pattern = str(Path.home() / ".vscode/extensions/openai.chatgpt-*/bin/macos-aarch64/codex")
    builds = sorted(glob.glob(pattern), key=os.path.getmtime)
    if not builds:
        raise SystemExit("codex binary not found; set CODEX_BIN")
    return builds[-1]


def command(agent: str, prev: str) -> list[str]:
    prompt = PROMPT.format(prev=prev)
    if agent == "codex":
        home = Path.home()
        return [codex_bin(), "exec", "-C", str(REPO), "--sandbox", "workspace-write", "--approve-for-me",
                "-c", "sandbox_workspace_write.network_access=true",
                "--add-dir", str(home / ".cache"), "--add-dir", "/private/tmp", prompt]
    claude = shutil.which("claude") or str(Path.home() / ".local/bin/claude")  # hooks may run with a bare PATH
    return [claude, "-p", "--permission-mode", "auto", prompt]


def run_agent(agent: str, prev: str) -> tuple[bool, str]:
    """Run one headless agent session; return (hit its usage limit, tail of its output)."""
    out = RUN / f"{agent}-{dt.datetime.now():%Y%m%d-%H%M%S}.log"
    log(f"starting {agent} (log {out.name})")
    with out.open("w") as fh:
        proc = subprocess.Popen(command(agent, prev), cwd=REPO, stdout=fh, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL)
        CHILD.write_text(str(proc.pid))
        code = proc.wait()
    CHILD.unlink(missing_ok=True)
    tail = out.read_text(errors="replace")[-4000:]
    limited = bool(LIMIT_RE.search(tail[-1500:])) and (code != 0 or agent == "codex")
    log(f"{agent} exited code={code} limited={limited}")
    return limited, tail


def supervise(next_agent: str, reason: str, delay: int = 0) -> None:
    LOCK.write_text(str(os.getpid()))
    try:
        for _ in range(delay // 5):  # grace period so the current agent can checkpoint before the other starts
            if STOP.exists():
                return
            time.sleep(5)
        waits = {"claude": reset_time(reason), "codex": None}
        if next_agent == "codex":
            waits["claude"] = waits["claude"] or dt.datetime.now().astimezone() + dt.timedelta(minutes=30)
        prev = "claude" if next_agent == "codex" else "codex"
        for _ in range(MAX_ROUNDS):
            if STOP.exists() or status_line() in ("DONE", "WAITING_FOR_USER"):
                log(f"stopping: STOP file or Status={status_line()}")
                return
            until = waits.get(next_agent)
            if until is not None:
                log(f"waiting for {next_agent} reset at {until:%H:%M %Z}")
                while dt.datetime.now().astimezone() < until + dt.timedelta(minutes=2):
                    if STOP.exists():
                        return
                    time.sleep(30)
            notify(f"{next_agent} is taking over")
            before = HANDOFF.stat().st_mtime if HANDOFF.exists() else 0
            limited, tail = run_agent(next_agent, prev)
            progressed = HANDOFF.exists() and HANDOFF.stat().st_mtime > before
            if limited:
                waits[next_agent] = reset_time(tail) or dt.datetime.now().astimezone() + dt.timedelta(minutes=30)
                waits[prev] = waits[prev] if waits[prev] and waits[prev] > dt.datetime.now().astimezone() else None
                next_agent, prev = prev, next_agent
            elif not progressed:
                log(f"{next_agent} stopped without updating HANDOFF.md; leaving it for the human")
                notify("relay stopped: no progress, check HANDOFF.md")
                return
            else:
                waits[next_agent] = None  # stopped normally after progress: same agent continues
        log("stopping: MAX_ROUNDS reached")
    finally:
        LOCK.unlink(missing_ok=True)


def start(next_agent: str, reason: str, delay: int = 0) -> None:
    RUN.mkdir(exist_ok=True)
    if alive(LOCK):
        log("relay already running; not starting another")
        return
    STOP.unlink(missing_ok=True)
    with (RUN / "supervisor.log").open("a") as fh:
        subprocess.Popen([sys.executable, __file__, "_supervise", next_agent, reason, str(delay)], cwd=REPO,
                         stdout=fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
    log(f"relay started, next agent: {next_agent}" + (f" in {delay}s" if delay else ""))


def statusline() -> None:
    """Claude Code statusLine command: show 5-hour usage; at HANDOFF_AT% start the relay with a grace period."""
    try:
        data = json.load(sys.stdin)
    except ValueError:
        data = {}
    five = (data.get("rate_limits") or {}).get("five_hour") or {}
    pct, resets = five.get("used_percentage"), five.get("resets_at")
    relay = "on" if alive(LOCK) else "off"
    if not isinstance(pct, (int, float)):
        print(f"relay {relay}")
        return
    RUN.mkdir(exist_ok=True)
    USAGE.write_text(json.dumps({"pct": pct, "resets_at": resets, "t": time.time()}))
    marker = RUN / "triggered"  # one automatic hand-over per usage window
    if pct >= HANDOFF_AT and relay == "off" and (marker.read_text() if marker.exists() else "") != str(resets):
        marker.write_text(str(resets))
        notify(f"Claude usage at {pct:.0f}%; Codex takes over in {GRACE // 60} min")
        start("codex", f"resets_at={resets}", delay=GRACE)
        relay = "starting"
    print(f"5h {pct:.0f}% · relay {relay}")


def hook_usage() -> None:
    """PostToolUse hook: past WARN_AT%, tell Claude (at most every 5 min) to checkpoint and wrap up."""
    try:
        usage = json.loads(USAGE.read_text())
    except (OSError, ValueError):
        return
    warned = RUN / "warned"
    last = float(warned.read_text()) if warned.exists() else 0.0
    if usage.get("pct", 0) < WARN_AT or time.time() - usage.get("t", 0) > 600 or time.time() - last < 300:
        return
    warned.write_text(str(time.time()))
    msg = (f"Usage check: Claude's 5-hour usage limit is at {usage['pct']:.0f}%. Update HANDOFF.md's Live section "
           "now (Done so far, Next step with exact commands, Running jobs), finish only the current step, then stop. "
           f"Codex takes over automatically at {HANDOFF_AT}%.")
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": msg}}))


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "hook-claude":
        data = json.load(sys.stdin)
        if data.get("error_type") == "rate_limit" or LIMIT_RE.search(str(data.get("error_message", ""))):
            notify("Claude hit its usage limit; handing over to Codex")
            start("codex", str(data.get("error_message", "")))
    elif cmd == "start":
        start(sys.argv[2] if len(sys.argv) > 2 else "codex", " ".join(sys.argv[3:]))
    elif cmd == "_supervise":
        supervise(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "", int(sys.argv[4]) if len(sys.argv) > 4 else 0)
    elif cmd == "statusline":
        statusline()
    elif cmd == "hook-usage":
        hook_usage()
    elif cmd == "stop":
        RUN.mkdir(exist_ok=True)
        STOP.touch()
        for pid_file in (CHILD, LOCK):
            if pid := alive(pid_file):
                os.kill(pid, signal.SIGTERM)
        log("relay stopped by request")
    else:
        sup, child = alive(LOCK), alive(CHILD)
        print(f"relay: {'running (pid %s)' % sup if sup else 'not running'}; agent pid: {child or '-'}; "
              f"HANDOFF Status: {status_line()}")
        if (RUN / "relay.log").exists():
            print("".join((RUN / "relay.log").read_text().splitlines(keepends=True)[-8:]), end="")


if __name__ == "__main__":
    main()
