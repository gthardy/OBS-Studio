# Getting started

Everything you need to go from nothing to recording, on a Mac or a Windows PC. Do the steps in order. Where the two differ, follow the part for your computer.

## Before you start

- **Mac:** macOS 13 (Ventura) or newer. Apple Silicon or Intel both work.
- **Windows:** Windows 10 or 11, 64-bit, on an Intel or AMD processor. (Windows on ARM, like Snapdragon laptops, isn't supported yet: the add-ons don't come in an ARM version.)
- An admin account on that computer. OBS installs for everyone on the machine.
- An internet connection. The setup downloads OBS and a few add-ons.
- Your camera and microphone plugged in. A plugged-in camera gets picked over the built-in one.
- If this repo is private, you'll need access to it on GitHub first.

## 1. Download this project

### Mac

Open **Terminal** (press Command-Space, type `Terminal`, press Return) and run:

```bash
git clone https://github.com/gthardy/OBS-Studio.git
cd OBS-Studio
```

If your Mac asks to install "command line developer tools," click **Install**, wait for it to finish, then run those two lines again.

No Git? On the GitHub page click **Code → Download ZIP**, unzip it, then in Terminal type `cd ` (with a space), drag the unzipped folder into the Terminal window, and press Return.

### Windows

The easy way: on the GitHub page click **Code → Download ZIP**, then right-click the downloaded file and choose **Extract All**.

Got Git? Then in **Terminal** (or PowerShell) run:

```powershell
git clone https://github.com/gthardy/OBS-Studio.git
cd OBS-Studio
```

## 2. Run the setup

- **Mac:** in Terminal, run `bash setup_studio.sh`
- **Windows:** open the project folder and double-click **`setup.cmd`**. If Windows shows a blue "Windows protected your PC" box, click **More info → Run anyway**.

Either way it works out which computer it's on and runs the matching steps:

1. Installs OBS Studio (if you don't have it).
2. Turns on OBS's remote control (the WebSocket) with a password. The password is saved on your computer, never in this project.
3. Installs three OBS add-ons: Aitum Vertical, Draw and Background Removal.
4. Opens OBS and builds the scenes, layouts and recording settings.
5. Closes and reopens OBS once to link the horizontal and vertical scenes.
6. Installs the hotkey helper: Hammerspoon on a Mac, AutoHotkey on Windows. Both are free.

While it runs:

- **Mac:** click **Allow** when your Mac asks about the camera, microphone and screen recording. If macOS asks you to **quit and reopen OBS** for screen recording, click **Later**. Let the setup finish first, then quit OBS (Command-Q) and open it again.
- **Windows:** click **Yes** when Windows asks to let the OBS installer make changes. If Windows Firewall asks about OBS, **Cancel** is fine: only your own PC talks to OBS.
- Don't close OBS yourself while the setup is running.

When it's done, it prints a short summary of the hotkeys. **Close the Terminal window and open a new one** before you use Claude with this project. That's how the new password gets picked up.

Using a different camera than the one it picked? Run it like this the first time, with part of your camera's name:

```bash
OBS_CAMERA="FaceTime" bash setup_studio.sh          # Mac
```

```powershell
$env:OBS_CAMERA = "Brio"; .\setup.cmd               # Windows (PowerShell, in the project folder)
```

## 3. First launch

Open OBS (Applications folder on a Mac, Start menu on Windows). You'll see two scenes in the **Scenes** box at the bottom left:

- **Talking Head** is just you.
- **Screen Share** is your screen with you in the bottom-right corner.

To see the vertical video too, open the **Docks** menu at the top and turn on the three **Vertical** docks. Drag them wherever you like. OBS remembers.

## 4. Record

1. Click a scene: **Talking Head** or **Screen Share**. The vertical video follows along.
2. Click **Start Recording** (bottom right of OBS).
3. Switch scenes whenever you want while you're recording.
4. Click **Stop Recording**.

Your files land here:

- `Movies/OBS/Horizontal` (Mac) or `Videos\OBS\Horizontal` (Windows) holds the 16:9 video.
- `Movies/OBS/Vertical` (Mac) or `Videos\OBS\Vertical` (Windows) holds the 9:16 video. Same name, ending in `-vertical`.

## 5. The hotkeys

The hotkey helper starts by itself when you log in. Look for the little hammer icon in your Mac's menu bar, or the green **H** icon in the Windows system tray (you may need to click the **^** arrow to see it).

| | Mac | Windows |
|---|---|---|
| Pick your screen | **Control-Option-S** | **Ctrl+Alt+S** |
| Draw | **Control-Option-D** | **Ctrl+Alt+D** |

On a Mac the choices pop up in a ring around your mouse. On Windows they pop up as a menu next to your mouse. Either way, click one or press its number. **Esc** closes it without picking.

On Windows each pick takes about a second to reach OBS. A small note near your mouse confirms it.

### Pick your screen

- A big number shows up on each of your monitors, and the choices pop up next to your mouse.
- Click a monitor, or press its number.
- OBS switches to **Screen Share** and shows that monitor.

### Draw

| Key | Tool |
|---|---|
| 1 | Pen (red) |
| 2 | Highlighter (see-through yellow) |
| 3 | Line |
| 4 | Box |
| 5 | Circle |
| 6 | Off. Closes the Draw panel, keeps your marks on screen. |
| 7 | Clear. Wipes everything and closes the Draw panel. |

**Here's the part that trips people up.** You don't draw on your real screen. Picking a tool opens a panel inside OBS called **Draw**, which shows a live copy of your video. You draw **inside that panel** with your mouse, and the marks show up in both recordings.

- Drawing only works in the **Screen Share** scene.
- The big preview in the middle of OBS is for layout, not drawing. Everything's locked there so you can't drag things around by accident.
- Got two monitors? Put the Draw panel big on one and share the other.

On a Mac, if Hammerspoon asks for **Accessibility** access, allowing it is fine. The hotkeys work either way. If you allow it: System Settings → Privacy & Security → Accessibility, then switch Hammerspoon on.

## 6. Background blur (optional)

It's installed but switched off, because on a laptop it can make your video choppy.

- **Easiest option on a Mac:** use the Mac's own blur. With OBS open, click **Control Center** (top right of your screen) → **Video Effects** → **Portrait**, and slide the strength down for a soft look. It runs on your Mac's AI chip, so OBS doesn't slow down.
- **Easiest option on Windows:** if your PC has **Windows Studio Effects** (newer laptops with an AI chip), open **Settings → Bluetooth & devices → Cameras**, pick your camera and turn on **Background effects**. Not there? Your PC doesn't have it; use OBS's blur below.
- **OBS's blur:** in the Sources list right-click **Webcam** → **Filters**, then turn on the eye next to **Background Blur**. Do a test recording and watch for choppy video. On Windows it runs on the processor, so it's heavier there.

Either way it blurs everything that isn't you. None of them know how far away things are.

## 7. Use it with Claude

This folder is a Claude project. Claude can see what OBS is showing and change it for you.

1. Install [Claude Code](https://claude.com/claude-code) and [Node.js](https://nodejs.org) (Claude uses Node to talk to OBS).
2. Make sure OBS is open.
3. In a new Terminal window:

   ```bash
   cd OBS-Studio
   claude
   ```

4. If Claude Code asks whether to use the **obs** server from this project, say yes.

Then just ask. For example:

- "Switch to screen share and start recording."
- "Show me what the vertical video looks like right now."
- "Make my camera bigger in the screen share scene."
- "Add a third scene for a whiteboard."
- "My recording looks choppy. What's going on?"

Claude follows the rules in `CLAUDE.md`. It'll always ask before it goes live or touches streaming settings. Recording and layout changes it just does.

Want Claude to remember things about your setup, like your camera or how your monitors are arranged? Ask it to put them in `CLAUDE.local.md`. That file stays on your computer and never goes to GitHub.

## When something looks off

| What you see | What to do |
|---|---|
| Screen Share is black (Mac) | System Settings → Privacy & Security → **Screen Recording** (called **Screen & System Audio Recording** on newer macOS), turn on OBS, then quit and reopen OBS. Then press Control-Option-S and pick your monitor. |
| Screen Share is black (Windows) | Right-click **Desktop** in OBS's Sources → **Properties**, and set **Capture Method** to **Windows 10 (1903 and up)**. Laptops with two graphics chips often need this. |
| Camera is black (Mac) | System Settings → Privacy & Security → **Camera**, turn on OBS, then quit and reopen OBS. |
| Camera is black (Windows) | Settings → Privacy & security → **Camera**: turn on **Let desktop apps access your camera**. Close any other app using the camera (Teams, Zoom), then reopen OBS. |
| No sound in the recording (Mac) | System Settings → Privacy & Security → **Microphone**, turn on OBS. The mic follows your Mac's default input (System Settings → Sound → Input). |
| No sound in the recording (Windows) | Settings → Privacy & security → **Microphone**: turn on **Let desktop apps access your microphone**. The mic follows Windows' default input (Settings → System → Sound → Input). |
| Recording won't start (Windows) | OBS picked a hardware encoder your graphics card can't use. In OBS: **Settings → Output → Recording → Encoder**, choose **Software (x264)**. |
| Hotkeys do nothing | Mac: check the hammer icon is in your menu bar. If not, open Hammerspoon from Applications. Windows: check the green **H** icon is in the system tray. If not, run the setup again. |
| Video is choppy | Keep the background blur off. Open **Docks → Stats** while recording: if "frames missed due to rendering lag" keeps climbing, close other heavy apps. |
| Something got messed up | Run the setup again (`bash setup_studio.sh` on a Mac, `setup.cmd` on Windows). It's safe to re-run and puts the layouts back. It also resets any changes you made to those layouts. |

Still stuck? Open the folder in Claude (step 7) and describe what you see. Claude can look at OBS directly.
