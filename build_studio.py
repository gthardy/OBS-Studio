"""Build the dual-canvas studio (16:9 + 9:16) in OBS. Called by setup_studio.sh (macOS) and setup_studio.ps1 (Windows).

  python build_studio.py build      # OBS running: sources, scenes, layouts, recording settings
  python build_studio.py finalize   # OBS closed:  link scenes, vertical-plugin recording settings

Safe to re-run: existing sources/scenes are reused, layouts are re-applied.
Env: OBS_WEBSOCKET_PASSWORD (required), OBS_CAMERA (optional camera-name substring),
     OBS_ENCODER (optional, Windows: x264, nvenc, amd or qsv; default picks from the GPU).
"""
import configparser
import ctypes
import ctypes.util
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

IS_WIN = sys.platform == "win32"


def videos_dir():
    """The Windows Videos folder, wherever it lives (OneDrive often moves it)."""
    buf = ctypes.create_unicode_buffer(260)
    ctypes.windll.shell32.SHGetFolderPathW(None, 0x000E, None, 0, buf)  # CSIDL_MYVIDEO
    return Path(buf.value or Path.home() / "Videos")


if IS_WIN:
    OBS_DIR = Path(os.environ["APPDATA"]) / "obs-studio"
    REC_DIR = videos_dir() / "OBS"
else:
    OBS_DIR = Path.home() / "Library/Application Support/obs-studio"
    REC_DIR = Path.home() / "Movies/OBS"
CAMERA_KINDS = ("dshow_input",) if IS_WIN else ("macos-avcapture", "av_capture_input")
MIC_KIND = "wasapi_input_capture" if IS_WIN else "coreaudio_input_capture"
FPS = 30  # two 60 fps canvases dropped 35-48% of frames on an M3 Air; 30 drops none
V_TH, V_SS = "Talking Head (Vertical)", "Screen Share (Vertical)"
LINKS = {"Talking Head": V_TH, "Screen Share": V_SS}
CENTER, TOP, BOTTOM_RIGHT = 0, 4, 10  # OBS alignment flags


# ---------- machine discovery (no OBS calls: listing screen_capture displays crashed OBS 33.0.3)

def main_display():
    """(uuid, pixel width, pixel height) of the main display."""
    cg = ctypes.CDLL(ctypes.util.find_library("CoreGraphics"))
    cs = ctypes.CDLL("/System/Library/Frameworks/ColorSync.framework/ColorSync")
    cf = ctypes.CDLL(ctypes.util.find_library("CoreFoundation"))
    cg.CGMainDisplayID.restype = ctypes.c_uint32
    cg.CGDisplayCopyDisplayMode.restype = ctypes.c_void_p
    cg.CGDisplayCopyDisplayMode.argtypes = [ctypes.c_uint32]
    cg.CGDisplayModeGetPixelWidth.argtypes = cg.CGDisplayModeGetPixelHeight.argtypes = [ctypes.c_void_p]
    cg.CGDisplayModeGetPixelWidth.restype = cg.CGDisplayModeGetPixelHeight.restype = ctypes.c_size_t
    cs.CGDisplayCreateUUIDFromDisplayID.restype = ctypes.c_void_p
    cs.CGDisplayCreateUUIDFromDisplayID.argtypes = [ctypes.c_uint32]
    cf.CFUUIDCreateString.restype = ctypes.c_void_p
    cf.CFUUIDCreateString.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    cf.CFStringGetCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
    did = cg.CGMainDisplayID()
    s = cf.CFUUIDCreateString(None, cs.CGDisplayCreateUUIDFromDisplayID(did))
    buf = ctypes.create_string_buffer(64)
    cf.CFStringGetCString(s, buf, 64, 0x08000100)  # UTF-8
    mode = cg.CGDisplayCopyDisplayMode(did)
    return buf.value.decode(), cg.CGDisplayModeGetPixelWidth(mode), cg.CGDisplayModeGetPixelHeight(mode)


def pick_camera():
    cams = json.loads(subprocess.run(["system_profiler", "SPCameraDataType", "-json"],
                                     capture_output=True, text=True).stdout or "{}").get("SPCameraDataType", [])
    if not cams:
        sys.exit("No camera found. Plug one in and re-run.")
    want = os.environ.get("OBS_CAMERA", "").lower()
    # Prefer OBS_CAMERA, then a plugged-in camera (e.g. Logitech BRIO), then the built-in FaceTime,
    # then anything. iPhone Continuity cameras come and go, so they're last.
    rank = lambda c: (0 if want and want in c["_name"].lower() else
                      3 if "iphone" in c["_name"].lower() else
                      2 if "facetime" in c["_name"].lower() else 1)
    cam = min(cams, key=rank)
    return cam["spcamera_unique-id"], cam["_name"]


# ---------- Windows discovery. Here OBS lists the devices itself (the screen_capture crash above is macOS-only).

def list_items(req, source, prop):
    return req("GetInputPropertiesListPropertyItems", {"inputName": source, "propertyName": prop})["propertyItems"]


def pick_camera_windows(req):
    """Point Webcam (dshow_input) at the best camera, unless it already has one."""
    if req("GetInputSettings", {"inputName": "Webcam"})["inputSettings"].get("video_device_id"):
        return
    # OBS's own virtual camera shows up as a camera on Windows; picking it would loop OBS into itself.
    cams = [i for i in list_items(req, "Webcam", "video_device_id")
            if i["itemValue"] and "obs virtual camera" not in i["itemName"].lower()]
    if not cams:
        # Keep building: the screen-share scenes work without a camera, and a re-run fills Webcam in.
        print("WARNING: no camera found. Webcam is empty for now: plug one in and run the setup again.")
        return
    want = os.environ.get("OBS_CAMERA", "").lower()
    # Prefer OBS_CAMERA, then a plugged-in camera, then the laptop's built-in one, then virtual cameras.
    rank = lambda i: (0 if want and want in i["itemName"].lower() else
                      3 if "virtual" in i["itemName"].lower() else
                      2 if re.search(r"integrated|built-in|internal", i["itemName"], re.I) else 1)
    cam = min(cams, key=rank)
    print(f"camera: {cam['itemName']}")
    req("SetInputSettings", {"inputName": "Webcam", "inputSettings": {"video_device_id": cam["itemValue"]}})


MONITOR = re.compile(r"(\d+)x(\d+) @ (-?\d+),(-?\d+)(?![\d,])")  # OBS's "<name>: WxH @ X,Y" label


def desktop_windows(req, created):
    """Pixel size of the monitor Desktop shows. A new Desktop gets the main monitor (the one at 0,0)."""
    items = [(i, MONITOR.search(i["itemName"])) for i in list_items(req, "Desktop", "monitor_id")]
    items = [(i, m) for i, m in items if m]
    if not items:
        sys.exit("OBS doesn't list any monitors for screen capture.")
    current = req("GetInputSettings", {"inputName": "Desktop"})["inputSettings"].get("monitor_id")
    item, m = next(((i, m) for i, m in items if not created and i["itemValue"] == current),
                   next(((i, m) for i, m in items if m.group(3, 4) == ("0", "0")), items[0]))
    if item["itemValue"] != current:
        req("SetInputSettings", {"inputName": "Desktop", "inputSettings": {"monitor_id": item["itemValue"]}})
    return int(m.group(1)), int(m.group(2))


def encoder_windows():
    """Simple-mode encoder for this PC's GPU. OBS has no fallback: an encoder the GPU lacks fails at Start Recording."""
    if os.environ.get("OBS_ENCODER"):
        return os.environ["OBS_ENCODER"]
    gpus = subprocess.run(["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_VideoController).Name"],
                          capture_output=True, text=True).stdout.lower()
    for key, enc in (("nvidia", "nvenc"), ("radeon", "amd"), ("amd", "amd"), ("intel", "qsv")):
        if key in gpus:
            return enc
    return "x264"


# ---------- live build

def build():
    import obsws_python as obs
    cl = obs.ReqClient(host="localhost", port=4455, password=os.environ["OBS_WEBSOCKET_PASSWORD"], timeout=15)
    req = lambda t, d=None: cl.send(t, d or {}, raw=True)

    V = next((c["canvasUuid"] for c in req("GetCanvasList")["canvases"] if c["canvasName"] == "Aitum Vertical"), None)
    if not V:
        sys.exit("Vertical canvas not found: is the Aitum Vertical plugin installed and loaded?")

    req("SetVideoSettings", {"fpsNumerator": FPS, "fpsDenominator": 1,
                             "baseWidth": 1920, "baseHeight": 1080, "outputWidth": 1920, "outputHeight": 1080})

    inputs = lambda: {i["inputName"]: i for i in req("GetInputList")["inputs"]}

    # Webcam: reuse/rename an existing camera input, else create one.
    cams = [n for n, i in inputs().items() if i["inputKind"].startswith(CAMERA_KINDS)]
    if "Webcam" not in cams:
        if cams:
            req("SetInputName", {"inputName": cams[0], "newInputName": "Webcam"})
        elif IS_WIN:  # the device list comes from the input itself, so create it first, then choose
            req("CreateInput", {"sceneName": first_main_scene(req), "inputName": "Webcam",
                                "inputKind": "dshow_input", "inputSettings": {}})
        else:
            uid, name = pick_camera()
            print(f"camera: {name}")
            req("CreateInput", {"sceneName": first_main_scene(req), "inputName": "Webcam",
                                "inputKind": "macos-avcapture", "inputSettings": {"device": uid, "device_name": name}})
    if IS_WIN:
        pick_camera_windows(req)

    # Microphone: the global mic (Settings > Audio) records in every scene; else create one.
    mic1 = req("GetSpecialInputs").get("mic1")
    if "Microphone" not in inputs():
        if mic1:
            req("SetInputName", {"inputName": mic1, "newInputName": "Microphone"})
        else:
            req("CreateInput", {"sceneName": first_main_scene(req), "inputName": "Microphone",
                                "inputKind": MIC_KIND, "inputSettings": {"device_id": "default"}})

    # Main scenes.
    main_scenes = lambda: [s["sceneName"] for s in req("GetSceneList")["scenes"]]
    if "Talking Head" not in main_scenes():
        if "Scene" in main_scenes():
            req("SetSceneName", {"sceneName": "Scene", "newSceneName": "Talking Head"})
        else:
            req("CreateScene", {"sceneName": "Talking Head"})
    if "Screen Share" not in main_scenes():
        req("CreateScene", {"sceneName": "Screen Share"})
    if IS_WIN:
        # Windows screen capture has no system audio; OBS's global "Desktop Audio" records it instead.
        created = "Desktop" not in inputs()
        if created:
            req("CreateInput", {"sceneName": "Screen Share", "inputName": "Desktop", "inputKind": "monitor_capture",
                                "inputSettings": {"capture_cursor": True}})
        disp_w, disp_h = desktop_windows(req, created)
        # A fresh OBS skips its global Desktop Audio when it found no speakers (e.g. over Remote Desktop).
        if not req("GetSpecialInputs").get("desktop1") and "Desktop Audio" not in inputs():
            req("CreateInput", {"sceneName": "Screen Share", "inputName": "Desktop Audio",
                                "inputKind": "wasapi_output_capture", "inputSettings": {"device_id": "default"}})
    else:
        disp_uuid, disp_w, disp_h = main_display()
        if "Desktop" not in inputs():
            req("CreateInput", {"sceneName": "Screen Share", "inputName": "Desktop", "inputKind": "screen_capture",
                                "inputSettings": {"type": 0, "show_cursor": True, "display_uuid": disp_uuid}})
    # Drawing layer (Draw plugin) sits on Desktop in both screen scenes; sized to the screen's pixels so marks line up.
    kinds = req("GetInputKindList")["inputKinds"]
    has_draw = "draw_source" in kinds
    if has_draw and "Screen Draw" not in inputs():
        req("CreateInput", {"sceneName": "Screen Share", "inputName": "Screen Draw", "inputKind": "draw_source",
                            "inputSettings": {"width": disp_w, "height": disp_h}})
    elif has_draw and IS_WIN:  # re-run: keep the layer the size of the monitor Desktop shows (disp_* follows it here)
        req("SetInputSettings", {"inputName": "Screen Draw", "inputSettings": {"width": disp_w, "height": disp_h}})

    # Vertical scenes.
    v_scenes = lambda: [s["sceneName"] for s in req("GetSceneList", {"canvasUuid": V})["scenes"]]
    if V_TH not in v_scenes():
        if "Vertical Scene" in v_scenes():
            req("SetSceneName", {"sceneName": "Vertical Scene", "canvasUuid": V, "newSceneName": V_TH})
        else:
            req("CreateScene", {"sceneName": V_TH, "canvasUuid": V})
    if V_SS not in v_scenes():
        req("CreateScene", {"sceneName": V_SS, "canvasUuid": V})

    uuid = {n: i["inputUuid"] for n, i in inputs().items()}
    all_canvases = [(None, s["sceneName"]) for s in req("GetSceneList")["scenes"]] + \
                   [(V, s["sceneName"]) for s in req("GetSceneList", {"canvasUuid": V})["scenes"]]

    def item(scene, source, canvas=None):
        """Scene item id for source in scene, adding it if missing. canvasUuid also scopes source lookup, so add by UUID."""
        q = {"sceneName": scene, **({"canvasUuid": canvas} if canvas else {})}
        for it in req("GetSceneItemList", q)["sceneItems"]:
            if it["sourceName"] == source:
                return it["sceneItemId"]
        return req("CreateSceneItem", {**q, "sourceUuid": uuid[source]})["sceneItemId"]

    # Wait for the camera to report its real size; crops are derived from it.
    th = item("Talking Head", "Webcam")
    for _ in range(20):
        t = req("GetSceneItemTransform", {"sceneName": "Talking Head", "sceneItemId": th})["sceneItemTransform"]
        if t["sourceWidth"]:
            break
        time.sleep(0.5)
    cw, ch = t["sourceWidth"] or 1920, t["sourceHeight"] or 1080

    def crop_lr(w, h):
        """Left/right crop so the camera fills a w x h box (cameras are wider than these boxes)."""
        return max(0, int((cw - ch * w / h) / 2))

    def place(scene, source, x, y, w, h, align=CENTER, crop=0, canvas=None):
        q = {"sceneName": scene, **({"canvasUuid": canvas} if canvas else {})}
        req("SetSceneItemTransform", {**q, "sceneItemId": item(scene, source, canvas), "sceneItemTransform": {
            "positionX": x, "positionY": y, "alignment": align, "boundsType": "OBS_BOUNDS_SCALE_INNER",
            "boundsWidth": w, "boundsHeight": h, "boundsAlignment": CENTER, "cropLeft": crop, "cropRight": crop}})

    # Horizontal: full-frame camera; screen with camera bottom-right.
    place("Talking Head", "Webcam", 960, 540, 1920, 1080)
    place("Screen Share", "Desktop", 960, 540, 1920, 1080)
    place("Screen Share", "Webcam", 1880, 1040, 480, 270, align=BOTTOM_RIGHT)
    # Vertical: camera fills frame; screen scenes put the talking head on top, screen below (the house standard).
    place(V_TH, "Webcam", 540, 960, 1080, 1920, crop=crop_lr(1080, 1920), canvas=V)
    place(V_SS, "Webcam", 540, 0, 1080, 1220, align=TOP, crop=crop_lr(1080, 1220), canvas=V)
    place(V_SS, "Desktop", 540, 1220, 1080, 700, align=TOP, canvas=V)
    if has_draw:  # added after Desktop/Webcam, so it's on top of them
        place("Screen Share", "Screen Draw", 960, 540, 1920, 1080)
        place(V_SS, "Screen Draw", 540, 1220, 1080, 700, align=TOP, canvas=V)
    else:
        print("note: Draw plugin not loaded, skipped the drawing layer")

    # A mic that isn't OBS's global mic only records in scenes that contain it.
    if req("GetSpecialInputs").get("mic1") != "Microphone":
        item("Screen Share", "Microphone")
    # Same for a Desktop Audio this build created (Windows): it lives in Screen Share, so add it to Talking Head.
    if "Desktop Audio" in uuid and req("GetSpecialInputs").get("desktop1") != "Desktop Audio":
        item("Talking Head", "Desktop Audio")

    # Background blur (Background Removal plugin): installed but OFF. It dropped 6-10% of frames on an M3 Air.
    filters = req("GetSourceFilterKindList")["sourceFilterKinds"]
    if "background_removal" in filters and not any(
            f["filterName"] == "Background Blur" for f in req("GetSourceFilterList", {"sourceName": "Webcam"})["filters"]):
        req("CreateSourceFilter", {"sourceName": "Webcam", "filterName": "Background Blur", "filterKind": "background_removal",
                                   "filterSettings": {"advanced": True, "blur_background": 8, "mask_expansion": 20,
                                                      "mask_every_x_frames": 3,
                                                      # 1.4.1 has no DirectML; CUDA needs NVIDIA's toolkit installed.
                                                      "useGPU": "cpu" if IS_WIN else "coreml"}})
        req("SetSourceFilterEnabled", {"sourceName": "Webcam", "filterName": "Background Blur", "filterEnabled": False})

    # Lock every layer so clicking in OBS's preview can't drag the layout around.
    for canvas, scene in all_canvases:
        q = {"sceneName": scene, **({"canvasUuid": canvas} if canvas else {})}
        for it in req("GetSceneItemList", q)["sceneItems"]:
            req("SetSceneItemLocked", {**q, "sceneItemId": it["sceneItemId"], "sceneItemLocked": True})

    # Recording: Simple mode, hardware H.264 (Apple's on a Mac, the GPU's on Windows), crash-safe Hybrid MP4.
    encoder = encoder_windows() if IS_WIN else "apple_h264"
    print(f"encoder: {encoder}")
    (REC_DIR / "Horizontal").mkdir(parents=True, exist_ok=True)
    (REC_DIR / "Vertical").mkdir(parents=True, exist_ok=True)
    for cat, name, val in [("Output", "Mode", "Simple"),
                           ("SimpleOutput", "FilePath", str(REC_DIR / "Horizontal")),
                           ("SimpleOutput", "RecFormat2", "hybrid_mp4"),
                           ("SimpleOutput", "RecEncoder", encoder),
                           ("SimpleOutput", "RecQuality", "Small")]:
        req("SetProfileParameter", {"parameterCategory": cat, "parameterName": name, "parameterValue": val})

    req("SetCurrentProgramScene", {"sceneName": "Talking Head"})
    print("build: ok")


def first_main_scene(req):
    return req("GetSceneList")["scenes"][-1]["sceneName"]  # OBS lists scenes bottom-up


# ---------- offline finalize (OBS must be closed: it rewrites these files on exit)

def finalize():
    # OBS's files are UTF-8 (sometimes with a BOM); Python on Windows would otherwise use the local code page.
    read = lambda p: p.read_text(encoding="utf-8-sig")
    write = lambda p, t: p.write_text(t, encoding="utf-8")
    ini = configparser.ConfigParser(strict=False, interpolation=None)
    ini.read(OBS_DIR / "user.ini", encoding="utf-8-sig")
    coll = ini.get("Basic", "SceneCollectionFile", fallback="Untitled.json")
    sc = OBS_DIR / "basic/scenes" / (coll if coll.endswith(".json") else f"{coll}.json")
    d = json.loads(read(sc))
    for s in d["sources"]:  # Aitum Vertical stores scene links in the main scene's settings
        if s["id"] == "scene" and s["name"] in LINKS:
            s.setdefault("settings", {})["canvas"] = [{"width": 1080, "height": 1920, "scene": LINKS[s["name"]]}]
    write(sc, json.dumps(d, indent=4))

    cf = OBS_DIR / "plugin_config/vertical-canvas/config.json"
    c = json.loads(read(cf))
    v = c["canvas"][0]
    v.update(recording_match_main=True, backtrack=False, record_path=str(REC_DIR / "Vertical"))
    write(cf, json.dumps(c))
    # No silent OBS updates: on macOS OBS 34 drops the per-user plugin folder these plugins live in,
    # and on both platforms a new OBS can break the pinned plugins.
    g = OBS_DIR / "global.ini"
    t = read(g) if g.exists() else ""
    if "EnableAutoUpdates=" in t:
        t = t.replace("EnableAutoUpdates=true", "EnableAutoUpdates=false")
    elif "[General]\n" in t:
        t = t.replace("[General]\n", "[General]\nEnableAutoUpdates=false\n", 1)
    else:
        t = "[General]\nEnableAutoUpdates=false\n\n" + t
    write(g, t)
    print(f"finalize: ok ({sc.name})")


if __name__ == "__main__":
    {"build": build, "finalize": finalize}[sys.argv[1] if len(sys.argv) > 1 else "build"]()
