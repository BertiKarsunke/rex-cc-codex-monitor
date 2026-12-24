#!/usr/bin/env python3
"""Capture local Claude statusline limits; optionally forward stdin to -- COMMAND."""

import json
import math
import os
import sys
import time


def claude_rate_cache_path():
    return os.path.expanduser(os.environ.get("CLAUDE_RATE_CACHE") or os.path.join(
        os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"),
        "agent-usage", "claude-rate-limits.json"))


def extract_limits(raw):
    try:
        document = json.loads(raw)
    except (ValueError, TypeError, RecursionError):
        return {}
    limits = document.get("rate_limits") if isinstance(document, dict) else None
    if not isinstance(limits, dict):
        return {}
    result = {}
    for name in ("five_hour", "seven_day"):
        window = limits.get(name)
        if not isinstance(window, dict):
            continue
        used, reset = window.get("used_percentage"), window.get("resets_at")
        try:
            if any(isinstance(value, bool) or not isinstance(value, (int, float))
                   or not math.isfinite(value) for value in (used, reset)):
                continue
        except OverflowError:
            continue
        if 0 <= used <= 100 and reset >= 0:
            result[name] = {"used_percentage": used, "resets_at": reset}
    return result


def write_cache(limits):
    import tempfile

    path = os.path.abspath(claude_rate_cache_path())
    directory = os.path.dirname(path)
    os.makedirs(directory, mode=0o700, exist_ok=True)
    if os.stat(directory).st_mode & 0o777 != 0o700:
        raise OSError("Cache directory must have mode 0700")
    descriptor, temporary = tempfile.mkstemp(prefix=".claude-rate-limits-", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as target:
            os.fchmod(target.fileno(), 0o600)
            json.dump({"captured_at": time.time(), **limits}, target, allow_nan=False)
        os.replace(temporary, path)
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def main():
    raw = sys.stdin.buffer.read()
    limits = extract_limits(raw)
    if limits:
        try:
            write_cache(limits)
        except (OSError, ValueError):
            pass
    command = sys.argv[1:]
    if command[:1] == ["--"]:
        command = command[1:]
    if command:
        import subprocess

        try:
            result = subprocess.run(["sh", "-c", command[0]] if len(command) == 1 else command, input=raw)
        except OSError as error:
            print(f"statusline command: {error}", file=sys.stderr)
            return 127 if isinstance(error, FileNotFoundError) else 126
        if result.returncode < 0:
            import signal

            signum = -result.returncode
            try:
                signal.signal(signum, signal.SIG_DFL)
            except (OSError, ValueError):
                pass
            os.kill(os.getpid(), signum)
        return result.returncode
    parts = [f"{label} {limits[name]['used_percentage']:g}%"
             for name, label in (("five_hour", "5h"), ("seven_day", "7d")) if name in limits]
    print("Claude " + " · ".join(parts) if parts else "")
    return 0


if __name__ == "__main__":
    sys.exit(main())
