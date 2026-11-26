"""Where did my agent usage go? Reads local Claude Code and Codex session logs and attributes each model call's
cost to what that call did (finding code, reading files, editing, running commands, delegating, waiting, replying).
Prints aggregates only: no code, prompts or file contents.

  python3 experiments/2026-11-usage/usage_report.py [--json out.json]

Cost is in relative units at API-price ratios (Claude: input 1, cache write 1.25, cache read 0.1, output 5, scaled by
model: opus 1, sonnet 0.6, haiku 0.2; Codex: uncached input 1, cached 0.1, output 8). Subscriptions meter usage
roughly in proportion to these. A call that issues several kinds of tool use splits its cost equally between them.
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

CLAUDE_DIR, CODEX_DIR = Path.home() / ".claude/projects", Path.home() / ".codex/sessions"
MODEL_SCALE = {"opus": 1.0, "sonnet": 0.6, "haiku": 0.2}
FIND = {"rg", "grep", "egrep", "find", "fd", "ls", "tree", "mdfind", "which", "locate", "ag", "ack", "glob"}
READ = {"cat", "head", "tail", "sed", "awk", "less", "more", "wc", "nl", "bat", "jq", "pdftotext", "diff", "stat"}
WAIT = {"sleep", "until", "while", "wait", "tail -f"}
TOOL_KIND = {
    "Grep": "find", "Glob": "find", "LS": "find", "Read": "read", "NotebookRead": "read",
    "Edit": "edit", "Write": "edit", "MultiEdit": "edit", "NotebookEdit": "edit",
    "Agent": "delegate", "Task": "delegate", "SendMessage": "delegate",
    "WebSearch": "web", "WebFetch": "web", "Monitor": "wait", "TaskOutput": "wait", "ScheduleWakeup": "wait",
}


def shell_kind(cmd: str) -> str:
    """Classify a shell command line by its first real program (skipping cd, env assignments, timeouts)."""
    remote = re.match(r"\s*(?:cd \S+ && )?ssh\s[^\"']*?([\"'])(.+)\1\s*$", cmd, re.S)
    if remote:  # classify what runs on the remote machine
        return shell_kind(remote.group(2))
    for segment in re.split(r"&&|\|\||;|\n", cmd):
        words = segment.strip().split()
        while words and (words[0] in ("cd", "export", "timeout", "env", "time", "nohup") or "=" in words[0]):
            words = words[2:] if words[0] in ("cd", "timeout") else words[1:]
        if not words:
            continue
        prog = words[0].rsplit("/", 1)[-1]
        second = words[1] if len(words) > 1 else ""
        if prog in FIND or (prog == "git" and second in ("grep", "ls-files")):
            return "find"
        if prog == "graphify":
            return "find" if second in ("query", "path", "explain") else "run"
        if prog in READ or (prog == "git" and second in ("log", "show", "diff", "status", "blame")):
            return "read"
        if prog in WAIT or "sleep " in segment:
            return "wait"
        if prog in ("for", "if", "do", "then"):
            continue
        return "run"
    return "run"


def claude_cost(usage: dict, model: str) -> tuple[float, float]:
    scale = next((v for k, v in MODEL_SCALE.items() if k in (model or "")), 1.0)
    reread = usage.get("cache_read_input_tokens", 0) * 0.1
    total = (usage.get("input_tokens", 0) + usage.get("cache_creation_input_tokens", 0) * 1.25 + reread
             + usage.get("output_tokens", 0) * 5)
    return total * scale, reread * scale


def claude_logs(stats: dict) -> None:
    for path in CLAUDE_DIR.glob("**/*.jsonl"):
        where = "claude:subagent" if "/subagents/" in str(path) else "claude:main"
        calls: dict[str, dict] = {}
        reads: Counter = Counter()
        results: dict[str, int] = {}
        for line in path.open(errors="replace"):
            try:
                d = json.loads(line)
            except ValueError:
                continue
            msg = d.get("message") if isinstance(d.get("message"), dict) else {}
            if d.get("type") == "assistant" and msg.get("usage"):
                key = d.get("requestId") or msg.get("id") or d.get("uuid")
                call = calls.setdefault(key, {"usage": msg["usage"], "model": msg.get("model", ""), "kinds": []})
                for block in msg.get("content") or []:
                    if isinstance(block, dict) and block.get("type") == "tool_use":
                        name, inp = block.get("name", ""), block.get("input") or {}
                        kind = shell_kind(str(inp.get("command", ""))) if name == "Bash" else TOOL_KIND.get(name, "meta")
                        call["kinds"].append(kind)
                        stats["tool_kind_of"][block.get("id")] = kind
                        if name == "Read" and inp.get("file_path"):
                            reads[inp["file_path"]] += 1
            elif d.get("type") == "user":
                for block in msg.get("content") or []:
                    if isinstance(block, dict) and block.get("type") == "tool_result":
                        content = block.get("content")
                        size = len(content) if isinstance(content, str) else len(json.dumps(content))
                        results[block.get("tool_use_id")] = size
        for call in calls.values():
            if call["model"] == "<synthetic>":
                continue
            cost, reread = claude_cost(call["usage"], call["model"])
            add(stats, where, call["kinds"] or ["reply"], cost, reread)
        stats["rereads"] += sum(n - 1 for n in reads.values() if n > 1)
        stats["reads"] += sum(reads.values())
        for tool_id, size in results.items():
            kind = stats["tool_kind_of"].get(tool_id, "meta")
            stats["result_chars"][kind] += size
            stats["big_results"] += size > 40_000


def codex_logs(stats: dict) -> None:
    for path in CODEX_DIR.glob("**/*.jsonl"):
        pending: list[str] = []
        for line in path.open(errors="replace"):
            try:
                d = json.loads(line)
            except ValueError:
                continue
            p = d.get("payload") if isinstance(d.get("payload"), dict) else {}
            if p.get("type") in ("custom_tool_call", "function_call"):
                text = str(p.get("input") or p.get("arguments") or "")
                cmds = [m.encode().decode("unicode_escape", "ignore")
                        for m in re.findall(r'cmd"?\s*:\s*"((?:[^"\\]|\\.)*)"', text)]
                pending += [shell_kind(c) for c in cmds]
                if "apply_patch" in text:
                    pending.append("edit")
                if "write_stdin" in text and not cmds:
                    pending.append("wait")
                if not cmds and "apply_patch" not in text and "write_stdin" not in text:
                    pending.append("meta")
            elif p.get("type") == "token_count" and (p.get("info") or {}).get("last_token_usage"):
                u = p["info"]["last_token_usage"]
                cached = u.get("cached_input_tokens", 0)
                cost = (u.get("input_tokens", 0) - cached) + cached * 0.1 + u.get("output_tokens", 0) * 8
                add(stats, "codex", pending or ["reply"], cost, cached * 0.1)
                pending = []


def add(stats: dict, where: str, kinds: list[str], cost: float, reread: float) -> None:
    share = cost / len(kinds)
    for kind in kinds:
        stats["cost"][where][kind] += share
    stats["calls"][where] += 1
    stats["reread"][where] += reread
    stats["total"][where] += cost


def main() -> None:
    stats = {"cost": defaultdict(Counter), "calls": Counter(), "reread": Counter(), "total": Counter(),
             "tool_kind_of": {}, "result_chars": Counter(), "rereads": 0, "reads": 0, "big_results": 0}
    claude_logs(stats)
    codex_logs(stats)
    order = ["find", "read", "edit", "run", "delegate", "web", "wait", "meta", "reply"]
    claude_total = stats["total"]["claude:main"] + stats["total"]["claude:subagent"]
    report = {}
    for where in ("claude:main", "claude:subagent", "codex"):
        total = stats["total"][where] or 1
        report[where] = {k: round(100 * stats["cost"][where][k] / total, 1) for k in order}
        print(f"\n{where}: {stats['calls'][where]} model calls"
              + (f", {100 * stats['total'][where] / claude_total:.0f}% of all Claude usage" if where != "codex" else "")
              + f"; re-sending earlier context = {100 * stats['reread'][where] / total:.0f}% of its cost")
        print("  " + "  ".join(f"{k} {report[where][k]:.0f}%" for k in order))
    chars = stats["result_chars"]
    print(f"\nClaude tool output volume by kind (share of characters returned): "
          + "  ".join(f"{k} {100 * chars[k] / max(sum(chars.values()), 1):.0f}%" for k in order if chars[k]))
    print(f"Claude file reads: {stats['reads']}, of which re-reads of a file already read in that session: "
          f"{stats['rereads']}; tool outputs over ~10k tokens: {stats['big_results']}")
    if "--json" in sys.argv:
        Path(sys.argv[sys.argv.index("--json") + 1]).write_text(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
