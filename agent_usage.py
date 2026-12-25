#!/usr/bin/env python3
"""Local Claude/Codex/Gemini/opencode/Pi usage; each AGENT_DIR overrides its log root."""

import argparse
from contextlib import closing, contextmanager, nullcontext
from datetime import datetime
import json
import math
import os
from pathlib import Path
import shutil
import select
import signal
import sqlite3
import subprocess
import sys
import termios
import time
import tty

from claude_statusline_tap import claude_rate_cache_path


CLAUDE_FIELDS = {
    "input_tokens": "input_tokens",
    "output_tokens": "output_tokens",
    "cache_create": "cache_creation_input_tokens",
    "cache_read": "cache_read_input_tokens",
}
CODEX_FIELDS = (
    "input_tokens", "output_tokens", "cached_input_tokens",
    "reasoning_output_tokens", "total_tokens",
)
GEMINI_FIELDS = {
    "input_tokens": "input", "output_tokens": "output", "cached_tokens": "cached",
    "thoughts_tokens": "thoughts", "total_tokens": "total",
}
OPENCODE_FIELDS = (
    "input_tokens", "output_tokens", "reasoning_output_tokens", "cache_read", "cache_write", "cost_usd",
)
PI_FIELDS = {
    "input_tokens": "input", "output_tokens": "output", "cache_read": "cacheRead",
    "cache_write": "cacheWrite", "total_tokens": "totalTokens",
}
AGENT_ICONS = {"claude": "star", "codex": "code", "gemini": "globe", "opencode": "terminal", "pi": "person"}
THEMES = {
    "default": {"title": "\033[38;5;81m", "label": "\033[38;5;117m", "value": "\033[38;5;255m",
                "dim": "\033[38;5;244m", "ok": "\033[38;5;114m", "warn": "\033[38;5;221m", "crit": "\033[38;5;203m"},
    "ocean": {"title": "\033[38;5;45m", "label": "\033[38;5;80m", "value": "\033[38;5;159m",
              "dim": "\033[38;5;109m", "ok": "\033[38;5;85m", "warn": "\033[38;5;215m", "crit": "\033[38;5;204m"},
    "mono": dict.fromkeys(("title", "label", "value", "dim", "ok", "warn", "crit"), ""),
}


def number(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        try:
            if math.isfinite(value) and value >= 0:
                return value
        except OverflowError:
            pass
    return None


def timestamp(value):
    try:
        if isinstance(value, str):
            result = datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
        else:
            result = number(value)
        if result is not None and math.isfinite(result):
            datetime.fromtimestamp(result)
            return result
    except (ValueError, TypeError, OverflowError, OSError):
        pass
    return None


def local_time(value):
    return datetime.fromtimestamp(value).astimezone().isoformat(timespec="seconds")


def log_files(root, pattern="*.jsonl"):
    try:
        for path in Path(root).expanduser().rglob(pattern):
            try:
                if path.is_file():
                    yield path, path.stat().st_mtime
            except OSError:
                continue
    except OSError:
        return


def records(path):
    try:
        with path.open(encoding="utf-8", errors="replace") as source:
            for line in source:
                try:
                    row = json.loads(line)
                    if isinstance(row, dict):
                        yield row
                except (ValueError, RecursionError):
                    continue
    except OSError:
        return


def quota_snapshot(raw, at, now):
    result = {
        "snapshot_at": local_time(at), "age_seconds": max(0, now - at),
        "plan_type": raw.get("plan_type"),
    }
    for name in ("primary", "secondary"):
        bucket = raw.get(name)
        if not isinstance(bucket, dict):
            result[name] = None
            continue
        used = number(bucket.get("used_percent"))
        reset = timestamp(bucket.get("resets_at"))
        result[name] = {
            "used_percent": used,
            "remaining_percent": 100 - used if used is not None else None,
            "window_minutes": number(bucket.get("window_minutes")),
            "resets_at": local_time(reset) if reset is not None else None,
            "reset_in_seconds": max(0, reset - now) if reset is not None else None,
        }
    return result


def cache_timestamp(value):
    numeric = number(value)
    return timestamp(numeric / 1000 if numeric is not None and numeric > 100_000_000_000 else value)


def claude_quota_snapshot(data, at, now):
    if at is None:
        return None
    raw = {}
    for name, prefix, minutes in (("primary", "fiveHour", 300), ("secondary", "weekly", 10080)):
        percent = data.get(prefix + "Percent")
        reset = cache_timestamp(data.get(prefix + "ResetsAt"))
        if isinstance(percent, bool) or not isinstance(percent, (int, float)) or reset is None or reset <= now:
            continue
        try:
            if not math.isfinite(percent):
                continue
        except OverflowError:
            continue
        raw[name] = {"used_percent": min(100, max(0, percent)), "resets_at": reset, "window_minutes": minutes}
    return quota_snapshot(raw, at, now) if raw else None


def read_claude_limits(path, now):
    try:
        with Path(path).expanduser().open(encoding="utf-8") as source:
            cache = json.load(source)
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(cache, dict) or cache.get("error") or not isinstance(cache.get("data"), dict):
        return None
    at = cache_timestamp(cache.get("lastSuccessAt"))
    if at is None:
        at = cache_timestamp(cache.get("timestamp"))
    return claude_quota_snapshot(cache["data"], at, now)


def read_claude_rate_limits(path, now):
    try:
        with Path(path).expanduser().open(encoding="utf-8") as source:
            cache = json.load(source)
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(cache, dict):
        return None
    data = {}
    for name, prefix in (("five_hour", "fiveHour"), ("seven_day", "weekly")):
        window = cache.get(name)
        if isinstance(window, dict):
            data[prefix + "Percent"] = window.get("used_percentage")
            data[prefix + "ResetsAt"] = window.get("resets_at")
    return claude_quota_snapshot(data, cache_timestamp(cache.get("captured_at")), now)


def collect_usage(claude_dir=None, codex_dir=None, now=None, gemini_dir=None, opencode_dir=None, pi_dir=None,
                  claude_usage_cache=None, claude_rate_cache=None):
    now = time.time() if now is None else now
    claude_dir = claude_dir or os.environ.get("CLAUDE_DIR", "~/.claude/projects")
    codex_dir = codex_dir or os.environ.get("CODEX_DIR", "~/.codex/sessions")
    gemini_dir = gemini_dir or os.environ.get("GEMINI_DIR", "~/.gemini/tmp")
    opencode_dir = opencode_dir or os.environ.get("OPENCODE_DIR", "~/.local/share/opencode")
    pi_dir = pi_dir or os.environ.get("PI_DIR", "~/.pi/agent/sessions")
    claude_usage_cache = claude_usage_cache or os.environ.get(
        "CLAUDE_USAGE_CACHE", "~/.claude/plugins/oh-my-claudecode/.usage-cache-anthropic.json")
    claude_rate_cache = claude_rate_cache or claude_rate_cache_path()
    midnight = datetime.fromtimestamp(now).replace(hour=0, minute=0, second=0, microsecond=0)
    starts = {"5h": now - 5 * 3600, "today": midnight.timestamp(), "7d": now - 7 * 86400}
    windows = {
        name: {"since": local_time(start),
               "claude": dict.fromkeys(CLAUDE_FIELDS, 0),
               "codex": dict.fromkeys(CODEX_FIELDS, 0),
               "gemini": dict.fromkeys(GEMINI_FIELDS, 0),
               "opencode": dict.fromkeys(OPENCODE_FIELDS, 0),
               "pi": dict.fromkeys((*PI_FIELDS, "cost_usd"), 0)}
        for name, start in starts.items()
    }

    available = set()
    present = set()
    models = {agent: {} for agent in AGENT_ICONS}

    def add(agent, at, usage, model=None):
        if not usage:
            return
        for name, start in starts.items():
            if start <= at <= now:
                available.add(agent)
                for field, count in usage.items():
                    windows[name][agent][field] += count
        if starts["7d"] <= at <= now and isinstance(model, str) and model:
            totals = models[agent].setdefault(model, dict.fromkeys(windows["7d"][agent], 0))
            for field, count in usage.items():
                totals[field] += count

    messages = {}
    for path, modified in log_files(claude_dir):
        present.add("claude")
        if modified < now - 8 * 86400:
            continue
        for row in records(path):
            at = timestamp(row.get("timestamp"))
            message = row.get("message")
            if at is None or at > now or not isinstance(message, dict):
                continue
            identity, raw = message.get("id"), message.get("usage")
            if not isinstance(identity, str) or not identity or not isinstance(raw, dict):
                continue
            usage = {field: number(raw.get(key)) for field, key in CLAUDE_FIELDS.items()}
            if all(value is None for value in usage.values()):
                continue
            usage = {field: value or 0 for field, value in usage.items()}
            previous = messages.get(identity)
            if previous is None or (at, sum(usage.values())) > (previous[0], sum(previous[1].values())):
                messages[identity] = (at, usage, message.get("model"))
    for at, usage, model in messages.values():
        add("claude", at, usage, model)

    latest = None
    for path, modified in log_files(codex_dir):
        present.add("codex")
        if modified < now - 8 * 86400:
            continue
        events = []
        for row in records(path):
            payload, at = row.get("payload"), timestamp(row.get("timestamp"))
            if at is not None and at <= now and isinstance(payload, dict):
                info = payload.get("info")
                model = payload.get("model") or (info.get("model") if isinstance(info, dict) else None)
                if payload.get("type") == "token_count" or isinstance(model, str):
                    events.append((at, payload, model))
        events.sort(key=lambda event: event[0])
        previous = dict.fromkeys(CODEX_FIELDS, 0)
        current_model = None
        for at, payload, model in events:
            if isinstance(model, str) and model:
                current_model = model
            if payload.get("type") != "token_count":
                continue
            limits = payload.get("rate_limits")
            if isinstance(limits, dict) and (latest is None or at > latest[0]):
                latest = (at, limits)
            info = payload.get("info")
            raw = info.get("total_token_usage") if isinstance(info, dict) else None
            if not isinstance(raw, dict):
                continue
            delta = {}
            for field in CODEX_FIELDS:
                count = number(raw.get(field))
                if count is not None:
                    delta[field] = max(0, count - previous[field])
                    previous[field] = count
            add("codex", at, delta, current_model)

    messages = {}
    for path, modified in log_files(gemini_dir, "session-*.json"):
        present.add("gemini")
        if modified < now - 8 * 86400:
            continue
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError):
            continue
        rows = document.get("messages") if isinstance(document, dict) else None
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, dict) or row.get("type") != "gemini":
                continue
            at, identity, raw = timestamp(row.get("timestamp")), row.get("id"), row.get("tokens")
            if (at is None or at > now or not isinstance(identity, str) or not identity
                    or not isinstance(raw, dict)):
                continue
            usage = {field: number(raw.get(key)) for field, key in GEMINI_FIELDS.items()}
            if all(value is None for value in usage.values()):
                continue
            usage = {field: value or 0 for field, value in usage.items()}
            previous = messages.get(identity)
            if previous is None or (at, sum(usage.values())) > (previous[0], sum(previous[1].values())):
                messages[identity] = (at, usage, row.get("model"))
    for at, usage, model in messages.values():
        add("gemini", at, usage, model)

    database = Path(opencode_dir).expanduser().resolve() / "opencode.db"
    try:
        if database.is_file():
            present.add("opencode")
        with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=0.1)) as connection:
            rows = connection.execute(
                "SELECT time_created, data FROM message WHERE time_created >= ? AND time_created <= ?",
                (int(starts["7d"] * 1000), int(now * 1000)),
            )
            for created, raw in rows:
                created = number(created)
                if created is None:
                    continue
                try:
                    message = json.loads(raw)
                except (ValueError, TypeError, RecursionError):
                    continue
                if not isinstance(message, dict) or message.get("role") != "assistant":
                    continue
                tokens = message.get("tokens")
                tokens = tokens if isinstance(tokens, dict) else {}
                cache = tokens.get("cache")
                cache = cache if isinstance(cache, dict) else {}
                usage = {
                    "input_tokens": number(tokens.get("input")),
                    "output_tokens": number(tokens.get("output")),
                    "reasoning_output_tokens": number(tokens.get("reasoning")),
                    "cache_read": number(cache.get("read")),
                    "cache_write": number(cache.get("write")),
                    "cost_usd": number(message.get("cost")),
                }
                if any(value is not None for value in usage.values()):
                    add("opencode", created / 1000, {key: value or 0 for key, value in usage.items()}, message.get("modelID"))
    except (sqlite3.Error, OSError, ValueError):
        pass

    messages = {}
    for path, modified in log_files(pi_dir):
        present.add("pi")
        if modified < now - 8 * 86400:
            continue
        for row in records(path):
            message = row.get("message")
            if row.get("type") != "message" or not isinstance(message, dict) or message.get("role") != "assistant":
                continue
            milliseconds = number(message.get("timestamp"))
            at = timestamp(milliseconds / 1000) if milliseconds is not None else timestamp(row.get("timestamp"))
            identity, raw = row.get("id"), message.get("usage")
            if (at is None or at > now or not isinstance(identity, str) or not identity
                    or not isinstance(raw, dict)):
                continue
            usage = {field: number(raw.get(key)) for field, key in PI_FIELDS.items()}
            cost = raw.get("cost")
            usage["cost_usd"] = number(cost.get("total")) if isinstance(cost, dict) else None
            if all(value is None for value in usage.values()):
                continue
            usage = {field: value or 0 for field, value in usage.items()}
            previous = messages.get(identity)
            if previous is None or (at, sum(usage.values())) > (previous[0], sum(previous[1].values())):
                messages[identity] = (at, usage, message.get("model"))
    for at, usage, model in messages.values():
        add("pi", at, usage, model)
    if latest:
        available.add("codex")
    candidates = [limits for limits in (read_claude_limits(claude_usage_cache, now),
                  read_claude_rate_limits(claude_rate_cache, now)) if limits]
    claude_limits = min(candidates, key=lambda limits: limits["age_seconds"]) if candidates else None
    if claude_limits:
        available.add("claude")
    return {
        "generated_at": local_time(now), "windows": windows,
        "models": models,
        "codex_rate_limits": quota_snapshot(latest[1], latest[0], now) if latest else None,
        "claude_rate_limits": claude_limits,
        "status": {agent: "ok" if agent in available else
                   "no usage in last 7d" if agent in present else "no local data" for agent in AGENT_ICONS},
    }


def compact(value):
    for scale, suffix in ((1_000_000_000, "B"), (1_000_000, "M"), (1000, "K")):
        if value >= scale:
            return f"{value / scale:.1f}{suffix}"
    return str(int(value))


def duration(seconds):
    if seconds is None:
        return "unknown"
    minutes = int(seconds) // 60
    if minutes >= 1440:
        return f"{minutes // 1440}d {minutes % 1440 // 60}h"
    if minutes >= 60:
        return f"{minutes // 60}h {minutes % 60}m"
    return f"{minutes}m"


def bar(ratio, width):
    used = max(1, int(min(ratio, 1) * width + 0.5)) if ratio > 0 else 0
    return "█" * used + "░" * (width - used)


def token_metric(agent, usage):
    if agent != "claude" and usage.get("total_tokens"):
        return "total", usage["total_tokens"]
    return "out", usage["output_tokens"]


def live_monitor_items():
    return [
        {"id": "live-float", "title": "Open live monitor (floating)", "icon": "terminal"},
        {"id": "live-split", "title": "Open live monitor (split)", "icon": "terminal"},
    ]


def rex_detail_items(data, agent):
    items = [{"id": "back", "title": "← Back"}]
    if agent not in AGENT_ICONS or data["status"][agent] != "ok":
        message = data["status"].get(agent, "unknown agent")
        return items + [{"id": "info", "title": f"- {message}"}]
    limits = data.get(f"{agent}_rate_limits")
    if limits:
        for key, label in (("primary", "5h"), ("secondary", "7d")):
            bucket = limits[key]
            if bucket is None or bucket["used_percent"] is None:
                continue
            used = bucket["used_percent"]
            reset = bucket["resets_at"]
            clock = reset.split("T")[1][:5] if reset else "unknown"
            remaining = duration(bucket["reset_in_seconds"]).replace(" ", "")
            age = duration(limits["age_seconds"]).replace(" ", "")
            items.append({
                "id": f"limit-{label}", "title": f"- {label} limit  {bar(used / 100, 5)} {used:g}% used",
                "subtitle": f"resets {clock} (in {remaining}) · {bucket['remaining_percent']:g}% left · snapshot {age} old",
            })
    labels = {
        "input_tokens": "in", "output_tokens": "out", "cache_create": "cache write",
        "cache_read": "cache read", "cache_write": "cache write", "cached_input_tokens": "cached input",
        "reasoning_output_tokens": "reasoning", "total_tokens": "total", "cached_tokens": "cached",
        "thoughts_tokens": "thoughts", "cost_usd": "cost",
    }
    _, baseline = token_metric(agent, data["windows"]["7d"][agent])
    for name, window in data["windows"].items():
        usage = window[agent]
        metric, value = token_metric(agent, usage)
        subtitle = " · ".join(f"{labels[field]} ${count:.2f}" if field == "cost_usd"
                              else f"{labels[field]} {compact(count)}" for field, count in usage.items())
        items.append({
            "id": f"usage-{name}",
            "title": f"- {name}  {bar(value / baseline if baseline else 0, 5)} {metric} {compact(value)}",
            "subtitle": subtitle,
        })
    ranked = sorted(data["models"][agent].items(), key=lambda item: (-token_metric(agent, item[1])[1], item[0]))[:5]
    peak = token_metric(agent, ranked[0][1])[1] if ranked else 0
    for model, usage in ranked:
        metric, value = token_metric(agent, usage)
        items.append({"id": f"model-{model}", "title": f"- model {model}  {bar(value / peak if peak else 0, 5)} {compact(value)}",
                      "subtitle": f"7d {metric}"})
    items.extend(live_monitor_items())
    return items


def rex_items(data, agent=None):
    if agent is not None:
        return rex_detail_items(data, agent)
    items = []
    for agent, icon in AGENT_ICONS.items():
        if data["status"][agent] != "ok":
            continue
        values = {name: token_metric(agent, window[agent])[1] for name, window in data["windows"].items()}
        title = f"{agent.title()}  5h {compact(values['5h'])} · 7d {compact(values['7d'])}"
        subtitle = f"today {compact(values['today'])}"
        limits = data.get(f"{agent}_rate_limits")
        if limits:
            quotas, reset = [], None
            for key, label in (("primary", "5h"), ("secondary", "7d")):
                bucket = limits[key]
                if bucket is None or bucket["used_percent"] is None:
                    continue
                used = bucket["used_percent"]
                quotas.append(f"{label} {used:g}%")
                reset = reset or bucket["resets_at"]
            if quotas:
                title = agent.title() + "  " + " · ".join(quotas)
            if reset:
                subtitle += f" · resets {reset.split('T')[1][:5]}"
            if limits["age_seconds"] > 30 * 60:
                subtitle += f" · snapshot {int(limits['age_seconds'] // 60)}m old"
        if agent in ("opencode", "pi"):
            subtitle += f" · ${data['windows']['today'][agent]['cost_usd']:.2f}"
        items.append({"id": agent, "title": title, "subtitle": subtitle, "icon": icon})
    items.append({"id": "refresh", "title": "Refresh", "icon": "gear"})
    items.extend(live_monitor_items())
    return items


def render_compact(data, theme=THEMES["mono"]):
    reset = "\033[0m" if theme["title"] else ""
    print(f"{theme['title']}Usage {data['generated_at'].split('T')[1][:5]}{reset}")
    for agent in AGENT_ICONS:
        if data["status"][agent] != "ok":
            continue
        print(f"{theme['title']}{agent.title()}{reset}")
        limits = data.get(f"{agent}_rate_limits")
        if limits:
            print(f"{theme['dim']}  snapshot {limits['snapshot_at'].split('T')[1][:5]} ({duration(limits['age_seconds'])} old){reset}")
            for key, label in (("primary", "5h"), ("secondary", "7d")):
                bucket = limits[key]
                if bucket is not None and bucket["remaining_percent"] is not None:
                    tail = f"{bucket['used_percent']:g}% used/{bucket['remaining_percent']:g}% left"
                    ratio = bucket['used_percent'] / 100
                    prefix, share = f"  - {label + ' lim':<6}", bar(ratio, 10)
                    if len(f"{prefix} {share} {tail}") > 34:
                        share = bar(ratio, 5)
                    shade = theme["ok" if ratio < 0.5 else "warn" if ratio < 0.8 else "crit"]
                    print(f"{theme['label']}{prefix}{reset} {shade}{share}{reset} {theme['value']}{tail}{reset}")
        for name, window in data["windows"].items():
            usage = window[agent]
            metric, value = token_metric(agent, usage)
            _, baseline = token_metric(agent, data["windows"]["7d"][agent])
            ratio = value / baseline if baseline else 0
            tail = f"{metric} {compact(value)}"
            if "cost_usd" in usage:
                tail += f" ${usage['cost_usd']:.2f}"
            prefix, share = f"  - {name:<6}", bar(ratio, 10)
            if len(f"{prefix} {share} {tail}") > 34:
                share = bar(ratio, 5)
            print(f"{theme['label']}{prefix}{reset} {theme['value']}{share}{reset} {theme['value']}{tail}{reset}")
        print()


def render(data, theme=THEMES["mono"]):
    if shutil.get_terminal_size().columns < 8 + 12 + 13 * len(OPENCODE_FIELDS):
        render_compact(data, theme)
        return
    reset = "\033[0m" if theme["title"] else ""
    print(f"{theme['title']}Local usage · {data['generated_at']}{reset}")
    for agent, fields, labels in (
        ("claude", tuple(CLAUDE_FIELDS), ("Input", "Output", "Cache write", "Cache read")),
        ("codex", CODEX_FIELDS, ("Input", "Output", "Cached input", "Reasoning", "Total")),
        ("gemini", tuple(GEMINI_FIELDS), ("Input", "Output", "Cached", "Thoughts", "Total")),
        ("opencode", OPENCODE_FIELDS, ("Input", "Output", "Reasoning", "Cache read", "Cache write", "Cost USD")),
        ("pi", (*PI_FIELDS, "cost_usd"), ("Input", "Output", "Cache read", "Cache write", "Total", "Cost USD")),
    ):
        if data["status"][agent] != "ok":
            continue
        print(f"\n{theme['title']}{agent.title()} tokens{reset}")
        print(theme['label'] + f"{'Window':<8}{'7d share':>12}" + "".join(f"{label:>13}" for label in labels) + reset)
        for name, window in data["windows"].items():
            values = [f"${window[agent][field]:.2f}" if field == "cost_usd" else compact(window[agent][field])
                      for field in fields]
            _, value = token_metric(agent, window[agent])
            _, baseline = token_metric(agent, data["windows"]["7d"][agent])
            ratio = value / baseline if baseline else 0
            share = bar(ratio, 10)
            print(f"{theme['label']}{name:<8}{reset}{theme['value']}{share:>12}{reset}"
                  + theme['value'] + "".join(f"{value:>13}" for value in values) + reset)
        limits = data.get(f"{agent}_rate_limits")
        if limits:
            print(f"{theme['dim']}Snapshot {limits['snapshot_at']} ({duration(limits['age_seconds'])} old){reset}")
            for key, label in (("primary", "5h"), ("secondary", "7d")):
                bucket = limits[key]
                if bucket is None or bucket["used_percent"] is None:
                    continue
                ratio = bucket['used_percent'] / 100
                shade = theme["ok" if ratio < 0.5 else "warn" if ratio < 0.8 else "crit"]
                print(f"{theme['label']}  - {label:<5} limit{reset} {shade}{bar(ratio, 10)}{reset} "
                      f"{theme['value']}{bucket['used_percent']:g}% used / "
                      f"{bucket['remaining_percent']:g}% remaining · resets {bucket['resets_at'] or 'unknown'} "
                      f"(in {duration(bucket['reset_in_seconds'])}){reset}")


def positive_seconds(value):
    try:
        result = float(value)
        if math.isfinite(result) and result > 0:
            return result
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("watch interval must be a positive number")


def monitor_label(data):
    parts = []
    for agent in AGENT_ICONS:
        if data["status"][agent] != "ok":
            continue
        limits = data.get(f"{agent}_rate_limits")
        primary = limits.get("primary") if limits else None
        if primary is not None and primary["used_percent"] is not None:
            value = f"{primary['used_percent']:g}%"
        else:
            value = compact(token_metric(agent, data["windows"]["5h"][agent])[1])
        parts.append(f"{agent.title()} 5h {value}")
    label = " · ".join(parts) or "Agent Usage"
    return "".join(character for character in label if character.isprintable())[:128]


def update_monitor_label(data, previous):
    block = os.environ.get("REX_BLOCK")
    if not block:
        return previous
    label = monitor_label(data)
    if label != previous:
        try:
            subprocess.run([
                "rex", "--autostart=false", "--timeout", "1s", "do", "-e",
                "return rex.session.set_block_label{block_id=rex.args.block,label=rex.args.label}",
                "--args", json.dumps({"block": block, "label": label}),
            ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2)
        except (OSError, subprocess.TimeoutExpired):
            pass
    return label


def watch_key(key):
    return {"q": "quit", "r": "refresh"}.get(key)


@contextmanager
def watch_terminal():
    descriptor, settings = None, None
    handlers = {signum: signal.getsignal(signum) for signum in (signal.SIGINT, signal.SIGTERM)}

    def stop(signum, frame):
        raise KeyboardInterrupt

    try:
        for signum in handlers:
            signal.signal(signum, stop)
        if sys.stdin.isatty():
            descriptor = sys.stdin.fileno()
            settings = termios.tcgetattr(descriptor)
            tty.setcbreak(descriptor)
        yield descriptor
    finally:
        try:
            if settings is not None:
                termios.tcsetattr(descriptor, termios.TCSADRAIN, settings)
        except (OSError, termios.error):
            pass
        finally:
            for signum, handler in handlers.items():
                signal.signal(signum, handler)


def wait_watch_key(descriptor, seconds):
    deadline = time.monotonic() + seconds
    while True:
        remaining = max(0, deadline - time.monotonic())
        if descriptor is None:
            time.sleep(remaining)
            return "refresh"
        ready, _, _ = select.select([descriptor], [], [], remaining)
        if not ready:
            return "refresh"
        key = os.read(descriptor, 1)
        if not key:
            return "quit"
        action = watch_key(key.decode("ascii", errors="ignore"))
        if action:
            return action


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--json", action="store_true", help="print raw counts and quota as JSON")
    output.add_argument("--rex-items", action="store_true", help="print usage as Rex picker items JSON")
    parser.add_argument("--agent", metavar="ID", help="show agent details with --rex-items")
    parser.add_argument("--watch", type=positive_seconds, metavar="N", help="refresh every N seconds")
    parser.add_argument("--theme", default="default", metavar="NAME", help="color theme: default, ocean, mono")
    args = parser.parse_args()
    if args.agent is not None and not args.rex_items:
        parser.error("--agent requires --rex-items")
    theme = THEMES.get(args.theme, THEMES["default"]) if sys.stdout.isatty() and "NO_COLOR" not in os.environ else THEMES["mono"]
    previous_label = None
    try:
        with (watch_terminal() if args.watch else nullcontext(None)) as descriptor:
            while True:
                data = collect_usage()
                if args.watch:
                    print("\033[2J\033[H", end="", flush=True)
                if args.rex_items:
                    print(json.dumps(rex_items(data, args.agent), ensure_ascii=False, indent=2), flush=True)
                elif args.json:
                    print(json.dumps(data, ensure_ascii=False, indent=2), flush=True)
                else:
                    render(data, theme)
                if args.watch is None:
                    break
                previous_label = update_monitor_label(data, previous_label)
                if not args.json and not args.rex_items:
                    reset = "\033[0m" if theme["dim"] else ""
                    print(f"{theme['dim']}q close · r refresh · auto {args.watch:g}s{reset}", flush=True)
                if wait_watch_key(descriptor, args.watch) == "quit":
                    break
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
