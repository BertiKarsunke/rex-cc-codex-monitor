# Installation Guide

[English](INSTALL.md) | [日本語](INSTALL.ja.md) | [한국어](INSTALL.ko.md)

Installation, configuration, and removal on macOS. See [README.md](README.md) for features and examples. The repository can live anywhere: Lua follows its symlink to find the Python script automatically.

## Prerequisites

- macOS, Rex 1.0.1 or later with `rex.ui.pick`, and `python3`. No Python packages are needed.
- Claude limit percentages can come from the **statusline tap** below or an existing **oh-my-claudecode HUD** cache. OMC is optional; Claude token usage remains available without either source.

```sh
uname -s
rex --version 2>/dev/null || rex version
python3 --version
```

`uname -s` should return `Darwin`. Rex 1.0.1 uses `rex version` rather than `--version`, so the command above handles both forms.

## Get the Files

Replace the URL placeholder below with the actual repository URL. If you already have the folder, copy it to your preferred location and continue.

```sh
mkdir -p "$HOME/tools"
git clone '실제-저장소-URL' "$HOME/tools/rex-agent-usage"
```

The examples use `~/tools/rex-agent-usage`. For a different location, change `rex_usage_repo` in each block or the repository path in individual commands. No Python path constants need editing.

## Installation

Run the entire block. It preserves `init.lua` and appends only the required line. If a `pcall(require, ...)` line for the same module exists, it is not added again. An existing file with the same name or a symlink pointing elsewhere stops installation instead of being overwritten.

```sh
(
  set -e
  rex_usage_repo="$HOME/tools/rex-agent-usage"
  rex_usage_link="$HOME/.config/rex/agent_usage.lua"
  rex_usage_init="$HOME/.config/rex/init.lua"
  test -f "$rex_usage_repo/agent_usage.py"
  test -f "$rex_usage_repo/claude_statusline_tap.py"
  test -f "$rex_usage_repo/rex/agent_usage.lua"
  mkdir -p "$HOME/.config/rex"
  if [ -e "$rex_usage_link" ] || [ -L "$rex_usage_link" ]; then
    if [ ! -L "$rex_usage_link" ] || [ "$(readlink "$rex_usage_link")" != "$rex_usage_repo/rex/agent_usage.lua" ]; then
      printf '%s\n' 'agent_usage.lua가 이미 있습니다. 기존 파일 또는 링크를 확인하세요.' >&2
      exit 1
    fi
  fi
  ln -sf "$rex_usage_repo/rex/agent_usage.lua" "$rex_usage_link"
  grep -Eq "^[[:space:]]*pcall[[:space:]]*[(][[:space:]]*require[[:space:]]*,[[:space:]]*['\"]agent_usage['\"][[:space:]]*[)]" "$rex_usage_init" 2>/dev/null ||
    printf '\npcall(require, "agent_usage")\n' >> "$rex_usage_init"
  rex config check
  rex config reload
)
```

## Verify the Installation

```sh
rex actions | grep agent_usage
python3 "$HOME/tools/rex-agent-usage/agent_usage.py"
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
    "command": "python3 \"$HOME/tools/rex-agent-usage/claude_statusline_tap.py\""
  }
}
```

For an existing command, wrap it as `python3 <repo>/claude_statusline_tap.py -- <기존 command>`. Replace the `node ...` portion below with your original command, preserving JSON and shell quoting.

```json
{
  "statusLine": {
    "type": "command",
    "command": "python3 \"$HOME/tools/rex-agent-usage/claude_statusline_tap.py\" -- 'node \"${HOME}/path/to/existing-hud.mjs\"'"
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

Change the first argument on the last line of `rex/agent_usage.lua`, then run `rex config reload`.

```lua
rex.bind("shift+cmd+u", "agent_usage")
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

### Live Refresh Interval

In `rex/agent_usage.lua`, change `30` in `"--watch", "30"` inside `options.command` to the desired number of seconds, then run `rex config reload`. For the CLI, set the interval without editing files:

```sh
python3 "$HOME/tools/rex-agent-usage/agent_usage.py" --watch 10
```

## Updates

For a Git checkout, update from inside the repository and reload the configuration. For a copied installation, replace the project files at the same location, then reload.

```sh
(
  set -e
  cd "$HOME/tools/rex-agent-usage"
  git pull
  rex config reload
)
```

## Uninstall

Remove only the symlink you created and the standalone `pcall(require, "agent_usage")` line in `init.lua`. The `sed -i ''` syntax below is for macOS BSD sed. If the call shares a line with other code, remove just that call manually.

```sh
(
  set -e
  rex_usage_link="$HOME/.config/rex/agent_usage.lua"
  rex_usage_init="$HOME/.config/rex/init.lua"
  if [ -L "$rex_usage_link" ]; then rm "$rex_usage_link"; fi
  if [ -f "$rex_usage_init" ]; then
    sed -i '' -E "/^[[:space:]]*pcall[[:space:]]*[(][[:space:]]*require[[:space:]]*,[[:space:]]*['\"]agent_usage['\"][[:space:]]*[)][[:space:]]*;?[[:space:]]*$/d" "$rex_usage_init"
  fi
  rex config reload
)
```

If you configured the tap, also restore the original `statusLine` manually as described in the Claude limits section above. Logs, HUD caches, and the repository folder are not deleted.

## Troubleshooting (FAQ)

### `Usage unavailable` Appears

Check the error item's subtitle, then use the CLI to verify the Python path and file permissions.

```sh
command -v python3
python3 "$HOME/tools/rex-agent-usage/agent_usage.py" --help
ls -l "$HOME/.config/rex/agent_usage.lua" "$HOME/tools/rex-agent-usage/agent_usage.py"
rex config check
rex server logs -n 100
```

`rex server logs` reads logs from a local detached server started with `rex server start`. For an app-bundled server or one started by launchd, check the logs of that launcher. In the macOS Console app, you can search for the `Rex`/`rex` processes. If the CLI works but the palette fails, check that the Rex server can find `python3` and that the symlink points to the current repository.

### The Shortcut Does Not Respond or Conflicts

```sh
rex actions | grep agent_usage
rex config check
rex keymap | grep -E 'agent_usage|shift\+cmd\+u'
```

If **Agent Usage Monitor** opens from the command palette, check the key binding. Change the key in Lua's `rex.bind` and reload. Also check the Rex app's own shortcut settings.

### An Agent Is Missing

Agents without usage in the last seven days or a valid limit snapshot are hidden. Check the data root and environment variables of the relevant process. JSON `status` distinguishes missing files (`no local data`) from no recent records (`no usage in last 7d`). Only JSON/JSONL files modified in the last eight days are scanned.

### Claude Limit Percentages Are Missing

For OMC, check `CLAUDE_USAGE_CACHE` and HUD updates. For the tap, check `statusLine`, the first API response, `CLAUDE_RATE_CACHE`, and parent-directory permissions. Caches with errors and windows past their reset time are omitted. A valid window with a snapshot older than 30 minutes shows `snapshot Nm old`. The tap updates only while Claude Code is running. Neither method accesses the network or keychain directly.

### Palette Text Is Truncated

Level 1 shows numbers only; bars appear in details and the terminal. The palette uses a proportional font, so column alignment is not guaranteed. For more information, open agent details, **Open live monitor (floating)**, or **Open live monitor (split)**, or widen the Rex window.

License: MIT
