#Requires AutoHotkey v2.0
#SingleInstance Force
; Pickers for OBS on Windows (the macOS twin is hammerspoon/obs_tool_picker.lua).
; A menu pops up at the mouse: click an item or press its number; Esc closes.
;   Ctrl+Alt+D  draw tool (Draw plugin)
;   Ctrl+Alt+S  which monitor "Desktop" shares (and switches to Screen Share)
; Each pick runs obs_picker.py, which talks to OBS over obs-websocket. setup_studio.ps1 copies
; this folder to %LOCALAPPDATA%\OBS-Studio-Pickers and writes uv's path into obs_picker.ini.

A_IconTip := "OBS pickers: Ctrl+Alt+S monitor, Ctrl+Alt+D draw"
UV := IniRead(A_ScriptDir "\obs_picker.ini", "paths", "uv", "uv")
TOOLS := ["Pen", "Highlight", "Line", "Box", "Circle", "Off (keep marks)", "Clear"]

^!d:: ToolMenu()
^!s:: ScreenMenu()

ToolMenu() {
    m := Menu()
    for i, name in TOOLS
        m.Add("&" i "   " name, Pick.Bind("tool", i, "Draw: " name))
    m.Show()
}

ScreenMenu() {
    ; Big number in the middle of each monitor, so you know which is which.
    labels := []
    m := Menu()
    Loop MonitorGetCount() {
        MonitorGet(A_Index, &l, &t, &r, &b)
        labels.Push(BigNumber(A_Index, l, t, r, b))
        main := A_Index = MonitorGetPrimary() ? "  (main)" : ""
        m.Add("&" A_Index "   Screen " A_Index " (" (r - l) "x" (b - t) ")" main,Pick.Bind("share", A_Index, "Sharing screen " A_Index))
    }
    m.Show()  ; returns once the menu closes
    for g in labels
        g.Destroy()
}

BigNumber(n, l, t, r, b) {
    g := Gui("+AlwaysOnTop -Caption +ToolWindow -DPIScale +E0x20")  ; E0x20: clicks pass through
    g.BackColor := "141414"
    g.SetFont("s110 bold cFFFFFF", "Segoe UI")
    g.AddText("x0 y10 w220 h200 Center", n)
    g.Show("NoActivate x" (l + (r - l - 220) // 2) " y" (t + (b - t - 220) // 2) " w220 h220")
    WinSetTransparent(210, g)
    return g
}

Pick(kind, n, label, *) {
    ShowTip(label, 1200)
    cmd := '"' UV '" run -q --with obsws-python python "' A_ScriptDir '\obs_picker.py" ' kind ' ' n
    if RunWait(cmd, A_ScriptDir, "Hide")
        ShowTip("OBS didn't respond. Is it open?", 2500)
}

ShowTip(text, ms) {
    ToolTip(text)
    SetTimer(() => ToolTip(), -ms)
}
