import datetime as dt
import importlib.util
from pathlib import Path
from zoneinfo import ZoneInfo

_spec = importlib.util.spec_from_file_location("relay", Path(__file__).parents[1] / "scripts" / "relay.py")
relay = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(relay)

NOW = dt.datetime(2026, 11, 25, 15, 0, tzinfo=ZoneInfo("America/New_York"))


def test_reset_time_parses_claude_and_codex_limit_messages() -> None:
    claude = "You've hit your 5-hour limit · resets 3:50pm (America/New_York)"
    assert relay.reset_time(claude, NOW) == NOW.replace(minute=50)
    assert relay.reset_time("try again at 2:05 PM", NOW) == dt.datetime(2026, 11, 26, 14, 5, tzinfo=NOW.tzinfo)
    assert relay.reset_time("try again in 2 hours 5 minutes", NOW) == NOW + dt.timedelta(hours=2, minutes=5)
    assert relay.reset_time("no time here", NOW) is None


def test_reset_time_reads_statusline_resets_at() -> None:
    assert relay.reset_time("resets_at=1795640000", NOW) == dt.datetime.fromtimestamp(1795640000).astimezone()
    assert relay.reset_time("resets_at=2026-11-25T20:50:00Z", NOW) == dt.datetime(2026, 11, 25, 20, 50,
                                                                                   tzinfo=dt.timezone.utc)


def _isolate(tmp_path, monkeypatch, started: list) -> None:
    monkeypatch.setattr(relay, "RUN", tmp_path)
    monkeypatch.setattr(relay, "USAGE", tmp_path / "usage.json")
    monkeypatch.setattr(relay, "LOCK", tmp_path / "lock")
    monkeypatch.setattr(relay, "notify", lambda msg: None)
    monkeypatch.setattr(relay, "start", lambda agent, reason, delay=0: started.append((agent, reason, delay)))


def test_statusline_hands_over_once_per_usage_window(tmp_path, monkeypatch, capsys) -> None:
    import io
    import json

    started: list = []
    _isolate(tmp_path, monkeypatch, started)

    def tick(pct: float, resets: int = 1795640000) -> str:
        payload = {"rate_limits": {"five_hour": {"used_percentage": pct, "resets_at": resets}}}
        monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
        relay.statusline()
        return capsys.readouterr().out

    assert tick(50) == "5h 50% · relay off\n" and started == []
    assert "starting" in tick(99.2)
    assert started == [("codex", "resets_at=1795640000", relay.GRACE)]
    tick(99.5)
    assert len(started) == 1  # same window: no second hand-over
    tick(99.5, resets=1795660000)
    assert len(started) == 2  # next window may hand over again


def test_usage_hook_warns_claude_near_the_limit(tmp_path, monkeypatch, capsys) -> None:
    import json
    import time

    _isolate(tmp_path, monkeypatch, [])
    relay.USAGE.write_text(json.dumps({"pct": 90, "resets_at": 1, "t": time.time()}))
    relay.hook_usage()
    assert capsys.readouterr().out == ""
    relay.USAGE.write_text(json.dumps({"pct": 96, "resets_at": 1, "t": time.time()}))
    relay.hook_usage()
    out = json.loads(capsys.readouterr().out)
    assert "HANDOFF.md" in out["hookSpecificOutput"]["additionalContext"]
    relay.hook_usage()
    assert capsys.readouterr().out == ""  # throttled for 5 minutes


def test_limit_detection_ignores_repo_content() -> None:
    assert relay.LIMIT_RE.search("You've hit your 5-hour limit · resets 3:50pm")
    assert relay.LIMIT_RE.search("You've hit your usage limit. Try again at 4:12 PM.")
    assert not relay.LIMIT_RE.search("apps/server/src/plugins/rate-limit-hook.ts: sourceKey")
