-- Radial pickers for OBS. A ring pops up around the mouse: click an item or press its number; Esc closes.
--   Control-Option-D  draw tool (Draw plugin)
--   Control-Option-S  which monitor "Desktop" shares (and switches to Screen Share)
-- Talks to OBS over obs-websocket; the password is read from OBS's own config, so nothing secret lives here.

local DRAW_KEY, SCREEN_KEY = { { "ctrl", "alt" }, "d" }, { { "ctrl", "alt" }, "s" }
local DRAW_SOURCES = { "Global Draw Source", "Screen Draw" } -- the dock's source + the layer over Desktop

-- Colors are 0xAABBGGRR (Draw plugin format); ui is the ring's swatch color.
local RED, YELLOW = 0xFF2020FF, 0xFF00E5FF
local UI_RED = { red = 1, green = .13, blue = .13 }
local TOOLS = {
  { name = "Pen",       set = { tool = 1, tool_color = RED,    tool_size = 6,  tool_alpha = 100 }, ui = UI_RED },
  { name = "Highlight", set = { tool = 1, tool_color = YELLOW, tool_size = 40, tool_alpha = 40 },  ui = { red = 1, green = .9, blue = 0 } },
  { name = "Line",      set = { tool = 3, tool_color = RED,    tool_size = 6,  tool_alpha = 100 }, ui = UI_RED },
  { name = "Box",       set = { tool = 4, tool_color = RED,    tool_size = 6,  tool_alpha = 100 }, ui = UI_RED },
  { name = "Circle",    set = { tool = 6, tool_color = RED,    tool_size = 6,  tool_alpha = 100 }, ui = UI_RED },
  { name = "Off",       set = { tool = 0 },                                                         ui = { white = .55 } },
  { name = "Clear",     clear = true,                                                               ui = { white = .95 } },
}

-- ---------- obs-websocket (minimal v5 client)
-- Load modules now: lazy-loading one inside the websocket callback broke the first handshake.
local _ = { hs.hash, hs.base64, hs.json, hs.websocket, hs.alert, hs.screen, hs.canvas }
local ws, ready, queue, nextId = nil, false, {}, 0

local function bin(hex) return (hex:gsub("..", function(h) return string.char(tonumber(h, 16)) end)) end
local function b64sha(s) return hs.base64.encode(bin(hs.hash.SHA256(s))) end

local function connect()
  -- Reuse only a live socket; after an OBS restart the old one can sit in "closing" forever.
  local st = ws and ws:status()
  if st == "open" or st == "connecting" then return end
  ready = false
  local sock
  sock = hs.websocket.new("ws://localhost:4455", function(kind, raw)
    if sock ~= ws then return end  -- a stale socket's late event
    if kind ~= "received" then
      if kind == "closed" or kind == "fail" then ready = false; ws = nil end
      return
    end
    local m = hs.json.decode(raw)
    if m.op == 0 then
      local ident = { rpcVersion = 1, eventSubscriptions = 0 }
      if m.d.authentication then
        local cfg = hs.json.read(os.getenv("HOME") .. "/Library/Application Support/obs-studio/plugin_config/obs-websocket/config.json")
        ident.authentication = b64sha(b64sha(cfg.server_password .. m.d.authentication.salt) .. m.d.authentication.challenge)
      end
      ws:send(hs.json.encode({ op = 1, d = ident }), false)
    elseif m.op == 2 then
      ready = true
      for _, q in ipairs(queue) do ws:send(q, false) end
      queue = {}
    end
  end)
  ws = sock
end

local function send(reqType, data)
  connect()
  nextId = nextId + 1
  local msg = hs.json.encode({ op = 6, d = { requestType = reqType, requestId = tostring(nextId), requestData = data } })
  if ready then ws:send(msg, false) else table.insert(queue, msg) end
end

-- ---------- actions
local function applyTool(t)
  for _, src in ipairs(DRAW_SOURCES) do
    if t.clear then
      send("CallVendorRequest", { vendorName = "draw", requestType = "clear", requestData = { source = src } })
    end
    send("SetInputSettings", { inputName = src, inputSettings = t.set or { tool = 0 } })
  end
  -- Drawing tools open the Draw panel; Off and Clear close it (Draw plugin's show/hide hotkeys).
  local drawing = t.set and t.set.tool ~= 0
  send("TriggerHotkeyByName", { hotkeyName = drawing and "draw_show" or "draw_hide" })
  hs.alert.show("Draw: " .. t.name, 0.6)
end

local function shareScreen(s)
  local m = s:currentMode()
  send("SetInputSettings", { inputName = "Desktop", inputSettings = { type = 0, display_uuid = s:getUUID() } })
  -- Draw layer must match the screen's pixel size so drawings line up with it.
  send("SetInputSettings", { inputName = "Screen Draw", inputSettings = { width = math.floor(m.w * m.scale), height = math.floor(m.h * m.scale) } })
  send("CallVendorRequest", { vendorName = "draw", requestType = "clear", requestData = { source = "Screen Draw" } })
  send("SetCurrentProgramScene", { sceneName = "Screen Share" })
  hs.alert.show("Sharing: " .. s:name(), {}, s, 1.2)
end

-- ---------- ring UI
local R, ITEM = 120, 34          -- ring radius, item radius
local SIZE = 2 * (R + ITEM + 6)
local canvas, items, onPick, labels = nil, nil, nil, {}
local keys = hs.hotkey.modal.new()

local function close()
  if canvas then canvas:delete(); canvas = nil end
  for _, l in ipairs(labels) do l:delete() end
  labels = {}
  keys:exit()
end

local function pick(i)
  if not items or not items[i] then return end
  local it, f = items[i], onPick
  close(); f(it)
end

local function open(list, fn, labelOf)
  if canvas then return close() end
  items, onPick = list, fn
  local p = hs.mouse.absolutePosition()
  canvas = hs.canvas.new({ x = p.x - SIZE / 2, y = p.y - SIZE / 2, w = SIZE, h = SIZE })
  canvas:level(hs.canvas.windowLevels.overlay)
  canvas[1] = { type = "circle", radius = R + ITEM + 4, fillColor = { white = .08, alpha = .82 }, action = "fill" }
  local c = SIZE / 2
  for i, t in ipairs(list) do
    local a = (i - 1) / #list * 2 * math.pi - math.pi / 2
    local x, y = c + R * math.cos(a), c + R * math.sin(a)
    local ui = t.ui or { white = .95 }
    canvas:appendElements(
      { id = "t" .. i, type = "circle", center = { x = x, y = y }, radius = ITEM, action = "strokeAndFill",
        fillColor = { white = .18, alpha = .95 }, strokeColor = ui, strokeWidth = 4, trackMouseDown = true },
      { type = "text", text = i .. "\n" .. labelOf(t), textSize = 12, textColor = ui, textAlignment = "center",
        frame = { x = x - ITEM, y = y - 16, w = 2 * ITEM, h = 34 } })
  end
  canvas:mouseCallback(function(_, msg, id)
    local i = msg == "mouseDown" and id and tonumber(tostring(id):match("^t(%d+)$"))
    if i then pick(i) end
  end)
  canvas:show()
  keys:enter()
end

local function openTools() open(TOOLS, applyTool, function(t) return t.name end) end

local function openScreens()
  if canvas then return close() end
  local screens = hs.screen.allScreens()
  -- Big number in the middle of each monitor, so you know which is which.
  for i, s in ipairs(screens) do
    local f = s:frame()
    local l = hs.canvas.new({ x = f.x + f.w / 2 - 110, y = f.y + f.h / 2 - 110, w = 220, h = 220 })
    l:level(hs.canvas.windowLevels.overlay)
    l[1] = { type = "rectangle", roundedRectRadii = { xRadius = 30, yRadius = 30 }, fillColor = { white = .08, alpha = .8 }, action = "fill" }
    l[2] = { type = "text", text = tostring(i), textSize = 150, textColor = { white = 1 }, textAlignment = "center", frame = { x = 0, y = 10, w = 220, h = 200 } }
    l:show()
    table.insert(labels, l)
  end
  open(screens, shareScreen, function(s) return (s:name() or "Screen"):sub(1, 10) end)
end

for i = 1, 9 do keys:bind({}, tostring(i), function() pick(i) end) end
keys:bind({}, "escape", close)
keys:bind(DRAW_KEY[1], DRAW_KEY[2], close)     -- same key again closes
keys:bind(SCREEN_KEY[1], SCREEN_KEY[2], close)
hs.hotkey.bind(DRAW_KEY[1], DRAW_KEY[2], openTools)
hs.hotkey.bind(SCREEN_KEY[1], SCREEN_KEY[2], openScreens)

-- For testing from the command line: hs -c "obsPicker.share(1)"
obsPicker = { state = function() return tostring(ws and ws:status()) .. " ready=" .. tostring(ready) .. " queued=" .. #queue end, share = function(i) shareScreen(hs.screen.allScreens()[i]) end, tool = function(i) applyTool(TOOLS[i]) end }
