# Installation Guide

[English](INSTALL.md) | [日本語](INSTALL.ja.md) | [한국어](INSTALL.ko.md)

Installation, configuration, and removal on macOS. See [README.md](README.md) for features and examples. The plugin follows the [Rex plugin registry](https://rexpluginmarketplace.com/) layout, so it can also be installed with [rexpkg](https://github.com/bedirhangull/rexpkg).

## Prerequisites

- macOS, Rex 1.0.1 or later with `rex.ui.pick`, and `python3`. No Python packages are needed.
- Claude limit percentages can come from the **statusline tap** below or an existing **oh-my-claudecode HUD** cache. OMC is optional; Claude token usage remains available without either source.

```sh
uname -s
rex --version 2>/dev/null || rex version
python3 --version
```

`uname -s` should return `Darwin`. Rex 1.0.1 uses `rex version` rather than `--version`, so the command above handles both forms.

## Installation

With [rexpkg](https://github.com/bedirhangull/rexpkg), one command does everything:

```sh
rexpkg install agent-usage
```

Manually: clone the repository into `~/.config/rex/plugins/agent-usage`, add one line to `~/.config/rex/init.lua`, and reload. Omit `key` to bind no shortcut; the action is always in the command palette.

```sh
git clone https://github.com/BertiKarsunke/rex-cc-codex-monitor "$HOME/.config/rex/plugins/agent-usage"
```

```lua
-- ~/.config/rex/init.lua
require("plugins.agent-usage").setup{ key = "shift+cmd+u" }
```

```sh
rex config check
rex config reload
```

## Verify the Installation

```sh
rex actions | grep agent_usage
python3 "$HOME/.config/rex/plugins/agent-usage/agent_usage.py"
```

Adjust the Python command if you installed elsewhere. Open the summary with `Shift+Cmd+U` or **Agent Usage Monitor** in the Rex command palette. Select an agent for details; **← Back** returns to the summary. **Open live monitor (floating)** opens a floating window; **Open live monitor (split)** opens below the current pane. Both refresh every 30 seconds; use `q` to close and `r` to refresh immediately.

## Claude Limits (Optional)

If you already use OMC HUD, the collector reads its local cache automatically; no configuration change is needed. Without OMC, the tap can capture Claude Code's [official statusline input](https://code.claude.com/docs/en/statusline). This works after the first API response in subscriptions and other environments that provide `rate_limits`. The 5-hour and weekly windows may be absent independently.

The examples below show how to add or edit **only the statusLine key** in `~/.claude/settings.json` manually. Keep other settings intact. If `statusLine` already exists, save its original value so you can restore it. The installation commands do not modify this file.

If there is no existing `statusLine`:

```json
{
  "statusLine": {
    "type": "command",
    "command": "python3 \"$HOME/.config/rex/plugins/agent-usage/claude_statusline_tap.py\""
  }
}
```

For an existing command, wrap it as `python3 <repo>/claude_statusline_tap.py -- <original command>`. Replace the `node ...` portion below with your original command, preserving JSON and shell quoting.

```json
{
  "statusLine": {
    "type": "command",
    "command": "python3 \"$HOME/.config/rex/plugins/agent-usage/claude_statusline_tap.py\" -- 'node \"${HOME}/path/to/existing-hud.mjs\"'"
  }
}
```

If everything after `--` is a single argument, the tap runs it through `sh -c`, preserving shell expansions such as `${...}`. Multiple arguments are executed as argv. It forwards the original stdin, stdout, and exit status; cache-write or JSON errors do not prevent the existing command from running. With no original command, it prints a short Claude limits line.

The default cache is `${XDG_CACHE_HOME:-~/.cache}/agent-usage/claude-rate-limits.json`; override the file path with `CLAUDE_RATE_CACHE`. It stores only the capture time and each window's `used_percentage` and `resets_at`, not account information, sessions, or the original JSON. New directories use 0700, files use 0600, and files are replaced atomically. If the existing parent directory is not 0700, the tap skips writing rather than changing its permissions, so use a dedicated private cache directory.

When both OMC and tap caches exist, the newest valid snapshot is used. The tap updates only while Claude Code is running and invokes the statusline command. It does not write a new cache when limit input is absent.

To revert, restore the original `statusLine` value. If none existed, remove only the `statusLine` key you added. To remove the tap cache too, optionally run the command below. It does not remove the OMC cache.

```sh
rm -f "${CLAUDE_RATE_CACHE:-${XDG_CACHE_HOME:-$HOME/.cache}/agent-usage/claude-rate-limits.json}"
```

## Configuration

### Keyboard Shortcut

Pass `key` to `setup`, then run `rex config reload`. Without `key`, no shortcut is bound.

```lua
require("plugins.agent-usage").setup{ key = "shift+cmd+u" }
```

### Data Paths

These are the defaults. Set only the entries you need to change.

```sh
export CLAUDE_DIR="$HOME/.claude/projects"
export CODEX_DIR="$HOME/.codex/sessions"
export GEMINI_DIR="$HOME/.gemini/tmp"
export OPENCODE_DIR="$HOME/.local/share/opencode"
export PI_DIR="$HOME/.pi/agent/sessions"
export CLAUDE_USAGE_CACHE="$HOME/.claude/plugins/oh-my-claudecode/.usage-cache-anthropic.json"
export CLAUDE_RATE_CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/agent-usage/claude-rate-limits.json"
```

`CLAUDE_USAGE_CACHE` and `CLAUDE_RATE_CACHE` are file paths; the other variables are root directories. `OPENCODE_DIR` points to the folder containing `opencode.db`. These `export` commands affect the CLI in the current shell. The palette and live monitor use the Rex server process's environment, so the same variables must reach that process. `rex config reload` alone does not change the server's environment.

### Monitor Placement

Choose **Open live monitor (floating)** or **Open live monitor (split)** at either palette level; no file setting is needed. Each style allows one monitor. Selecting the same style focuses its existing block, even after its label changes. Close monitors with `q` before `rex config reload`, which resets the remembered block IDs.

To customize the floating monitor, pass `float` to `setup`, then run `rex config reload`:

```lua
require("plugins.agent-usage").setup{ float = { x = 0.1, y = 0.1, w = 0.8, h = 0.8 } }
```

The x/y position and w/h size are fractions of the window (0–1). Omitted fields use defaults `{ x = 0.15, y = 0.12, w = 0.7, h = 0.6 }`. All values must be numbers, x/y must be below 1, sizes must be positive, and x+w and y+h must not exceed 1. Invalid settings log a warning and reset all four values to defaults. For example, `{ w = 0.9, h = 0.8 }` falls back because the default x plus 0.9 exceeds 1. Existing monitors keep their placement until closed with `q`.

### Live Refresh Interval

Pass `interval` (seconds) to `setup`, then run `rex config reload`. For the CLI, set the interval without editing files:

```lua
require("plugins.agent-usage").setup{ key = "shift+cmd+u", interval = 10 }
```


```sh
python3 "$HOME/.config/rex/plugins/agent-usage/agent_usage.py" --watch 10
```

### Monitor Theme

```lua
require("plugins.agent-usage").setup{ theme = "ocean" }
```

Choose `default`, `ocean`, or `mono` (no color); omitted or unknown names use `default`. For the CLI, use `python3 agent_usage.py --watch 30 --theme ocean`. Colors are disabled when stdout is not a TTY or `NO_COLOR` is set, and JSON/picker output stays uncolored. Close existing monitors, then run `rex config reload` to apply the setting.

## Updates

For a Git checkout, update from inside the repository and reload the configuration. For a copied installation, replace the project files at the same location, then reload.

```sh
(
  set -e
  cd "$HOME/.config/rex/plugins/agent-usage"
  git pull
  rex config reload
)
```

## Uninstall

Remove the `require("plugins.agent-usage")` line from `~/.config/rex/init.lua`, then delete the folder and reload.

```sh
rm -rf "$HOME/.config/rex/plugins/agent-usage"
rex config reload
```

If you configured the tap, also restore the original `statusLine` manually as described in the Claude limits section above. Logs, HUD caches, and the repository folder are not deleted.

## Troubleshooting (FAQ)

### `Usage unavailable` Appears

Check the error item's subtitle, then use the CLI to verify the Python path and file permissions.

```sh
command -v python3
python3 "$HOME/.config/rex/plugins/agent-usage/agent_usage.py" --help
ls -l "$HOME/.config/rex/plugins/agent-usage/init.lua" "$HOME/.config/rex/plugins/agent-usage/agent_usage.py"
rex config check
rex server logs -n 100
```

`rex server logs` reads logs from a local detached server started with `rex server start`. For an app-bundled server or one started by launchd, check the logs of that launcher. In the macOS Console app, you can search for the `Rex`/`rex` processes. If the CLI works but the palette fails, check that the Rex server can find `python3` and that the plugin folder is `~/.config/rex/plugins/agent-usage`.

### The Shortcut Does Not Respond or Conflicts

```sh
rex actions | grep agent_usage
rex config check
rex keymap | grep -E 'agent_usage|shift\+cmd\+u'
```

If **Agent Usage Monitor** opens from the command palette, check the key binding. Change `key` in `setup` and reload. Also check the Rex app's own shortcut settings.

### An Agent Is Missing

Agents without usage in the last seven days or a valid limit snapshot are hidden. Check the data root and environment variables of the relevant process. JSON `status` distinguishes missing files (`no local data`) from no recent records (`no usage in last 7d`). Only JSON/JSONL files modified in the last eight days are scanned.

### Claude Limit Percentages Are Missing

For OMC, check `CLAUDE_USAGE_CACHE` and HUD updates. For the tap, check `statusLine`, the first API response, `CLAUDE_RATE_CACHE`, and parent-directory permissions. Caches with errors and windows past their reset time are omitted. A valid window with a snapshot older than 30 minutes shows `snapshot Nm old`. The tap updates only while Claude Code is running. Neither method accesses the network or keychain directly.

### Palette Text Is Truncated

Level 1 shows numbers only; bars appear in details and the terminal. The palette uses a proportional font, so column alignment is not guaranteed. For more information, open agent details, **Open live monitor (floating)**, or **Open live monitor (split)**, or widen the Rex window.

License: MIT
