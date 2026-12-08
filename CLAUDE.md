# OBS Studio — Control, Automation & Customization

Project for driving a local OBS Studio install (macOS or Windows) from Claude: a one-command dual-canvas (16:9 + 9:16) studio setup, scene control, recording automation, scripts and plugins.
Machine-specific details (devices, display IDs, measured performance) go in `CLAUDE.local.md`, which is gitignored. Never put them in this file.
Source: https://obsproject.com · Docs: https://docs.obsproject.com · Repo: https://github.com/obsproject/obs-studio

## OBS on macOS: where things live

| Item | Value |
|---|---|
| App | `/Applications/OBS.app` (setup pins **v33.0.3**) |
| Config root | `~/Library/Application Support/obs-studio/` |
| Scene collections | `basic/scenes/*.json` (the active one is `SceneCollectionFile` in `user.ini`) |
| Profiles | `basic/profiles/<name>/basic.ini` (stream, output and encoder settings) |
| Global / UI settings | `global.ini`, `user.ini` |
| WebSocket config | `plugin_config/obs-websocket/config.json` (setup enables it: auth on, port 4455; obs-websocket 5.7.x, RPC 1) |
| Logs | `logs/` (newest file = current session). Crash logs are in `crashes/` |
| Third-party plugins | `~/Library/Application Support/obs-studio/plugins/<name>.plugin` |
| Bundled example scripts | `/Applications/OBS.app/Contents/PlugIns/frontend-tools.plugin/Contents/Resources/scripts/` |

## OBS on Windows: where things live

| Item | Value |
|---|---|
| App | `C:\Program Files\obs-studio\bin\64bit\obs64.exe` (the install folder is in `HKLM:\SOFTWARE\OBS Studio`; setup pins **v33.0.3**). Start it from its own folder (`Start-Process ... -WorkingDirectory <bin\64bit>`) or it can't find its files. |
| Config root | `%APPDATA%\obs-studio\`: same layout as macOS (`basic\scenes`, `basic\profiles`, `global.ini`, `user.ini`, `plugin_config`, `logs`, `crashes`) |
| Third-party plugins | `C:\ProgramData\obs-studio\plugins\<name>\bin\64bit\<name>.dll` + `<name>\data\`. Users can write there without admin. The plugins' `windows-programdata.zip` assets use exactly this layout. |
| Sources | Camera `dshow_input` (`video_device_id`), screen `monitor_capture` (`monitor_id`), mic `wasapi_input_capture`. System audio is OBS's global **Desktop Audio**, not the screen source. |
| Encoders (Simple mode `RecEncoder`) | `nvenc`, `amd`, `qsv`, `x264`. OBS has **no fallback**: an encoder the GPU lacks fails at Start Recording. `build_studio.py` picks one from the GPU name; `OBS_ENCODER` overrides. |
| Recordings | The Windows Videos folder (`[Environment]::GetFolderPath('MyVideos')`, often moved by OneDrive) `\OBS\Horizontal` and `\OBS\Vertical` |
| Password env var | User environment variable `OBS_WEBSOCKET_PASSWORD` (set by setup; new terminals see it) |

Quit gracefully: `(Get-Process obs64).CloseMainWindow()`. Never `Stop-Process`: a kill skips the save and triggers OBS's safe-mode prompt on the next start. Running check: `Get-Process obs64`. Port check: `Test-NetConnection localhost -Port 4455`.

**Rule:** OBS rewrites its JSON/INI files on exit. Never hand-edit the scene, profile or websocket config while OBS is running. Change them live through the WebSocket API, or quit OBS first (`osascript -e 'quit app "OBS"'` on macOS, `CloseMainWindow()` on Windows).

## The studio build (`setup_studio.sh` / `setup_studio.ps1` + `build_studio.py`)
**Windows:** `setup.cmd` runs `setup_studio.ps1` (Windows PowerShell 5.1: keep it ASCII-only, since 5.1 misreads BOM-less UTF-8). It follows the same six steps as the Mac script. Differences: OBS comes from the NSIS installer run with `/S` (one UAC prompt). The plugins are the `windows-programdata.zip` / `windows-x64.zip` assets, unpacked into ProgramData. AutoHotkey v2 (portable zip, in `%LOCALAPPDATA%\OBS-Studio-Pickers\AutoHotkey`) replaces Hammerspoon. `setup_studio.sh` run from Git Bash hands off to the `.ps1`, and the `.ps1` run by PowerShell 7 on a Mac hands off to the `.sh`. `build_studio.py` branches on `IS_WIN`. Everything below is shared unless it names a platform. Windows assets are pinned by the SHA-256 digests GitHub publishes for each release asset. The Windows path has not yet had an end-to-end run on a fresh PC.
**Reproduce on any Mac:** `./setup_studio.sh`. It installs OBS, turns on the WebSocket, installs the 3 plugins and Hammerspoon with the pickers (all checksum-pinned), then builds everything below. It's safe to re-run. It was tested end to end on a fresh config, with recording verified in both files with audio. Changes to the live setup belong in `build_studio.py` / `setup_studio.sh` too.
- **Plugin:** Aitum Vertical 1.6.8 at `~/Library/Application Support/obs-studio/plugins/vertical-canvas.plugin`. Settings live in `plugin_config/vertical-canvas/config.json`.
- **Canvases:** Main 1920×1080 and "Aitum Vertical" 1080×1920. Both run at **30 fps**; the vertical canvas follows the main fps.
- **Performance:** two canvases at 60 fps with the plugin's Backtrack buffer on dropped 35–48% of frames on a fanless Apple Silicon laptop. So the build uses 30 fps with Backtrack off (`"backtrack": false` in the plugin config). Measure with `GetStats` before raising either.
- **Sources:** `Webcam` (a plugged-in camera wins over the built-in FaceTime; override with `OBS_CAMERA=<name part>`), `Desktop` (the main display; the Desktop source also captures system audio), `Microphone` (OBS's global mic if one exists, else a default-input source added to both main scenes).
- **Scenes:** `Talking Head` is linked to `Talking Head (Vertical)`, and `Screen Share` to `Screen Share (Vertical)`. Switching a main scene switches its vertical twin. The link is stored in the main scene's settings as `canvas: [{width, height, scene}]`.
- **Drawing (Draw plugin 0.3.3 by Exeldro, `plugins/draw-dock.plugin`):** a `draw_source` called `Screen Draw` (sized to the display's pixel size) sits on top of `Desktop` in both screen-share scenes, with Desktop's transform copied onto it, so drawings line up with the screen in both videos.
  - You draw in the Draw dock (Docks → Draw), not in the main preview. The ⌃⌥D picker opens the dock (`draw_show` hotkey) and Clear/Off close it (`draw_hide`).
  - Keep `Screen Draw` as a top-level scene item: the dock's Clear only clears top-level draw sources, not nested ones.
  - WebSocket vendor `draw` has `draw` (`source`, `tool`, `from_x/y`, `to_x/y`, `tool_color` as 0xAABBGGRR, `tool_size`, `tool_alpha`) and `clear` (`source`). Tools: 1 = pencil, 3 = line; the shape tools need a real mouse drag.
  - The installer .pkg is unsigned; it was checksum-verified against the release notes.
- **Vertical layout rule:** in every vertical scene that shows a screen, the talking head goes on top (1080×1220, cropped to fill) and the screen goes below (1080×700). This applies to future screen scenes too.
- **Recording:** Simple mode, Apple H.264, "Small" quality, Hybrid MP4. Files go to `~/Movies/OBS/Horizontal` and `~/Movies/OBS/Vertical` (the vertical file gets a `-vertical` suffix). Vertical recording starts and stops with the main one (`recording_match_main`).
- **Vertical-canvas WebSocket quirks:**
  - Passing `canvasUuid` also scopes the *source* lookup, so add sources with `sourceUuid` and screenshot vertical scenes by `sourceUuid`.
  - The plugin's vendor commands (`aitum-vertical-canvas`) include `current_scene`, `switch_scene`, `status` and `start_recording`.
- **OBS auto-update is off** (`global.ini` `[General] EnableAutoUpdates=false`, set by finalize). OBS 34 drops the legacy per-user plugin folder, so upgrade deliberately: move the plugins to the new location and re-test first.
- **Locked layout:** every scene item is locked, so clicks in the preview can't drag things. Set transforms through the API; that still works on locked items.
- **Pickers (Hammerspoon, `hammerspoon/obs_tool_picker.lua`, loaded from `~/.hammerspoon/init.lua`):** ⌃⌥D = draw-tool ring, ⌃⌥S = monitor ring (sets `Desktop` display, resizes `Screen Draw` to match, switches to Screen Share). Setup copies the script to `~/.hammerspoon/` and appends a `dofile` to `init.lua`; it doesn't need Accessibility. Keep `hs.ipc` **off** in init.lua: a crashed `hs` CLI client crashed Hammerspoon (CFMessagePort in the hotkey callback). To test, temporarily add `require("hs.ipc")`, run `hs -c 'obsPicker.share(1)'`, drive real hotkeys with `hs.timer.doAfter` + `hs.eventtap.keyStroke`, then remove it again. hs.websocket must send text frames (`ws:send(msg, false)`): OBS drops binary frames. Preload hs modules at file top: lazy-loading `hs.hash` inside the socket callback broke the first handshake. The picker reconnects by itself after an OBS restart.
- **Pickers on Windows (`windows/obs_picker.ahk` + `windows/obs_picker.py`):** Ctrl+Alt+D and Ctrl+Alt+S show a numbered popup menu at the mouse (not a ring), plus big numbers on each monitor. Each pick runs `uv run --with obsws-python python obs_picker.py tool|share N` hidden (about 1 s). The password comes from OBS's websocket config. Setup copies both files to `%LOCALAPPDATA%\OBS-Studio-Pickers`, writes uv's path to `obs_picker.ini` (UTF-16), and adds `OBS Pickers.lnk` to the Startup folder. Monitor N follows Windows' EnumDisplayMonitors order (the same as AutoHotkey's numbering). It's matched to OBS's `monitor_id` list by the `WxH @ X,Y` part of the label, in physical pixels (the label text itself is translated).
- **Background blur:** Background Removal 1.4.1 (`plugins/obs-backgroundremoval.plugin`). 1.5.0 is a broken pre-release: its model won't load. The filter "Background Blur" on `Webcam` is created **disabled**: even every 3rd frame on CoreML it dropped 6–10% of frames while recording on an M3 MacBook Air. It is person/not-person only, with no depth. Use macOS Portrait mode (Control Center → Video Effects) instead. On Windows the filter uses `useGPU: "cpu"`: 1.4.1 has no DirectML, and CUDA needs NVIDIA's toolkit. Windows Studio Effects (Copilot+ PCs) is the lighter option there.
- **Crash warning:** calling `GetInputPropertiesListPropertyItems` on `screen_capture` crashed OBS 33.0.3. Get display UUIDs from CoreGraphics instead (ColorSync's `CGDisplayCreateUUIDFromDisplayID`).

## The control surface: obs-websocket v5 (built in since OBS 28)

Everything programmatic goes through this. There's no separate install.

**Enable it (one-time, GUI):** Tools → WebSocket Server Settings → check *Enable WebSocket server* → *Show Connect Info* → copy the password. Endpoint: `ws://localhost:4455`.

Protocol essentials (RPC v1):
- Handshake: server sends `Hello` (op 0, with `challenge`+`salt`), client sends `Identify` (op 1, with `rpcVersion: 1`, `authentication`, `eventSubscriptions` bitmask), server replies `Identified` (op 2).
- Auth string: `b64(sha256( b64(sha256(password + salt)) + challenge ))`.
- Ops: 5 Event, 6 Request, 7 RequestResponse, 8 RequestBatch, 9 RequestBatchResponse.
- Batches: `executionType` 0 = SerialRealtime (supports `Sleep` with `sleepMillis`), 1 = SerialFrame (frame-accurate, `sleepFrames`, for animations), 2 = Parallel.
- Event mask: `All` = 2047 (bits 0–11). High-volume events (InputVolumeMeters 1<<16, InputActiveStateChanged, InputShowStateChanged, SceneItemTransformChanged) have to be opted into explicitly.
- Don't send requests during `CurrentSceneCollectionChanging`, because OBS can crash. Close code 4011 means you were kicked from the UI, so don't auto-reconnect.

Request catalog (full spec: https://github.com/obsproject/obs-websocket/blob/master/docs/generated/protocol.md):
- **General:** GetVersion, GetStats, BroadcastCustomEvent, CallVendorRequest, GetHotkeyList, TriggerHotkeyByName, TriggerHotkeyByKeySequence, Sleep
- **Config:** Get/SetPersistentData, GetSceneCollectionList, SetCurrentSceneCollection, CreateSceneCollection, GetProfileList, SetCurrentProfile, Create/RemoveProfile, Get/SetProfileParameter, Get/SetVideoSettings, Get/SetStreamServiceSettings, Get/SetRecordDirectory
- **Scenes:** GetSceneList, GetGroupList, Get/SetCurrentProgramScene, Get/SetCurrentPreviewScene, Create/RemoveScene, SetSceneName, Get/SetSceneSceneTransitionOverride
- **Inputs:** GetInputList, GetInputKindList, GetSpecialInputs, Create/RemoveInput, SetInputName, GetInputDefaultSettings, Get/SetInputSettings, Get/Set/ToggleInputMute, Get/SetInputVolume, AudioBalance, AudioSyncOffset, AudioMonitorType, AudioTracks, Deinterlace*, GetInputPropertiesListPropertyItems, PressInputPropertiesButton
- **Scene items:** GetSceneItemList, GetGroupSceneItemList, GetSceneItemId, Create/Remove/DuplicateSceneItem, Get/SetSceneItemTransform, Enabled, Locked, Index, BlendMode
- **Filters:** GetSourceFilterKindList, GetSourceFilterList, Create/RemoveSourceFilter, SetSourceFilterName/Index/Settings/Enabled
- **Transitions:** GetSceneTransitionList, Get/SetCurrentSceneTransition, Duration, Settings, TriggerStudioModeTransition, SetTBarPosition
- **Outputs:** VirtualCam (Get/Toggle/Start/Stop), ReplayBuffer (… + Save, GetLastReplayBufferReplay), GetOutputList, Get/Set OutputSettings, generic Start/StopOutput
- **Stream:** GetStreamStatus, Toggle/Start/StopStream, SendStreamCaption
- **Record:** GetRecordStatus, Toggle/Start/Stop/Pause/ResumeRecord, SplitRecordFile, CreateRecordChapter (Hybrid MP4/MOV only)
- **Media:** GetMediaInputStatus, Set/OffsetMediaInputCursor, TriggerMediaInputAction
- **Sources:** GetSourceActive, **GetSourceScreenshot** (base64 image, so Claude can *see* the canvas), SaveSourceScreenshot
- **UI:** Get/SetStudioModeEnabled, Open*Dialog, GetMonitorList, OpenVideoMixProjector, OpenSourceProjector

## MCP connector (Claude ↔ OBS)

There's no official OBS MCP. Two community servers both wrap obs-websocket, so the WebSocket server has to be enabled first.

1. **`obs-mcp`** by royshil (TypeScript, npm, GPL-2.0, ~177★). **Default choice**: runs via `npx` (needs Node). It covers scenes, sources, scene items, stream/record/virtualcam, transitions, hotkeys and studio mode. Env vars: `OBS_WEBSOCKET_URL` (default `ws://localhost:4455`), `OBS_WEBSOCKET_PASSWORD`. Last push was Aug 2025.
2. **`agentic-obs`** by ironystock (Go, MIT, 81 tools, more actively maintained). It adds filters, scene presets, screenshot sources for visual monitoring, automation rules, 14 workflow prompts, and a web dashboard at :8765. Install with `go install github.com/ironystock/agentic-obs@latest`. It stores its connection details in SQLite (`agentic-obs.db`). Switch to it if you need filters or visual monitoring.

`.mcp.json` in this repo registers `obs-mcp`, with the password expanded from the environment. Set the password once and the server is picked up in Claude Code sessions opened here:
```bash
echo 'export OBS_WEBSOCKET_PASSWORD="<from OBS Show Connect Info>"' >> ~/.zshrc
```
Alternative, user-wide registration: `claude mcp add obs -s user -e OBS_WEBSOCKET_PASSWORD=... -- npx -y obs-mcp@latest`.
**Never commit the password.** It lives only in the env/shell profile.

### Without MCP (scripts / one-offs)
- Python: `uv run --with obsws-python python script.py`
  ```python
  import obsws_python as obs
  cl = obs.ReqClient(host="localhost", port=4455, password=os.environ["OBS_WEBSOCKET_PASSWORD"])
  cl.set_current_program_scene("Scene"); cl.start_record()
  ```
  Events: `obs.EventClient(...).callback.register(on_scene_changed)` (handlers are named `on_<snake_event>`).
- Node: `obs-websocket-js` (`await obs.connect(url, pw); await obs.call('GetSceneList')`).
- CLI: `obs-cmd` (`brew install obs-cmd`), for example `obs-cmd scene switch "Scene"` or `obs-cmd recording toggle`.

## Launching / app-level control (macOS)

`open -a OBS --args <flags>`. Useful flags: `--collection "name"`, `--profile "name"`, `--scene "name"`, `--startrecording`, `--startstreaming`, `--startvirtualcam`, `--startreplaybuffer`, `--studio-mode`, `--minimize-to-tray`, `--multi`, `--verbose`, `--safe-mode` (no third-party plugins, scripts or websocket), `--disable-updater`, `--disable-missing-files-check`.
Quit: `osascript -e 'quit app "OBS"'`. Running check: `pgrep -x OBS`.

## Customization tiers (cheapest first)

1. **Built-in features.** Scenes, nested scenes, groups, filters (chroma/color key, LUT, compressor, noise suppression, gain, limiter, sharpen, scaling), Studio Mode, hotkeys, replay buffer, virtual camera, multitrack audio, Hybrid MP4/MOV (crash-safe recording with chapter markers), multiview. OBS 32+ has a **Plugin Manager** (Tools menu) for enabling and disabling plugins. 32.1 added WebRTC (WHIP) output and an overhauled audio mixer.
2. **Browser sources.** Any HTML/CSS/JS served locally becomes an overlay (CEF/Chromium; CEF was updated in 33.0). This is the fastest way to build custom graphics: lower thirds, timers, live data. A page can control OBS itself by connecting with `obs-websocket-js`. Use `file://` or a localhost server. Transparent background is the default.
3. **Scripts (Tools → Scripts).** Lua runs in embedded LuaJIT with no setup. Python needs a Python install that matches the OBS architecture, set under Tools → Scripts → Python Settings (versions 3.6–3.12 are supported). Modules: `obslua` / `obspython`. Exports: `script_description`, `script_load(settings)`, `script_unload`, `script_defaults`, `script_properties`, `script_update`, `script_tick` (avoid in Python because of the GIL). Timers: `obs_timer_add`. Hotkeys: `obs_hotkey_register_frontend`. Events: `obs_frontend_add_event_callback`. Only Lua can register new source types (`obs_register_source`). **Release every reference you take** (`obs_source_release`, `obs_data_release`, `source_list_release`, `sceneitem_list_release`). Leaks show up as a counter at the end of the log. References: https://docs.obsproject.com/scripting and the upgradeQ Python cheatsheet on GitHub.
4. **Native plugins (C/C++).** Start from `obsproject/obs-plugintemplate` (CMake presets, a `macos` preset that generates Xcode, and GitHub Actions that build signed `.pkg` files). The output is a `.plugin` bundle that goes in `~/Library/Application Support/obs-studio/plugins/`. Plugins can register WebSocket vendor requests (`obs_websocket_vendor_register_request`), which Claude or MCP can then call through `CallVendorRequest`. API reference: https://docs.obsproject.com/reference-modules. Only go here when a script or browser source can't do the job (custom renderers, encoders, real-time audio/video processing).

### Worth-knowing third-party plugins (obsproject.com/forum/plugins)
Advanced Scene Switcher (rule/macro engine: switch on window, time, audio level, websocket message), Move (animated transform transitions), Source Record (record individual sources), Aitum Vertical (second 9:16 canvas, useful for Reels/Shorts), StreamFX successors, Background Removal (royshil, local ML), LocalVocal (royshil, local Whisper captions and translation), DistroAV/NDI.

## macOS gotchas
- Screen and window capture use **ScreenCaptureKit** ("macOS Screen Capture" source). OBS needs Screen Recording permission, and Camera and Microphone permissions for capture devices: System Settings → Privacy & Security. Restart OBS after granting.
- Desktop/app audio uses the "macOS Audio Capture" source (ScreenCaptureKit, 13+). There's no need for BlackHole/Loopback unless you're routing audio outside OBS.
- Virtual camera is a system extension. The first start prompts for approval in System Settings → General → Login Items & Extensions.
- Encoders: prefer **Apple VT H264/HEVC hardware** encoders on Apple Silicon. x264 burns CPU.
- `GetSourceScreenshot` is the way for Claude to visually verify a layout after changing it. Request `imageFormat: "png"`, and set `imageWidth` around 960 to keep the payload small.

## Working conventions for Claude here
- Before acting, confirm OBS is running (`pgrep -x OBS` on macOS, `Get-Process obs64` on Windows) and the WebSocket server is reachable (`nc -z localhost 4455`, or `Test-NetConnection localhost -Port 4455`). If it isn't, ask the user to enable it. Don't edit `config.json` while OBS is live.
- **Ask first** before StartStream, or any change to stream service settings or keys: it goes public. Recording, scene switching and layout edits are fine without asking.
- Read state before changing it (GetSceneList / GetSceneItemList / GetInputSettings). Names are case-sensitive and unique across all sources.
- Prefer live API changes over editing scene JSON. If a structural rebuild is needed, back up `basic/scenes/<name>.json` first (OBS keeps only one `.bak`).
- Scripts, browser-source overlays and plugin code for this project live in this repo. Keep secrets out of git.
