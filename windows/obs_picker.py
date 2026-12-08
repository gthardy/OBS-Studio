"""Actions behind the Windows hotkey pickers (obs_picker.ahk). The macOS twin is hammerspoon/obs_tool_picker.lua.

  python obs_picker.py tool N    # 1 Pen, 2 Highlight, 3 Line, 4 Box, 5 Circle, 6 Off, 7 Clear
  python obs_picker.py share N   # share monitor N (Windows' numbering, as the picker shows it) and switch to Screen Share

The password is read from OBS's own config, so nothing secret lives here. A non-zero exit tells the picker it failed.
"""
import ctypes
import ctypes.wintypes as wt
import json
import os
import re
import sys

import obsws_python as obs

DRAW_SOURCES = ["Global Draw Source", "Screen Draw"]  # the dock's source + the layer over Desktop
RED, YELLOW = 0xFF2020FF, 0xFF00E5FF                   # 0xAABBGGRR (Draw plugin format)
TOOLS = [
    {"tool": 1, "tool_color": RED, "tool_size": 6, "tool_alpha": 100},      # 1 Pen
    {"tool": 1, "tool_color": YELLOW, "tool_size": 40, "tool_alpha": 40},   # 2 Highlight
    {"tool": 3, "tool_color": RED, "tool_size": 6, "tool_alpha": 100},      # 3 Line
    {"tool": 4, "tool_color": RED, "tool_size": 6, "tool_alpha": 100},      # 4 Box
    {"tool": 6, "tool_color": RED, "tool_size": 6, "tool_alpha": 100},      # 5 Circle
    {"tool": 0},                                                            # 6 Off
    None,                                                                   # 7 Clear
]


def connect():
    cfg = json.load(open(os.path.join(os.environ["APPDATA"], "obs-studio", "plugin_config", "obs-websocket", "config.json")))
    cl = obs.ReqClient(host="localhost", port=cfg.get("server_port", 4455), password=cfg.get("server_password", ""), timeout=5)
    return lambda t, d=None: cl.send(t, d or {}, raw=True)


def quietly(req, t, d):
    """For calls that may legitimately fail, e.g. the Draw dock's source doesn't exist until the dock is opened once."""
    try:
        req(t, d)
    except Exception:
        pass


def tool(req, n):
    t = TOOLS[n - 1]
    for src in DRAW_SOURCES:
        if t is None:
            quietly(req, "CallVendorRequest", {"vendorName": "draw", "requestType": "clear", "requestData": {"source": src}})
        quietly(req, "SetInputSettings", {"inputName": src, "inputSettings": t or {"tool": 0}})
    # Drawing tools open the Draw panel; Off and Clear close it (Draw plugin's show/hide hotkeys).
    req("TriggerHotkeyByName", {"hotkeyName": "draw_show" if t and t["tool"] else "draw_hide"})


def monitors():
    """(x, y, w, h) in real pixels, in Windows' enumeration order: the order AutoHotkey numbers them."""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # per-monitor aware, like OBS, so the numbers match OBS's list
    except OSError:
        pass
    rects = []
    proc = ctypes.WINFUNCTYPE(ctypes.c_int, wt.HMONITOR, wt.HDC, ctypes.POINTER(wt.RECT), wt.LPARAM)

    def add(_h, _dc, r, _lp):
        r = r.contents
        rects.append((r.left, r.top, r.right - r.left, r.bottom - r.top))
        return 1

    ctypes.windll.user32.EnumDisplayMonitors(None, None, proc(add), 0)
    return rects


def share(req, n):
    x, y, w, h = monitors()[n - 1]
    # OBS names each monitor "<name>: WxH @ X,Y"; match on the geometry, which isn't translated.
    want = re.compile(re.escape(f"{w}x{h} @ {x},{y}") + r"(?![\d,])")
    items = req("GetInputPropertiesListPropertyItems", {"inputName": "Desktop", "propertyName": "monitor_id"})["propertyItems"]
    item = next((i for i in items if want.search(i["itemName"])), None)
    if not item:
        sys.exit(f"OBS doesn't list a monitor at {w}x{h} @ {x},{y}")
    req("SetInputSettings", {"inputName": "Desktop", "inputSettings": {"monitor_id": item["itemValue"]}})
    # Draw layer must match the screen's pixel size so drawings line up with it.
    req("SetInputSettings", {"inputName": "Screen Draw", "inputSettings": {"width": w, "height": h}})
    quietly(req, "CallVendorRequest", {"vendorName": "draw", "requestType": "clear", "requestData": {"source": "Screen Draw"}})
    req("SetCurrentProgramScene", {"sceneName": "Screen Share"})


if __name__ == "__main__":
    action, n = sys.argv[1], int(sys.argv[2])
    {"tool": tool, "share": share}[action](connect(), n)
