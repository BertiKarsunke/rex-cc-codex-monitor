-- Agent Usage: Claude Code / Codex / Gemini CLI / opencode / Pi usage in the command palette.
--
--   require("plugins.agent-usage").setup{ key = "shift+cmd+u" }
--
-- Options:
--   key       bind the "Agent Usage Monitor" action to this key (optional, no key by default)
--   interval  live monitor refresh in seconds (default 30)
--   float     window-relative x, y, w, h (defaults 0.15, 0.12, 0.7, 0.6)
--   theme     live monitor colors: default, ocean, mono (default "default")

local M = {}

local ROOT = debug.getinfo(1, "S").source:gsub("^@", ""):match("^(.*)/") or "."
local SCRIPT = ROOT .. "/agent_usage.py"
local monitors = {}

local function reuse_monitor(style)
  local monitor = monitors[style]
  if not monitor then return end
  local result, err = rex.session.list_blocks{}
  if not result then
    rex.log("warn", "agent_usage: " .. tostring(err))
    return {}
  end
  for _, block in ipairs(result.blocks or {}) do
    if block.block_id == monitor.block_id then
      local focused, focus_err = rex.session.focus_block{ block_id = monitor.block_id }
      if not focused then rex.log("warn", "agent_usage: " .. tostring(focus_err)) end
      return { block_ids = { monitor.block_id }, layer_id = monitor.layer_id }
    end
  end
  monitors[style] = nil
end

function M.setup(opts)
  opts = opts or {}
  local interval = tostring(tonumber(opts.interval) or 30)
  local bounds = { 0.15, 0.12, 0.7, 0.6 }
  local valid = opts.float == nil or type(opts.float) == "table"
  if type(opts.float) == "table" then
    for i, field in ipairs({ "x", "y", "w", "h" }) do
      if opts.float[field] ~= nil then bounds[i] = opts.float[field] end
      if type(bounds[i]) ~= "number" then valid = false end
    end
  end
  if not valid or not (
    bounds[1] >= 0 and bounds[1] < 1 and bounds[2] >= 0 and bounds[2] < 1
    and bounds[3] > 0 and bounds[3] <= 1 and bounds[4] > 0 and bounds[4] <= 1
    and bounds[1] + bounds[3] <= 1 and bounds[2] + bounds[4] <= 1
  ) then
    bounds = { 0.15, 0.12, 0.7, 0.6 }
    rex.log("warn", "agent_usage: invalid float bounds; using defaults")
  end
  rex.action{
    name = "agent_usage",
    title = "Agent Usage Monitor",
    args = { timeout = "number?" },
    run = function(ctx, args)
      local agent, style
      while true do
        local command = { "python3", SCRIPT, "--rex-items" }
        if agent then command[4], command[5] = "--agent", agent end
        local result, err = rex.exec(command)
        local items
        if result and result.ok then
          items, err = rex.json.decode(result.stdout)
        else
          err = err or (result and result.stderr) or "Could not run usage collector"
        end
        if type(items) ~= "table" then
          rex.ui.pick{
            title = "Agent Usage",
            items = {{ id = "error", title = "Usage unavailable", subtitle = tostring(err or "Invalid usage JSON") }},
            timeout = args.timeout,
          }
          return
        end
        local selected
        repeat
          selected = rex.ui.pick{
            title = agent and ("Agent Usage · " .. agent) or "Agent Usage",
            items = items,
            timeout = args.timeout,
          }
        until not agent or selected == nil or selected == "back" or selected == "live-float" or selected == "live-split"
        if selected == nil then return end
        if selected == "live-float" then style = "float"; break end
        if selected == "live-split" then style = "split"; break end
        if agent then agent = nil
        elseif selected ~= "refresh" then agent = selected end
      end
      local existing = reuse_monitor(style)
      if existing then return existing end
      local command = { "python3", SCRIPT, "--watch", interval }
      if type(opts.theme) == "string" then command[5], command[6] = "--theme", opts.theme end
      local node = rex.layout.block{
        flavor = "com.superlogical.terminal.shell",
        label = "agent-usage",
        options = { command = command },
      }
      local result, err
      if style == "float" then
        result, err = rex.session.new_layer{ bounds = bounds, focus = true, layout = node }
      else
        result, err = rex.session.new_split{
          anchor_id = ctx.block_id,
          direction = "vertical",
          side = "after",
          ratio = 0.5,
          focus = false,
          layout = node,
        }
      end
      if result == nil then
        rex.log("error", "agent_usage: " .. tostring(err))
      else
        monitors[style] = { block_id = result.block_ids[1], layer_id = result.layer_id }
      end
      return result
    end,
  }

  if opts.key then rex.bind(opts.key, "agent_usage") end
end

return M
