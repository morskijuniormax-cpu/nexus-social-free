"""Blender-Skript: rendert EINE Kamera eines Takes für die wiederverwendbare Clip-Bibliothek.

Ein Take = 10 s Handlung (300 Bilder) mit fertigen CC0-Figuren in einem fertigen Set.
Jede Kamera wird einmal gerendert; Videos schneiden später nur noch diese Clips (kein 3D pro Video).

  blender -b --factory-startup -noaudio -P nexus3d/clips/render_take.py -- \
      --assets assets --take kitchen --cam totale --frames 0:300:1 --engine EEVEE --out frames
"""
import argparse
import importlib.util
import json
import sys
import time
import traceback
from pathlib import Path

import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("lab_scene", HERE.parent / "lab" / "scene.py")
S = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(S)

_lspec = importlib.util.spec_from_file_location("clip_library", HERE / "library.py")
L = importlib.util.module_from_spec(_lspec)
_lspec.loader.exec_module(L)
TAKES = L.TAKES


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--assets", default="assets")
    ap.add_argument("--take", default="kitchen", choices=list(TAKES))
    ap.add_argument("--cam", default="totale")
    ap.add_argument("--frames", default="0:300:1")
    ap.add_argument("--engine", default="EEVEE", choices=list(S.ENGINES))
    ap.add_argument("--res", default="1080x1920")
    ap.add_argument("--samples", type=int, default=16)
    ap.add_argument("--out", default="frames")
    ap.add_argument("--shard", default="0")
    return ap.parse_args(argv)


def main():
    a = args()
    A = Path(a.assets).resolve()
    take = TAKES[a.take]
    cam_spec = take["cams"][a.cam]
    loc, tgt, lens = cam_spec["pos"], cam_spec["ziel"], cam_spec["mm"]
    out = Path(a.out).resolve() / f"{a.take}_{a.cam}"
    out.mkdir(parents=True, exist_ok=True)
    rep = {"take": a.take, "cam": a.cam, "engine": a.engine, "res": a.res, "samples": a.samples,
           "shard": a.shard, "frames": {}, "ok": False}
    t0 = time.time()
    try:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        sc = bpy.context.scene
        sc.render.fps = S.FPS
        sc.frame_start, sc.frame_end = 0, S.NFRAMES - 1
        rep["set_parts"] = getattr(S, take["set"])(A)
        S.lights()
        rep["human"] = S.load_human(A, getattr(S, take["human"]))
        try:
            rep["cat"] = S.load_cat_pilot(A, getattr(S, take["cat"]))
        except Exception as e:  # noqa: BLE001
            rep["cat_error"] = str(e)[:300]
        d = bpy.data.cameras.new(a.cam)
        d.lens = lens
        d.clip_start = 0.05
        cam = bpy.data.objects.new("CAM_" + a.cam, d)
        cam.location = loc
        cam.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        sc.collection.objects.link(cam)
        sc.camera = cam
        S.setup_render(a.engine, a.res, a.samples)
        rep["setup_s"] = round(time.time() - t0, 2)
        for f in S.frame_list(a.frames):
            sc.frame_set(f)
            sc.render.filepath = str(out / f"f_{f:05d}")
            t = time.time()
            bpy.ops.render.render(write_still=True)
            rep["frames"][str(f)] = round(time.time() - t, 3)
            print(f"[clip] {a.take}/{a.cam} Bild {f}: {rep['frames'][str(f)]:.2f} s", flush=True)
        rep["ok"] = True
    except Exception as e:  # noqa: BLE001
        rep["error"] = f"{e}\n{traceback.format_exc()[-1500:]}"
    rep["total_s"] = round(time.time() - t0, 2)
    (Path(a.out).resolve() / f"report_{a.take}_{a.cam}_{a.shard}.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1))
    if not rep["ok"]:
        print(rep.get("error"))
        sys.exit(1)


main()
