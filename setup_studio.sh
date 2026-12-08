#!/bin/bash
# One-command OBS studio setup for macOS: horizontal 16:9 + vertical 9:16, recorded together.
# On Windows, run setup.cmd instead (or this script from Git Bash: it hands off to setup_studio.ps1).
#
#   ./setup_studio.sh
#
# What it does (safe to re-run):
#   1. Installs OBS Studio if missing (official GitHub release, checksum-verified)
#   2. Turns on the OBS WebSocket server with a password
#   3. Installs the plugins (checksum-verified): Aitum Vertical, Draw, Background Removal
#   4. Launches OBS and builds the scenes, layouts, drawing layer and recording settings
#   5. Restarts OBS once to link scenes and sync vertical recording
#   6. Installs Hammerspoon and the hotkey pickers: Control-Option-D (draw tools), Control-Option-S (monitor)
#
# The person running it only has to click "Allow" on macOS's camera, microphone and
# screen-recording prompts the first time OBS opens.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
case "$(uname -s)" in
  Darwin) ;;
  MINGW*|MSYS*|CYGWIN*)  # Git Bash on Windows: the Windows setup lives in PowerShell
    exec powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$(cygpath -w "$HERE/setup_studio.ps1")" ;;
  *) printf '\n\033[31mERROR: This setup supports macOS and Windows only. On Windows, run setup.cmd.\033[0m\n' >&2; exit 1 ;;
esac
OBS_VERSION="33.0.3"
OBS_SHA_APPLE="92212873b6f84c54285203cac3f846590ac00dfad76b312cf266100ff5edf0c8"
OBS_SHA_INTEL="45269723d1265563524cb3d635fe090a0b0e1104e3a2eb02ee5355bd16742903"
VERT_VERSION="1.6.8"
VERT_SHA="a30bd031e9fee0e1475ec2e3749cd796186d7b61be215e03aeb7f26104eebc34"
DRAW_VERSION="0.3.3"   # unsigned pkg; checksum matches the release notes
DRAW_SHA="2db1699ef62c48fb76a9dae2c2b56bba96aacb212f8a1324b5b801f58a7234a7"
BGR_VERSION="1.4.1"    # not 1.5.0: that pre-release can't load its model
BGR_SHA="62457287fac42a6fcf4d2f90fa8a52219ef9f7264e3029d663061f690d0776ea"
HS_VERSION="1.1.1"
HS_SHA="11bb1c90faf5427f37c7bd4fe7eab9774ae43e1d5cb020c5b3088dac32849efa"

OBS_DIR="$HOME/Library/Application Support/obs-studio"
WS_CONFIG="$OBS_DIR/plugin_config/obs-websocket/config.json"
# ponytail: legacy per-user plugin folder; OBS 33 still loads it, OBS 34 drops it. Move when OBS 34 ships.
PLUGIN_DIR="$OBS_DIR/plugins"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

say()  { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
die()  { printf '\n\033[31mERROR: %s\033[0m\n' "$*" >&2; exit 1; }
fetch() { curl -fL --retry 3 -o "$2" "$1"; }
check() { [ "$(shasum -a 256 "$1" | cut -d' ' -f1)" = "$2" ] || die "checksum mismatch for $(basename "$1")"; }
quit_obs() {
  pgrep -x OBS >/dev/null || return 0
  osascript -e 'quit app "OBS"' >/dev/null 2>&1 || true
  for _ in $(seq 1 30); do pgrep -x OBS >/dev/null || return 0; sleep 1; done
  die "OBS didn't quit. Close it (Cmd-Q) and re-run."
}
start_obs() {
  open -a OBS --args --disable-missing-files-check
  for _ in $(seq 1 120); do nc -z localhost 4455 2>/dev/null && { sleep 3; return 0; }; sleep 1; done
  die "OBS didn't open its WebSocket. If macOS is asking for permissions, click Allow and re-run."
}

# 1. OBS --------------------------------------------------------------------
if [ -d /Applications/OBS.app ]; then
  say "OBS already installed ($(defaults read /Applications/OBS.app/Contents/Info.plist CFBundleShortVersionString))"
else
  if [ "$(uname -m)" = "arm64" ]; then flavor=Apple; sha=$OBS_SHA_APPLE; else flavor=Intel; sha=$OBS_SHA_INTEL; fi
  say "Downloading OBS $OBS_VERSION ($flavor)"
  fetch "https://github.com/obsproject/obs-studio/releases/download/$OBS_VERSION/OBS-Studio-$OBS_VERSION-macOS-$flavor.dmg" "$WORK/obs.dmg"
  check "$WORK/obs.dmg" "$sha"
  mnt="$WORK/mnt"; mkdir -p "$mnt"
  hdiutil attach -nobrowse -quiet -mountpoint "$mnt" "$WORK/obs.dmg"
  ditto "$mnt/OBS.app" /Applications/OBS.app
  hdiutil detach -quiet "$mnt"
  xattr -dr com.apple.quarantine /Applications/OBS.app 2>/dev/null || true
fi
quit_obs

# 2. WebSocket --------------------------------------------------------------
say "Turning on the OBS WebSocket"
mkdir -p "$(dirname "$WS_CONFIG")"
PW="${OBS_WEBSOCKET_PASSWORD:-}"
[ -z "$PW" ] && [ -f "$WS_CONFIG" ] && PW=$(/usr/bin/python3 -c 'import json,sys;print(json.load(open(sys.argv[1])).get("server_password",""))' "$WS_CONFIG")
[ -z "$PW" ] && PW=$(LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c 16)
/usr/bin/python3 - "$WS_CONFIG" "$PW" <<'EOF'
import json, os, sys
path, pw = sys.argv[1], sys.argv[2]
c = json.load(open(path)) if os.path.exists(path) else {}
c.update(server_enabled=True, auth_required=True, server_password=pw, server_port=4455,
         first_load=False, alerts_enabled=False)
json.dump(c, open(path, "w"), indent=2)
EOF
export OBS_WEBSOCKET_PASSWORD="$PW"
grep -q 'OBS_WEBSOCKET_PASSWORD' "$HOME/.zshrc" 2>/dev/null || \
  echo "export OBS_WEBSOCKET_PASSWORD=\"$PW\"" >> "$HOME/.zshrc"

# Skip OBS's first-run auto-configuration wizard on a fresh install.
[ -f "$OBS_DIR/user.ini" ] || printf '[General]\nFirstRun=true\n' > "$OBS_DIR/user.ini"

# 3. Plugins ---------------------------------------------------------------
install_plugin() {  # label, bundle name, pkg url, sha256
  if [ -d "$PLUGIN_DIR/$2" ]; then say "$1 already installed"; return; fi
  say "Installing $1"
  fetch "$3" "$WORK/$2.pkg"
  check "$WORK/$2.pkg" "$4"
  pkgutil --expand-full "$WORK/$2.pkg" "$WORK/$2.x"
  plugin=$(find "$WORK/$2.x" -type d -name "$2" -prune | head -1)
  [ -n "$plugin" ] || die "$2 not found inside its installer"
  mkdir -p "$PLUGIN_DIR"
  ditto "$plugin" "$PLUGIN_DIR/$2"   # per-user folder: no admin password needed
}
install_plugin "Aitum Vertical $VERT_VERSION" vertical-canvas.plugin \
  "https://github.com/Aitum/obs-vertical-canvas/releases/download/$VERT_VERSION/vertical-canvas-macos-universal.pkg" "$VERT_SHA"
install_plugin "Draw $DRAW_VERSION" draw-dock.plugin \
  "https://github.com/exeldro/obs-draw/releases/download/$DRAW_VERSION/draw-dock-$DRAW_VERSION-macos-universal.pkg" "$DRAW_SHA"
install_plugin "Background Removal $BGR_VERSION" obs-backgroundremoval.plugin \
  "https://github.com/royshil/obs-backgroundremoval/releases/download/$BGR_VERSION/obs-backgroundremoval-$BGR_VERSION-macos-universal.pkg" "$BGR_SHA"

# 4. Build ------------------------------------------------------------------
if ! command -v uv >/dev/null; then
  say "Installing uv (runs the Python builder)"
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi
say "Starting OBS (click Allow on any macOS permission prompts)"
start_obs
say "Building scenes and recording settings"
uv run -q --with obsws-python python "$HERE/build_studio.py" build

# 5. Finalize (needs OBS closed) --------------------------------------------
say "Linking scenes and syncing vertical recording"
quit_obs
uv run -q python "$HERE/build_studio.py" finalize
start_obs

# 6. Hotkey pickers (Hammerspoon) -------------------------------------------
if [ -d /Applications/Hammerspoon.app ]; then
  say "Hammerspoon already installed"
else
  say "Installing Hammerspoon $HS_VERSION"
  fetch "https://github.com/Hammerspoon/hammerspoon/releases/download/$HS_VERSION/Hammerspoon-$HS_VERSION.zip" "$WORK/hs.zip"
  check "$WORK/hs.zip" "$HS_SHA"
  ditto -x -k "$WORK/hs.zip" /Applications
fi
mkdir -p "$HOME/.hammerspoon"
cp "$HERE/hammerspoon/obs_tool_picker.lua" "$HOME/.hammerspoon/obs_tool_picker.lua"
# Load the pickers once; don't clobber an existing Hammerspoon config.
if ! grep -q obs_tool_picker "$HOME/.hammerspoon/init.lua" 2>/dev/null; then
  printf '\nhs.autoLaunch(true)\ndofile(hs.configdir .. "/obs_tool_picker.lua")\n' >> "$HOME/.hammerspoon/init.lua"
fi
defaults write org.hammerspoon.Hammerspoon MJShowDockIconKey -bool false
killall Hammerspoon 2>/dev/null || true
for _ in $(seq 1 20); do pgrep -x Hammerspoon >/dev/null || break; sleep 0.5; done
open -a Hammerspoon

say "Done. Press Start Recording: files go to ~/Movies/OBS/Horizontal and ~/Movies/OBS/Vertical."
cat <<'MSG'
  - Vertical preview: Docks menu → turn on the three 'Vertical' docks.
  - Control-Option-S: pick which monitor to share (switches to Screen Share).
  - Control-Option-D: pick a draw tool (opens the Draw panel; draw inside that panel).
    7 = Clear (closes the panel), 6 = Off.
  - Background blur is installed but off (Webcam → Filters → Background Blur).
    On a MacBook Air, macOS Portrait mode (Control Center → Video Effects) is lighter.
  - If Hammerspoon asks for Accessibility, allowing it is fine; the pickers don't need it.
MSG
