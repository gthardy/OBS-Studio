# OBS Studio for coaches and consultants

A studio recording setup for OBS that installs and configures itself, plus a Claude project that can run it for you.

## Who this is for

Coaches, consultants, anybody who teaches on camera and wants studio-quality recordings.

- You want a talking-head video and a screen-share video.
- You want them in widescreen for YouTube and courses, and vertical for Reels, Shorts and TikTok.
- You'd like to record once and get both.

OBS can do all of that. It's free, and it's really powerful. It's also complicated. Plugins, canvases, scenes, encoders, permissions. Most people quit before they get a clean recording.

So the idea here is simple. You don't configure OBS. You run one command, it builds the studio, and from then on Claude can make changes for you in plain English.

## What you get

- **Two videos from one recording.** A 16:9 file and a 9:16 file, recorded at the same time, every time.
- **Two scenes, each with a vertical twin.**
  - *Talking Head* is just you, full frame.
  - *Screen Share* is your screen with you in the corner. In the vertical version you're on top and your screen is below.
  - Switch scenes and both videos switch together.
- **Pick a monitor with a hotkey.** Got two or three screens? Press **Control-Option-S** (Mac) or **Ctrl+Alt+S** (Windows), pick one, and that's the screen you're sharing.
- **Draw on your screen with a hotkey.** Press **Control-Option-D** (Mac) or **Ctrl+Alt+D** (Windows) and your tools pop up: pen, highlighter, line, box, circle. Your marks show up in both videos.
- **Background blur**, installed and ready, switched off by default. More on that in the guide.
- **Recording settings that hold up on a laptop.** 30 fps, your computer's hardware video encoder, and a recording format that survives a crash.
- **A Claude project.** Open this folder in Claude Code and just ask: "switch to screen share," "start recording," "move my camera to the left corner," "why is my video choppy?" Claude can see the canvas and fix it.

## Get started

You need a Mac or a Windows PC, an admin account, and about 10 minutes. The setup checks which one you're on and does the right thing.

**Mac:**

```bash
git clone https://github.com/gthardy/OBS-Studio.git
cd OBS-Studio
bash setup_studio.sh
```

**Windows:** download the project (`git clone`, or **Code → Download ZIP** on GitHub), then double-click **`setup.cmd`** in the folder.

That installs OBS, the plugins and the hotkeys, and builds the whole studio. On a Mac, click **Allow** when it asks about the camera, microphone and screen recording. On Windows, click **Yes** once when it asks to install OBS.

👉 **[GETTING-STARTED.md](GETTING-STARTED.md)** walks through every step: install, first launch, recording, the hotkeys, using it with Claude, and what to do when something looks off.

## What's in here

| File | What it does |
|---|---|
| `setup_studio.sh` | The one command on a Mac. Installs everything, then builds the studio. Safe to run again. Run from Git Bash on Windows, it hands off to the Windows setup. |
| `setup.cmd` / `setup_studio.ps1` | The same thing for Windows. Double-click `setup.cmd`; it runs `setup_studio.ps1`. |
| `build_studio.py` | Builds the scenes, layouts and recording settings on either system. The setup script runs it for you. |
| `hammerspoon/obs_tool_picker.lua` | The two hotkey rings on a Mac (monitor picker and drawing tools). |
| `windows/obs_picker.ahk` + `obs_picker.py` | The same two hotkeys on Windows, as pop-up menus. |
| `CLAUDE.md` | What Claude knows about OBS and how it's allowed to work here. |
| `.mcp.json` | Connects Claude Code to OBS. |

## Built on

- [OBS Studio](https://obsproject.com)
- [Aitum Vertical](https://github.com/Aitum/obs-vertical-canvas) for the 9:16 canvas
- [Draw](https://github.com/exeldro/obs-draw) for drawing on screen
- [Background Removal](https://github.com/royshil/obs-backgroundremoval) for blur
- [Hammerspoon](https://www.hammerspoon.org) for the hotkeys on a Mac, [AutoHotkey](https://www.autohotkey.com) on Windows
- [obs-mcp](https://github.com/royshil/obs-mcp) so Claude can talk to OBS

Every download is pinned to an exact version and checked against its checksum before it's installed. Your OBS password never goes in this repo.
