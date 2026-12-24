local SOURCE = debug.getinfo(1, "S").source:gsub("^@", "")

rex.action{
  name = "agent_usage",
  title = "Agent Usage Monitor",
  args = { timeout = "number?" },
  run = function(ctx, args)
    local path = SOURCE
    local link = rex.exec{ "readlink", path }
    if link and link.ok then
      local target = link.stdout:gsub("[\r\n]+$", "")
      if target ~= "" then
        if target:sub(1, 1) ~= "/" then target = (path:match("^(.*)/") or ".") .. "/" .. target end
        path = target
      end
    end
    local SCRIPT = (path:match("^(.*)/") or ".") .. "/../agent_usage.py"
    local agent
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
      until not agent or selected == nil or selected == "back" or selected == "live"
      if selected == nil then return end
      if selected == "live" then break end
      if agent then agent = nil
      elseif selected ~= "refresh" then agent = selected end
    end
    local node = rex.layout.block{
      flavor = "com.superlogical.terminal.shell",
      label = "agent-usage",
      options = { command = { "python3", SCRIPT, "--watch", "30" } },
    }
    local result, err = rex.session.new_split{
      anchor_id = ctx.block_id,
      direction = "vertical",
      side = "after",
      ratio = 0.5,
      focus = false,
      layout = node,
    }
    if result == nil then rex.log("error", "agent_usage: " .. tostring(err)) end
    return result
  end,
}

rex.bind("shift+cmd+u", "agent_usage")
