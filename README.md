# OBS Studio: one-command creator studio for macOS

Sets up OBS Studio to record a horizontal (16:9) and a vertical (9:16) video at the same time, with screen sharing, drawing tools and hotkey pickers.

```bash
./setup_studio.sh
```

On a Mac, this installs and configures:

- **OBS Studio 33.0.3** with its WebSocket server on (password-protected).
- **Plugins:** [Aitum Vertical](https://github.com/Aitum/obs-vertical-canvas) (the second 9:16 canvas), [Draw](https://github.com/exeldro/obs-draw) (drawing on screen) and [Background Removal](https://github.com/royshil/obs-backgroundremoval) (background blur, installed switched off).
- **Scenes:**
  - *Talking Head* and *Screen Share*, each linked to a vertical twin.
  - In the vertical screen scene, the camera is on top and the screen below.
  - A drawing layer sits over the screen in both videos.
- **Recording:** 30 fps, Apple hardware H.264, crash-safe Hybrid MP4. Both videos start together and are saved to `~/Movies/OBS/Horizontal` and `~/Movies/OBS/Vertical`.
- **[Hammerspoon](https://www.hammerspoon.org) hotkeys:**
  - **Control-Option-S** brings up a ring of your monitors. Pick one to share it.
  - **Control-Option-D** brings up a ring of drawing tools. Picking one opens the Draw panel; you draw inside that panel. 7 clears and closes it.

Every download is pinned to an exact version and checked against its SHA-256 before installing. Re-running the script is safe. The only clicks needed are the macOS camera, microphone and screen-recording prompts the first time OBS opens.

## Files

| File | What it does |
|---|---|
| `setup_studio.sh` | Installer: OBS, WebSocket, plugins, Hammerspoon, then runs the builder |
| `build_studio.py` | Builds scenes, layouts and recording settings over the WebSocket (`build`), then links the scenes with OBS closed (`finalize`) |
| `hammerspoon/obs_tool_picker.lua` | The two hotkey rings |
| `.mcp.json` | Registers [obs-mcp](https://github.com/royshil/obs-mcp) so Claude Code can control OBS |
| `CLAUDE.md` | Notes for Claude Code: the OBS WebSocket API, gotchas, conventions |

## Secrets

The OBS WebSocket password is never stored in this repo. The setup script keeps it in OBS's own config and exports `OBS_WEBSOCKET_PASSWORD` in `~/.zshrc`. Machine-specific notes go in `CLAUDE.local.md`, which is gitignored.
