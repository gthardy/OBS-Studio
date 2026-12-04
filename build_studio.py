"""Build the dual-canvas studio (16:9 + 9:16) in OBS. Called by setup_studio.sh.

  python build_studio.py build      # OBS running: sources, scenes, layouts, recording settings
  python build_studio.py finalize   # OBS closed:  link scenes, vertical-plugin recording settings

Safe to re-run: existing sources/scenes are reused, layouts are re-applied.
Env: OBS_WEBSOCKET_PASSWORD (required), OBS_CAMERA (optional camera-name substring).
"""
import configparser
import ctypes
import ctypes.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path

OBS_DIR = Path.home() / "Library/Application Support/obs-studio"
REC_DIR = Path.home() / "Movies/OBS"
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
    cams = [n for n, i in inputs().items() if i["inputKind"].startswith(("macos-avcapture", "av_capture_input"))]
    if "Webcam" not in cams:
        if cams:
            req("SetInputName", {"inputName": cams[0], "newInputName": "Webcam"})
        else:
            uid, name = pick_camera()
            print(f"camera: {name}")
            req("CreateInput", {"sceneName": first_main_scene(req), "inputName": "Webcam",
                                "inputKind": "macos-avcapture", "inputSettings": {"device": uid, "device_name": name}})

    # Microphone: the global mic (Settings > Audio) records in every scene; else create one.
    mic1 = req("GetSpecialInputs").get("mic1")
    if "Microphone" not in inputs():
        if mic1:
            req("SetInputName", {"inputName": mic1, "newInputName": "Microphone"})
        else:
            req("CreateInput", {"sceneName": first_main_scene(req), "inputName": "Microphone",
                                "inputKind": "coreaudio_input_capture", "inputSettings": {"device_id": "default"}})

    # Main scenes.
    main_scenes = lambda: [s["sceneName"] for s in req("GetSceneList")["scenes"]]
    if "Talking Head" not in main_scenes():
        if "Scene" in main_scenes():
            req("SetSceneName", {"sceneName": "Scene", "newSceneName": "Talking Head"})
        else:
            req("CreateScene", {"sceneName": "Talking Head"})
    if "Screen Share" not in main_scenes():
        req("CreateScene", {"sceneName": "Screen Share"})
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

    # Background blur (Background Removal plugin): installed but OFF. It dropped 6-10% of frames on an M3 Air.
    filters = req("GetSourceFilterKindList")["sourceFilterKinds"]
    if "background_removal" in filters and not any(
            f["filterName"] == "Background Blur" for f in req("GetSourceFilterList", {"sourceName": "Webcam"})["filters"]):
        req("CreateSourceFilter", {"sourceName": "Webcam", "filterName": "Background Blur", "filterKind": "background_removal",
                                   "filterSettings": {"advanced": True, "blur_background": 8, "mask_expansion": 20,
                                                      "mask_every_x_frames": 3, "useGPU": "coreml"}})
        req("SetSourceFilterEnabled", {"sourceName": "Webcam", "filterName": "Background Blur", "filterEnabled": False})

    # Lock every layer so clicking in OBS's preview can't drag the layout around.
    for canvas, scene in all_canvases:
        q = {"sceneName": scene, **({"canvasUuid": canvas} if canvas else {})}
        for it in req("GetSceneItemList", q)["sceneItems"]:
            req("SetSceneItemLocked", {**q, "sceneItemId": it["sceneItemId"], "sceneItemLocked": True})

    # Recording: Simple mode, Apple hardware H.264, crash-safe Hybrid MP4.
    (REC_DIR / "Horizontal").mkdir(parents=True, exist_ok=True)
    (REC_DIR / "Vertical").mkdir(parents=True, exist_ok=True)
    for cat, name, val in [("Output", "Mode", "Simple"),
                           ("SimpleOutput", "FilePath", str(REC_DIR / "Horizontal")),
                           ("SimpleOutput", "RecFormat2", "hybrid_mp4"),
                           ("SimpleOutput", "RecEncoder", "apple_h264"),
                           ("SimpleOutput", "RecQuality", "Small")]:
        req("SetProfileParameter", {"parameterCategory": cat, "parameterName": name, "parameterValue": val})

    req("SetCurrentProgramScene", {"sceneName": "Talking Head"})
    print("build: ok")


def first_main_scene(req):
    return req("GetSceneList")["scenes"][-1]["sceneName"]  # OBS lists scenes bottom-up


# ---------- offline finalize (OBS must be closed: it rewrites these files on exit)

def finalize():
    ini = configparser.ConfigParser(strict=False, interpolation=None)
    ini.read(OBS_DIR / "user.ini")
    coll = ini.get("Basic", "SceneCollectionFile", fallback="Untitled.json")
    sc = OBS_DIR / "basic/scenes" / (coll if coll.endswith(".json") else f"{coll}.json")
    d = json.loads(sc.read_text())
    for s in d["sources"]:  # Aitum Vertical stores scene links in the main scene's settings
        if s["id"] == "scene" and s["name"] in LINKS:
            s.setdefault("settings", {})["canvas"] = [{"width": 1080, "height": 1920, "scene": LINKS[s["name"]]}]
    sc.write_text(json.dumps(d, indent=4))

    cf = OBS_DIR / "plugin_config/vertical-canvas/config.json"
    c = json.loads(cf.read_text())
    v = c["canvas"][0]
    v.update(recording_match_main=True, backtrack=False, record_path=str(REC_DIR / "Vertical"))
    cf.write_text(json.dumps(c))
    # No silent OBS updates: OBS 34 drops the per-user plugin folder these plugins live in.
    g = OBS_DIR / "global.ini"
    t = g.read_text() if g.exists() else ""
    if "EnableAutoUpdates=" in t:
        t = t.replace("EnableAutoUpdates=true", "EnableAutoUpdates=false")
    elif "[General]\n" in t:
        t = t.replace("[General]\n", "[General]\nEnableAutoUpdates=false\n", 1)
    else:
        t = "[General]\nEnableAutoUpdates=false\n\n" + t
    g.write_text(t)
    print(f"finalize: ok ({sc.name})")


if __name__ == "__main__":
    {"build": build, "finalize": finalize}[sys.argv[1] if len(sys.argv) > 1 else "build"]()
