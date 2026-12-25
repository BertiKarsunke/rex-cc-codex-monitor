"""Run with python3 test_agent_usage.py; all fixtures stay in temporary roots."""

from datetime import datetime
from contextlib import nullcontext, redirect_stdout
from io import StringIO
import json
import os
import pty
import re
from pathlib import Path
import select
import signal
import subprocess
import sqlite3
import sys
import termios
import time
from tempfile import TemporaryDirectory
from unittest.mock import patch

from agent_usage import (THEMES, bar, collect_usage, main, monitor_label, read_claude_limits, render, render_compact,
                         rex_items, timestamp, update_monitor_label, watch_key)
from claude_statusline_tap import claude_rate_cache_path, extract_limits, write_cache


def check_usage():
    assert bar(0, 10) == "░" * 10
    assert bar(1, 10) == bar(2, 10) == "█" * 10
    assert bar(-1, 10) == "░" * 10
    assert bar(0.001, 10) == "█" + "░" * 9
    assert bar(0.25, 10) == "███" + "░" * 7
    now = datetime.now().replace(hour=12, minute=0, second=0, microsecond=0).timestamp()

    def iso(at):
        return datetime.fromtimestamp(at).astimezone().isoformat()

    def write(root, name, rows, mtime=now):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(json.dumps(row) for row in rows) + "\n{broken\n", encoding="utf-8")
        os.utime(path, (mtime, mtime))

    def claude(identity, at, count):
        return {"timestamp": iso(at), "message": {"id": identity, "model": "claude-test", "usage": {
            "input_tokens": count, "output_tokens": 2,
            "cache_creation_input_tokens": 3, "cache_read_input_tokens": 4,
        }}}

    def codex(at, count=None, limits=None):
        usage = {"input_tokens": count, "output_tokens": count // 2,
                 "cached_input_tokens": count // 4, "reasoning_output_tokens": 1,
                 "total_tokens": count + count // 2} if count is not None else None
        return {"timestamp": iso(at), "payload": {
            "type": "token_count", "info": {"total_token_usage": usage},
            "rate_limits": limits,
        }}

    with TemporaryDirectory() as temporary, patch.dict(os.environ, {
        "CLAUDE_USAGE_CACHE": temporary + "/missing-cache.json", "CLAUDE_RATE_CACHE": temporary + "/missing-tap.json",
    }):
        root = Path(temporary)
        claude_dir, codex_dir = root / "claude", root / "codex"
        gemini_dir, opencode_dir = root / "gemini", root / "opencode"
        pi_dir = root / "pi"
        duplicate = claude("duplicate", now - 3600, 10)
        write(claude_dir, "a/messages.jsonl", [duplicate, duplicate,
              claude("day", now - 6 * 3600, 20), claude("week", now - 2 * 86400, 30),
              claude("expired", now - 9 * 86400, 1000), {}, [],
              {"message": duplicate["message"]},
              {"timestamp": "invalid", "message": duplicate["message"]},
              {"timestamp": iso(now - 1), "message": {
                  "id": "invalid-count", "usage": {"input_tokens": 10 ** 400}}}])
        write(claude_dir, "b/messages.jsonl", [duplicate, claude("duplicate", now - 3500, 12)])
        write(claude_dir, "old.jsonl", [claude("old", now - 10, 10000)], now - 9 * 86400)
        old_limits = {"plan_type": "old", "primary": {"used_percent": 99}}
        latest_limits = {"plan_type": "plus", "primary": {
            "used_percent": 25, "window_minutes": 300, "resets_at": now + 3600,
        }, "secondary": {
            "used_percent": 40, "window_minutes": 10080, "resets_at": iso(now + 86400),
        }}
        # Deliberately unordered; the old event supplies the cumulative baseline.
        write(codex_dir, "2026/12/20/rollout-a.jsonl", [
            codex(now - 100, 150), codex(now - 8 * 86400, 100),
            {"timestamp": iso(now - 9 * 86400), "payload": {"model": "codex-old"}},
            {"timestamp": iso(now - 7 * 3600), "payload": {"model": "codex-a"}},
            {"timestamp": iso(now - 500), "payload": {"model": "codex-b"}},
            codex(now - 6 * 3600, 120, old_limits), codex(now - 200, 150),
            codex(now - 50, None), codex(now - 25, 10), codex(now - 20, 20),
            {"timestamp": iso(now - 10), "payload": {"type": "token_count", "info": None}},
            {"timestamp": iso(now - 5), "payload": None},
        ])
        latest = codex(now - 300, 4, latest_limits)
        latest["payload"]["model"] = "codex-c"
        write(codex_dir, "rollout-b.jsonl", [latest])
        write(codex_dir, "old.jsonl", [codex(now - 1, 10000, old_limits)], now - 9 * 86400)
        def gemini(identity, at, count):
            return {"id": identity, "timestamp": iso(at), "type": "gemini", "model": "gemini-test", "tokens": {
                "input": count, "output": 2, "cached": 3, "thoughts": 4, "total": count + 6,
            }}

        duplicate = gemini("g-duplicate", now - 3600, 8)
        for name, messages in (
            ("session-a.json", [duplicate, duplicate, gemini("g-day", now - 6 * 3600, 20),
                                gemini("g-week", now - 2 * 86400, 30), {}, None,
                                {**duplicate, "type": "user"}, {**duplicate, "timestamp": "invalid"}]),
            ("session-b.json", [duplicate, gemini("g-duplicate", now - 3500, 9)]),
        ):
            path = gemini_dir / "project/chats" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"sessionId": name, "messages": messages}), encoding="utf-8")
            os.utime(path, (now, now))
        old = gemini_dir / "project/chats/session-old.json"
        old.write_text(json.dumps({"messages": [gemini("old", now - 10, 10000)]}), encoding="utf-8")
        os.utime(old, (now - 9 * 86400, now - 9 * 86400))
        (gemini_dir / "project/chats/session-broken.json").write_text("{broken", encoding="utf-8")

        opencode_dir.mkdir()
        database = opencode_dir / "opencode.db"
        with sqlite3.connect(database) as connection:
            connection.execute("CREATE TABLE message(id TEXT PRIMARY KEY, session_id TEXT, time_created INTEGER, time_updated INTEGER, data TEXT)")
            for identity, at, count, role in (
                ("o-recent", now - 3600, 10, "assistant"),
                ("o-day", now - 6 * 3600, 20, "assistant"),
                ("o-week", now - 2 * 86400, 30, "assistant"),
                ("o-old", now - 8 * 86400, 10000, "assistant"),
                ("o-future", now + 3600, 10000, "assistant"),
                ("o-user", now - 10, 10000, "user"),
            ):
                message = {"role": role, "modelID": "opencode-test", "cost": count / 100, "tokens": {
                    "input": count, "output": count * 2, "reasoning": count * 3,
                    "cache": {"read": count * 4, "write": count * 5},
                }}
                connection.execute("INSERT INTO message VALUES(?,?,?,?,?)",
                                   (identity, "session", int(at * 1000), int(at * 1000), json.dumps(message)))
            connection.execute("INSERT INTO message VALUES('broken','session',?,?,?)",
                               (int(now * 1000), int(now * 1000), "{broken"))

        connect = sqlite3.connect

        def pi(identity, at, count, milliseconds=True):
            message = {"role": "assistant", "model": "pi-test", "usage": {
                "input": count, "output": count * 2, "cacheRead": count * 3,
                "cacheWrite": count * 4, "totalTokens": count * 10, "cost": {"total": count / 1000},
            }}
            if milliseconds:
                message["timestamp"] = int(at * 1000)
            return {"type": "message", "id": identity,
                    "timestamp": iso(now - 2 * 86400 if milliseconds else at), "message": message}

        duplicate = pi("p-duplicate", now - 3600, 10)
        write(pi_dir, "project/session-a.jsonl", [
            duplicate, duplicate, pi("p-day", now - 6 * 3600, 20, milliseconds=False),
            pi("p-week", now - 2 * 86400, 30), pi("p-future", now + 3600, 10000),
            pi("p-expired", now - 9 * 86400, 10000), {},
            {**duplicate, "type": "session"},
            {**duplicate, "id": "p-user", "message": {**duplicate["message"], "role": "user"}},
        ])
        write(pi_dir, "project/session-b.jsonl", [duplicate, pi("p-duplicate", now - 3500, 12)])
        write(pi_dir, "project/old.jsonl", [pi("p-old-file", now - 10, 10000)], now - 9 * 86400)

        def readonly_connect(database_uri, **options):
            assert database_uri == database.resolve().as_uri() + "?mode=ro" and options["uri"] is True
            connection = connect(database_uri, **options)
            try:
                connection.execute("CREATE TABLE must_not_write(value)")
            except sqlite3.OperationalError as error:
                assert "readonly" in str(error)
            else:
                raise AssertionError("Usage collector opened a writable database")
            return connection

        with patch("agent_usage.sqlite3.connect", side_effect=readonly_connect) as opened:
            data = collect_usage(claude_dir, codex_dir, now, gemini_dir, opencode_dir, pi_dir)
            assert opened.call_count == 1
        for window, expected, count in (("5h", 9, 1), ("today", 29, 2), ("7d", 59, 3)):
            usage = data["windows"][window]["gemini"]
            assert usage["input_tokens"] == expected
            assert usage["output_tokens"] == count * 2 and usage["cached_tokens"] == count * 3
            assert usage["thoughts_tokens"] == count * 4 and usage["total_tokens"] == expected + count * 6
        for window, count in (("5h", 10), ("today", 30), ("7d", 60)):
            usage = data["windows"][window]["opencode"]
            assert usage["input_tokens"] == count and usage["output_tokens"] == count * 2
            assert usage["reasoning_output_tokens"] == count * 3
            assert usage["cache_read"] == count * 4 and usage["cache_write"] == count * 5
            assert abs(usage["cost_usd"] - count / 100) < 1e-9
        for window, count in (("5h", 12), ("today", 32), ("7d", 62)):
            usage = data["windows"][window]["pi"]
            assert usage["input_tokens"] == count and usage["output_tokens"] == count * 2
            assert usage["cache_read"] == count * 3 and usage["cache_write"] == count * 4
            assert usage["total_tokens"] == count * 10 and abs(usage["cost_usd"] - count / 1000) < 1e-9
        for window, expected in (("5h", 12), ("today", 32), ("7d", 62)):
            assert data["windows"][window]["claude"]["input_tokens"] == expected
        assert data["windows"]["5h"]["claude"] == {
            "input_tokens": 12, "output_tokens": 2, "cache_create": 3, "cache_read": 4,
        }
        for window, expected in (("5h", 44), ("today", 64), ("7d", 64)):
            usage = data["windows"][window]["codex"]
            assert usage["input_tokens"] == expected, (window, usage)
            assert usage["output_tokens"] == expected // 2
            assert usage["total_tokens"] == expected * 3 // 2
        for agent in ("claude", "gemini", "opencode", "pi"):
            assert data["models"][agent][agent + "-test"] == data["windows"]["7d"][agent]
        assert {name: usage["total_tokens"] for name, usage in data["models"]["codex"].items()} == {
            "codex-a": 30, "codex-b": 60, "codex-c": 6,
        }
        limits = data["codex_rate_limits"]
        assert limits["plan_type"] == "plus" and limits["age_seconds"] == 300
        assert limits["primary"]["remaining_percent"] == 75
        assert limits["primary"]["reset_in_seconds"] == 3600
        assert limits["secondary"]["reset_in_seconds"] == 86400
        assert timestamp(limits["secondary"]["resets_at"]) == now + 86400
        output = StringIO()
        with redirect_stdout(output):
            render_compact(data)
        assert all(len(line) <= 34 for line in output.getvalue().splitlines())
        assert "  - 5h lim " in output.getvalue() and "  - 7d lim " in output.getvalue()
        with patch.dict(os.environ, {"CLAUDE_DIR": str(claude_dir), "CODEX_DIR": str(codex_dir),
                                     "GEMINI_DIR": str(gemini_dir), "OPENCODE_DIR": str(opencode_dir),
                                     "PI_DIR": str(pi_dir)}):
            assert collect_usage(now=now) == data
            result = subprocess.run(
                [sys.executable, str(Path(__file__).with_name("agent_usage.py")), "--rex-items"],
                check=True, capture_output=True, text=True,
            )
            items = json.loads(result.stdout)
            assert isinstance(items, list)
            assert all(isinstance(value, str) for item in items for value in item.values())
            assert len({item["id"] for item in items}) == len(items)
            detail = json.loads(subprocess.run(
                [sys.executable, str(Path(__file__).with_name("agent_usage.py")), "--rex-items", "--agent", "codex"],
                check=True, capture_output=True, text=True,
            ).stdout)
            assert detail[0]["id"] == "back" and [item["id"] for item in detail[-2:]] == ["live-float", "live-split"]
            assert all("icon" not in item and item["title"].startswith("- ") for item in detail[1:-2])
            unknown = json.loads(subprocess.run(
                [sys.executable, str(Path(__file__).with_name("agent_usage.py")), "--rex-items", "--agent", "unknown"],
                check=True, capture_output=True, text=True,
            ).stdout)
            assert [item["id"] for item in unknown] == ["back", "info"]
        empty = collect_usage(root / "missing-claude", root / "missing-codex", now,
                              root / "missing-gemini", root / "missing-opencode", root / "missing-pi")
        assert empty["codex_rate_limits"] is None
        assert empty["windows"]["7d"]["claude"]["input_tokens"] == 0
        assert all(value == "no local data" for value in empty["status"].values())
        assert not (root / "missing-opencode").exists()
        assert collect_usage(claude_dir, codex_dir, now + 20 * 86400, gemini_dir, opencode_dir, pi_dir)["status"] == dict.fromkeys(
            ("claude", "codex", "gemini", "opencode", "pi"), "no usage in last 7d")
        assert [item["id"] for item in rex_items(empty)] == ["refresh", "live-float", "live-split"]
        assert [item["id"] for item in rex_items(empty, "codex")] == ["back", "info"]
        assert [item["id"] for item in rex_items(data, "codex")] == [
            "back", "limit-5h", "limit-7d", "usage-5h", "usage-today", "usage-7d",
            "model-codex-b", "model-codex-a", "model-codex-c", "live-float", "live-split",
        ]
        details = rex_items(data, "opencode")
        assert "cost $0.60" in next(item["subtitle"] for item in details if item["id"] == "usage-7d")
        ranked_dir = root / "ranked-models"
        rows = []
        for model, count in (("g", 10), ("d", 40), ("b", 60), ("f", 20), ("c", 50), ("a", 60), ("e", 30)):
            row = claude(model, now - 10, 1)
            row["message"]["model"] = model
            row["message"]["usage"]["output_tokens"] = count
            rows.append(row)
        write(ranked_dir, "messages.jsonl", rows)
        ranked_data = collect_usage(ranked_dir, root / "missing-codex", now,
                                    root / "missing-gemini", root / "missing-opencode", root / "missing-pi")
        models = [item for item in rex_items(ranked_data, "claude") if item["id"].startswith("model-")]
        assert [item["id"] for item in models] == ["model-a", "model-b", "model-c", "model-d", "model-e"]
        assert "█████" in models[0]["title"] and "███░░" in models[-1]["title"]
        assert ranked_data["windows"]["7d"]["claude"]["output_tokens"] == 270
        assert [item["id"] for item in rex_items(data)] == [
            "claude", "codex", "gemini", "opencode", "pi", "refresh", "live-float", "live-split",
        ]
        items = rex_items(data)
        assert items[0]["title"] == "Claude  5h 2 · 7d 6" and items[0]["subtitle"] == "today 4"
        assert items[1]["title"] == "Codex  5h 25% · 7d 40%" and items[1]["subtitle"] == "today 96 · resets 13:00"
        assert not any(glyph in item["title"] for item in items for glyph in ("█", "░"))
        assert [item["icon"] for item in items] == ["star", "code", "globe", "terminal", "person", "gear", "terminal", "terminal"]
        assert not any(item["id"].startswith(("hdr-", "sep-")) for item in items)
        assert all(item["title"].count(item["id"].title()) == 1 for item in items[:-3])
        assert "25%" in items[1]["title"] and "40%" in items[1]["title"] and "resets 13:00" in items[1]["subtitle"]
        assert items[4]["subtitle"].endswith("$0.03")
        assert monitor_label(data) == "Claude 5h 2 · Codex 5h 25% · Gemini 5h 15 · Opencode 5h 20 · Pi 5h 120"
        with patch("agent_usage.compact", return_value="x\n\x1b" * 150):
            label = monitor_label(data)
        assert len(label) == 128 and all(character.isprintable() for character in label)
        with patch.dict(os.environ, {"REX_BLOCK": "block:test"}), patch("agent_usage.subprocess.run") as changed:
            previous = update_monitor_label(data, None)
            assert update_monitor_label(data, previous) == previous and changed.call_count == 1
            arguments = json.loads(changed.call_args.args[0][-1])
            assert arguments == {"block": "block:test", "label": previous}
        with patch.dict(os.environ, {"REX_BLOCK": ""}), patch("agent_usage.subprocess.run") as skipped:
            assert update_monitor_label(data, None) is None and skipped.call_count == 0
        with patch.dict(os.environ, {"REX_BLOCK": "block:test"}), patch("agent_usage.subprocess.run", side_effect=OSError("missing")):
            assert update_monitor_label(data, None) == monitor_label(data)
        cache_path = root / "claude-cache.json"
        cache = {"timestamp": now - 86400, "lastSuccessAt": int((now - 120) * 1000), "error": None, "data": {
            "fiveHourPercent": 34, "fiveHourResetsAt": iso(now + 3600),
            "weeklyPercent": 8, "weeklyResetsAt": now + 7 * 86400,
        }}

        def cache_limits(value):
            cache_path.write_text(json.dumps(value), encoding="utf-8")
            return read_claude_limits(cache_path, now)

        cached = cache_limits(cache)
        assert cached["primary"]["used_percent"] == 34 and cached["secondary"]["remaining_percent"] == 92
        assert cached["age_seconds"] == 120 and cached["primary"]["reset_in_seconds"] == 3600
        with patch.dict(os.environ, {"CLAUDE_USAGE_CACHE": str(cache_path)}):
            with_cache = collect_usage(claude_dir, codex_dir, now, gemini_dir, opencode_dir, pi_dir)
        assert with_cache["claude_rate_limits"] == cached
        summary = rex_items(with_cache)[0]
        assert summary["title"] == "Claude  5h 34% · 7d 8%" and summary["subtitle"] == "today 4 · resets 13:00"
        assert [item["id"] for item in rex_items(with_cache, "claude")][1:3] == ["limit-5h", "limit-7d"]
        for renderer in (render_compact, render):
            output = StringIO()
            with redirect_stdout(output), patch.dict(os.environ, {"COLUMNS": "120"}):
                renderer(with_cache)
            claude_text = output.getvalue().split("Codex")[0]
            assert "34%" in claude_text and "92%" in claude_text
        for columns in (34, 120):
            shares = StringIO()
            with redirect_stdout(shares), patch.dict(os.environ, {"COLUMNS": str(columns)}):
                render({**with_cache, "claude_rate_limits": None, "codex_rate_limits": None}, THEMES["default"])
            assert all(THEMES["default"][slot] not in shares.getvalue() for slot in ("ok", "warn", "crit"))
            assert re.search(re.escape(THEMES["default"]["value"]) + r" *" + re.escape(bar(1, 10) + "\033[0m"),
                             shares.getvalue())
            for ratio, slot in ((0.49, "ok"), (0.5, "warn"), (0.79, "warn"), (0.8, "crit")):
                themed_data = {**with_cache, "claude_rate_limits": {**cached, "primary": {
                    **cached["primary"], "used_percent": ratio * 100, "remaining_percent": 100 - ratio * 100,
                }}}
                plain = StringIO()
                with redirect_stdout(plain), patch.dict(os.environ, {"COLUMNS": str(columns)}):
                    render(themed_data)
                for theme in (THEMES["default"], THEMES["ocean"]):
                    colored = StringIO()
                    with redirect_stdout(colored), patch.dict(os.environ, {"COLUMNS": str(columns)}):
                        render(themed_data, theme)
                    text = colored.getvalue()
                    assert re.sub(r"\x1b\[[0-9;]*m", "", text) == plain.getvalue()
                    assert any(theme[slot] + bar(ratio, width) + "\033[0m" in text for width in (5, 10))
        for arguments, is_tty, no_color, expected in (
            ([], True, None, "default"), (["--theme", "ocean"], True, None, "ocean"),
            (["--theme", "unknown"], True, None, "default"), (["--theme", "mono"], True, None, "mono"),
            (["--theme", "ocean"], False, None, "mono"), (["--theme", "ocean"], True, "", "mono"),
            (["--watch", "30", "--theme", "ocean"], True, None, "ocean"),
        ):
            output = StringIO()
            with (redirect_stdout(output), patch.object(output, "isatty", return_value=is_tty),
                  patch.dict(os.environ, {"COLUMNS": "120"}), patch("sys.argv", ["agent_usage.py", *arguments]),
                  patch("agent_usage.collect_usage", return_value=with_cache),
                  patch("agent_usage.watch_terminal", return_value=nullcontext(None)),
                  patch("agent_usage.wait_watch_key", return_value="quit"), patch("agent_usage.update_monitor_label")):
                os.environ.pop("NO_COLOR", None)
                if no_color is not None:
                    os.environ["NO_COLOR"] = no_color
                main()
            if expected == "mono":
                assert "\033[" not in output.getvalue()
            else:
                assert THEMES[expected]["title"] in output.getvalue()
        for option in ("--json", "--rex-items"):
            output = StringIO()
            with (redirect_stdout(output), patch.object(output, "isatty", return_value=True),
                  patch("sys.argv", ["agent_usage.py", option, "--theme", "ocean"]),
                  patch("agent_usage.collect_usage", return_value=with_cache)):
                main()
            assert "\033[" not in output.getvalue()
            json.loads(output.getvalue())
        assert cache_limits({**cache, "error": "failed"}) is None
        assert cache_limits({**cache, "data": None}) is None
        assert cache_limits({**cache, "data": {**cache["data"], "fiveHourResetsAt": now - 1}})["primary"] is None
        assert cache_limits({**cache, "data": {**cache["data"], "fiveHourResetsAt": now - 1,
                                             "weeklyResetsAt": now}}) is None
        assert cache_limits({**cache, "data": {**cache["data"], "fiveHourPercent": 1}})["primary"]["used_percent"] == 1
        assert cache_limits({**cache, "data": {**cache["data"], "fiveHourPercent": 0.5}})["primary"]["used_percent"] == 0.5
        clamped = cache_limits({**cache, "data": {**cache["data"], "fiveHourPercent": -2, "weeklyPercent": 120}})
        assert clamped["primary"]["used_percent"] == 0 and clamped["secondary"]["used_percent"] == 100
        assert cache_limits({**cache, "data": {**cache["data"], "fiveHourPercent": "34"}})["primary"] is None
        stale = cache_limits({**cache, "lastSuccessAt": iso(now - 31 * 60)})
        assert "snapshot 31m old" in rex_items({**with_cache, "claude_rate_limits": stale})[0]["subtitle"]
        fallback = cache_limits({**cache, "lastSuccessAt": None, "timestamp": now - 60})
        assert fallback["age_seconds"] == 60
        epoch_ms = cache_limits({**cache, "data": {**cache["data"], "fiveHourResetsAt": int((now + 3600) * 1000)}})
        assert epoch_ms["primary"]["reset_in_seconds"] == 3600
        cache_path.write_text("{broken", encoding="utf-8")
        assert read_claude_limits(cache_path, now) is None
        assert read_claude_limits(root / "no-cache.json", now) is None
        cache_limits(cache)
        tap_cache_path = root / "tap-selection.json"
        tap_cache = {"captured_at": now - 60, "five_hour": {"used_percentage": 66, "resets_at": now + 3600},
                     "seven_day": {"used_percentage": 9, "resets_at": now + 7 * 86400}}

        def select_limits(value, omc=cache_path):
            tap_cache_path.write_text(json.dumps(value), encoding="utf-8")
            return collect_usage(claude_dir, codex_dir, now, gemini_dir, opencode_dir, pi_dir,
                                 claude_usage_cache=omc, claude_rate_cache=tap_cache_path)["claude_rate_limits"]

        assert select_limits(tap_cache)["primary"]["used_percent"] == 66
        assert select_limits({**tap_cache, "captured_at": now - 180})["primary"]["used_percent"] == 34
        assert select_limits(tap_cache, root / "missing-omc.json")["primary"]["used_percent"] == 66
        partial = select_limits({"captured_at": now - 60, "five_hour": tap_cache["five_hour"]})
        assert partial["primary"]["used_percent"] == 66 and partial["secondary"] is None
        assert select_limits({"captured_at": now})["primary"]["used_percent"] == 34
        assert select_limits({**tap_cache, "five_hour": {"used_percentage": 66, "resets_at": now - 1},
                              "seven_day": {"used_percentage": 9, "resets_at": now}})["primary"]["used_percent"] == 34
        tap_cache_path.write_text("{broken", encoding="utf-8")
        assert collect_usage(claude_dir, codex_dir, now, gemini_dir, opencode_dir, pi_dir,
                             claude_usage_cache=cache_path, claude_rate_cache=tap_cache_path)["claude_rate_limits"]["primary"]["used_percent"] == 34
        cache_limits({**cache, "lastSuccessAt": (now - 1.8) * 1000})
        assert select_limits({**tap_cache, "captured_at": now - 1.2})["primary"]["used_percent"] == 66
        hidden = {**data, "status": {**data["status"], "gemini": "no local data", "opencode": "no usage in last 7d"}}
        items = rex_items(hidden)
        assert [item["id"] for item in items] == ["claude", "codex", "pi", "refresh", "live-float", "live-split"]
        for renderer in (render_compact, render):
            output = StringIO()
            with redirect_stdout(output), patch.dict(os.environ, {"COLUMNS": "120"}):
                renderer(hidden)
                renderer(empty)
            assert all(text not in output.getvalue() for text in ("Gemini", "Opencode", "no local data", "no usage", "n/a"))
        with connect(database) as locked:
            locked.execute("BEGIN EXCLUSIVE")
            assert collect_usage(claude_dir, codex_dir, now, gemini_dir, opencode_dir, pi_dir)["status"]["opencode"] == "no usage in last 7d"
        wrong_schema = root / "wrong-schema"
        wrong_schema.mkdir()
        with connect(wrong_schema / "opencode.db") as connection:
            connection.execute("CREATE TABLE unrelated(value)")
        assert collect_usage(claude_dir, codex_dir, now, gemini_dir, wrong_schema, pi_dir)["status"]["opencode"] == "no usage in last 7d"
    print("PASS: five-agent usage, latest OMC/tap quota source, expiry/staleness/errors, read-only SQLite, palettes/models/bars")


def check_statusline_tap():
    script = str(Path(__file__).with_name("claude_statusline_tap.py"))
    now = time.time()
    payload = {"account": {"secret": "never-store-account"}, "session_id": "never-store-session", "rate_limits": {
        "five_hour": {"used_percentage": 23.5, "resets_at": now + 3600, "secret": "never-store-window"},
        "seven_day": {"used_percentage": 8, "resets_at": now + 7 * 86400},
        "spend_limit": {"used_percentage": 99, "resets_at": now + 86400},
    }}
    raw = (json.dumps(payload) + "\n").encode()
    limits = extract_limits(raw)
    assert set(limits) == {"five_hour", "seven_day"}
    assert all(set(window) == {"used_percentage", "resets_at"} for window in limits.values())
    assert extract_limits(b"{broken") == {} and extract_limits(b"[]") == {}
    assert extract_limits(b'{"rate_limits":{"five_hour":{"used_percentage":true,"resets_at":1}}}') == {}
    assert set(extract_limits(json.dumps({"rate_limits": {"five_hour": payload["rate_limits"]["five_hour"]}}))) == {"five_hour"}
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        cache = root / "private/claude-rate-limits.json"
        env = dict(os.environ, CLAUDE_RATE_CACHE=str(cache))

        def run(arguments=(), data=raw, environment=env):
            return subprocess.run([sys.executable, script, *arguments], input=data, env=environment, capture_output=True)

        result = run(("--", "cat"))
        assert result.returncode == 0 and result.stdout == raw and result.stderr == b""
        saved = json.loads(cache.read_text())
        assert set(saved) == {"captured_at", "five_hour", "seven_day"}
        assert saved["five_hour"] == limits["five_hour"] and "never-store" not in cache.read_text()
        assert cache.stat().st_mode & 0o777 == 0o600 and cache.parent.stat().st_mode & 0o777 == 0o700
        with patch.dict(os.environ, {"CLAUDE_RATE_CACHE": str(cache)}):
            before = cache.read_bytes()
            replace = os.replace

            def atomic_replace(source, destination):
                assert Path(destination).read_bytes() == before
                assert Path(source).parent == cache.parent and Path(source).stat().st_mode & 0o777 == 0o600
                assert set(json.loads(Path(source).read_text())) == {"captured_at", "five_hour", "seven_day"}
                replace(source, destination)

            with patch("claude_statusline_tap.os.replace", side_effect=atomic_replace) as replaced:
                write_cache(limits)
                assert replaced.call_count == 1
            before = cache.read_bytes()
            with patch("claude_statusline_tap.os.replace", side_effect=OSError("replace failed")):
                try:
                    write_cache(limits)
                except OSError:
                    pass
                else:
                    raise AssertionError("Expected replacement failure")
            assert cache.read_bytes() == before and not list(cache.parent.glob("*.tmp"))
        invalid = b"\xffnot JSON\n"
        result = run(("--", sys.executable, "-c", "import sys; sys.stdout.buffer.write(sys.stdin.buffer.read()); sys.stderr.write('wrapped stderr'); sys.exit(7)"), invalid)
        assert result.returncode == 7 and result.stdout == invalid and result.stderr == b"wrapped stderr"
        result = run(("--", 'printf "%s" "$TAP_TEST_VALUE"; cat; exit 9'), environment=dict(env, TAP_TEST_VALUE="expanded:"))
        assert result.returncode == 9 and result.stdout == b"expanded:" + raw and result.stderr == b""
        blocked = root / "blocked"
        blocked.write_text("not a directory")
        result = run(("--", "cat"), environment=dict(env, CLAUDE_RATE_CACHE=str(blocked / "cache.json")))
        assert result.returncode == 0 and result.stdout == raw and result.stderr == b""
        public = root / "public"
        public.mkdir(mode=0o755)
        public.chmod(0o755)
        result = run(("--", "cat"), environment=dict(env, CLAUDE_RATE_CACHE=str(public / "cache.json")))
        assert result.returncode == 0 and result.stdout == raw and not (public / "cache.json").exists()
        assert public.stat().st_mode & 0o777 == 0o755
        result = run()
        assert result.returncode == 0 and result.stdout == b"Claude 5h 23.5% \xc2\xb7 7d 8%\n"
        previous = cache.read_bytes()
        result = run(data=b"{broken")
        assert result.returncode == 0 and result.stdout == b"\n" and cache.read_bytes() == previous
        result = run(("--", sys.executable, "-c", "import os,signal; os.kill(os.getpid(),signal.SIGTERM)"), invalid)
        assert result.returncode == -15
        with patch.dict(os.environ, {"CLAUDE_RATE_CACHE": "", "XDG_CACHE_HOME": str(root / "xdg")}):
            assert claude_rate_cache_path() == str(root / "xdg/agent-usage/claude-rate-limits.json")
        cli_env = dict(env, CLAUDE_USAGE_CACHE=str(root / "missing-omc.json"))
        result = subprocess.run([sys.executable, str(Path(__file__).with_name("agent_usage.py")), "--rex-items"],
                                env=cli_env, capture_output=True, text=True, check=True)
        claude = next(item for item in json.loads(result.stdout) if item["id"] == "claude")
        assert claude["title"] == "Claude  5h 23.5% · 7d 8%"
    print("PASS: statusline stdin/stdout/exit/signal/shell forwarding, whitelist, permissions, atomic replacement, write failure, tap-only CLI")


def check_watch_terminal():
    assert watch_key("q") == "quit" and watch_key("r") == "refresh" and watch_key("x") is None
    with TemporaryDirectory() as temporary:
        env = dict(os.environ, COLUMNS="34", REX_BLOCK="", PYTHONDONTWRITEBYTECODE="1")
        env.update({name: str(Path(temporary) / name) for name in (
            "CLAUDE_DIR", "CODEX_DIR", "GEMINI_DIR", "OPENCODE_DIR", "PI_DIR", "CLAUDE_USAGE_CACHE", "CLAUDE_RATE_CACHE",
        )})
        for ending in ("q", signal.SIGINT, signal.SIGTERM):
            master, slave = pty.openpty()
            original = termios.tcgetattr(slave)
            process = subprocess.Popen(
                [sys.executable, str(Path(__file__).with_name("agent_usage.py")), "--watch", "30"],
                stdin=slave, stdout=slave, stderr=slave, env=env,
            )
            output = b""

            def wait_for_frames(count):
                nonlocal output
                deadline = time.monotonic() + 5
                while output.count(b"auto 30s") < count and time.monotonic() < deadline:
                    ready, _, _ = select.select([master], [], [], 0.1)
                    if ready:
                        output += os.read(master, 65536)
                assert output.count(b"auto 30s") >= count

            try:
                wait_for_frames(1)
                active = termios.tcgetattr(slave)
                assert not active[3] & termios.ICANON and not active[3] & termios.ECHO
                if ending == "q":
                    os.write(master, b"r")
                    wait_for_frames(2)
                    os.write(master, b"q")
                else:
                    process.send_signal(ending)
                assert process.wait(timeout=5) == 0
                restored = termios.tcgetattr(slave)
                # macOS sets the transient PENDIN flag when restoring canonical input.
                restored[3] &= ~getattr(termios, "PENDIN", 0)
                expected = original.copy()
                expected[3] &= ~getattr(termios, "PENDIN", 0)
                assert restored == expected
                assert b"Traceback" not in output
            finally:
                if process.poll() is None:
                    process.terminate()
                    process.wait(timeout=5)
                termios.tcsetattr(slave, termios.TCSANOW, original)
                os.close(master)
                os.close(slave)
    print("PASS: watch q/r handling, immediate refresh, cbreak and terminal restoration after q/SIGINT/SIGTERM")


if __name__ == "__main__":
    check_usage()
    check_statusline_tap()
    check_watch_terminal()
