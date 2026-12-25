# Agent Usage for Rex

[English](README.md) | [日本語](README.ja.md) | [한국어](README.ko.md)

View local usage and limits for Claude Code, Codex, Gemini CLI, opencode, and Pi in Rex. Use the command palette (`rex.ui.pick`) or a live terminal monitor. The collector opens local logs read-only and makes no external network requests.

## Requirements

- macOS
- Rex 1.0.1 or later with Custom UI support (`rex.ui.pick`)
- `python3`: standard library only; no packages to install

## Quick Start (Install)

1. `rexpkg install agent-usage`, or clone the repository into `~/.config/rex/plugins/agent-usage`.
2. Add `require("plugins.agent-usage").setup{ key = "shift+cmd+u" }` to `~/.config/rex/init.lua` (rexpkg does this for you; add `key` for a shortcut).
3. Run `rex config reload`, then press `Shift+Cmd+U` or run **Agent Usage Monitor** from the command palette.

Install guide: [INSTALL.md](INSTALL.md)

## Examples

All numbers, times, and model names below are examples, not actual account values.

Level 1 command palette:

```text
Claude  5h 34% · 7d 8%
  today 33.8K · resets 16:12
Codex  5h 17% · 7d 5%
  today 4.6M · resets 16:12
Refresh
Open live monitor (floating)
Open live monitor (split)
```

Level 2 Claude details:

```text
← Back
- 5h limit  ██░░░ 34% used
  resets 16:12 (in 4h12m) · 66% left · snapshot 0m old
- 7d limit  █░░░░ 8% used
- 5h  ██░░░ out 33.8K
  in 120 · out 33.8K · cache write 150.0K · cache read 5.0M
- today  ██░░░ out 33.8K
- 7d  █████ out 75.9K
- model example-model  █████ 75.9K
Open live monitor (floating)
Open live monitor (split)
```

Compact output in a narrow terminal:

```text
Usage 12:00
Claude
  snapshot 12:00 (0m old)
  - 5h lim ██░░░ 34% used/66% left
  - 7d lim █░░░░ 8% used/92% left
  - 5h     ████░░░░░░ out 33.8K
  - today  ████░░░░░░ out 33.8K
  - 7d     ██████████ out 75.9K

q close · r refresh · auto 30s
```

## Features and Usage

- Token usage for Claude Code, Codex, Gemini CLI, opencode, and Pi.
- Claude limit percentages from the statusline tap or an existing OMC HUD cache; Codex limits from local logs. OMC is optional.
- A one-line summary per agent opens level 2 details and the top five models over seven days.
- Agents without data and unavailable limit entries are hidden.
- CLI options: `--json`, `--watch N`, `--theme NAME`, `--rex-items`, and `--rex-items --agent ID`.

The palette has a level 1 summary and level 2 agent details. The summary shows one row for each agent with data.

- When limits are available, the title shows numeric 5-hour and weekly **usage percentages**. Example: `Codex  5h 34% · 7d 8%`.
- Otherwise, it shows usage for the last five hours (`5h`) and seven days (`7d`). Example: `Claude  5h 33.8K · 7d 75.9K`. The metric is output for Claude and total for other agents, falling back to output when total is unavailable.
- The subtitle shows `today` usage. Limits add a reset time and the age of snapshots older than 30 minutes; opencode and Pi also show today's cost.
- Select an agent to open its details: limits, all fields for each window, the top five models over seven days, and bars. Logs without model information are excluded from the model list. In limit bars, `█` means used and `░` means remaining. Selecting a detail row displays the same list again.
- **← Back** recollects data and returns to level 1. Level 1 **Refresh** also recollects data. Cancel at either level to exit.
- Both levels offer **Open live monitor (floating)** and **Open live monitor (split)**. The former opens a floating window; the latter opens below the current pane. Each style keeps one monitor and focuses it when selected again. Refresh is automatic every 30 seconds; `q` closes, `r` refreshes immediately, and `Ctrl+C` also exits. The pane label summarizes each active agent's 5-hour usage (limit % when available, otherwise tokens).

Customize floating monitor placement in your Rex configuration, then run `rex config reload`:

```lua
require("plugins.agent-usage").setup{ float = { x = 0.1, y = 0.1, w = 0.8, h = 0.8 } }
```

`float` values are fractions of the window (0–1): x/y position and w/h size. Omitted fields default to `{ x = 0.15, y = 0.12, w = 0.7, h = 0.6 }`. Sizes must be positive and the rectangle must fit inside the window. Invalid settings log a warning and reset all four values to defaults; for example, `{ w = 0.9, h = 0.8 }` falls back because the default x plus 0.9 exceeds 1. Close an existing floating monitor with `q` to use the new placement.

Set monitor colors with `require("plugins.agent-usage").setup{ theme = "ocean" }` or CLI `--theme ocean`. Themes are `default` (also used for unknown names), `ocean`, and `mono` (no color). Rate-limit bars use ok colors below 50%, warning colors below 80%, and critical colors at 80% or above; token share bars use the value color. Colors are disabled when stdout is not a TTY or `NO_COLOR` is set; JSON and picker items stay uncolored. Close existing monitors before reloading to apply a new theme.

You can also run the CLI from the project root.

```sh
python3 agent_usage.py
python3 agent_usage.py --json
python3 agent_usage.py --watch 30
python3 agent_usage.py --rex-items
python3 agent_usage.py --rex-items --agent codex
```

The CLI switches automatically between a wide table and compact output based on terminal width. Token bars compare each window with the same agent's `7d` usage. In compact output, `5h lim` and `7d lim` identify limit rows; `used` and `left` show usage and remaining percentages.

## Data Sources

| Agent | Default path | Aggregated fields | Limits | Environment variables |
| --- | --- | --- | --- | --- |
| Claude Code | `~/.claude/projects/**/*.jsonl` | input, output, cache creation/read | Latest valid statusline tap / OMC HUD cache snapshot | `CLAUDE_DIR`, `CLAUDE_USAGE_CACHE`, `CLAUDE_RATE_CACHE` |
| Codex | `~/.codex/sessions/**/*.jsonl` | input, output, cached input, reasoning, total | Local `rate_limits` snapshot | `CODEX_DIR` |
| Gemini CLI | `~/.gemini/tmp/**/session-*.json` | input, output, cached, thoughts, total | None | `GEMINI_DIR` |
| opencode | `~/.local/share/opencode/opencode.db` | input, output, reasoning, cache read/write, cost | None | `OPENCODE_DIR` |
| Pi | `~/.pi/agent/sessions/**/*.jsonl` | input, output, cache read/write, total, cost | None | `PI_DIR` |

The variables specify log root directories. `OPENCODE_DIR` is the directory containing `opencode.db`. Legacy opencode JSON logs are not read; the SQLite database is opened with `mode=ro`.

`CLAUDE_USAGE_CACHE` points to the OMC cache file and defaults to `~/.claude/plugins/oh-my-claudecode/.usage-cache-anthropic.json`. `CLAUDE_RATE_CACHE` points to the tap cache, defaulting to `${XDG_CACHE_HOME:-~/.cache}/agent-usage/claude-rate-limits.json`. The collector uses the newest valid snapshot from these caches without network or keychain access. See [Claude limits setup](INSTALL.md#claude-limits-optional) to configure it without OMC.

## Aggregation and Limitations

- `5h`: the last five hours; `today`: since local midnight; `7d`: the last seven days.
- Agents without data or usage in the last seven days are hidden. JSON `status` distinguishes `no local data` from `no usage in last 7d`.
- Only JSON/JSONL files modified in the last eight days are read. Malformed lines and unreadable databases are skipped.
- Codex limits come from the last `rate_limits` event snapshot, not a live server query.
- Claude limits depend on tap or OMC cache updates. The tap updates only while Claude Code is running and sends limit data to the statusline. Caches with errors and windows past their reset time are omitted. The Gemini session reader is best-effort and has not been verified against real logs on this machine.
- opencode costs are summed as logged; they are not recalculated from a price list.
- The palette does not refresh automatically: choose **Refresh**. Its proportional font means bars do not align like a table.

## Uninstall

Remove the `require("plugins.agent-usage")` line from `init.lua`, delete `~/.config/rex/plugins/agent-usage`, then reload.
See the [uninstall instructions in INSTALL.md](INSTALL.md#uninstall) for commands that preserve existing settings.

## Tests

```sh
python3 test_agent_usage.py
```

## File Structure

```text
init.lua                 # Rex plugin: action, palette, live monitor (setup{ key, interval, float, theme })
agent_usage.py           # collector, CLI, palette items
claude_statusline_tap.py # Claude statusline passthrough, captures limit fields only
test_agent_usage.py      # tests with temporary logs and read-only SQLite fixtures
README*.md               # overview and usage (en, ja, ko)
INSTALL*.md              # install, configure, update, uninstall, troubleshooting
LICENSE
```

License: MIT
