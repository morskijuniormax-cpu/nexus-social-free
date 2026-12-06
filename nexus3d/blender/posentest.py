"""Render-Test der neuen Bewegungen mit Nex (Blender 4.2, Cycles): jede Bewegung als kurze Bildfolge.

Aufruf: blender -b --factory-startup -P posentest.py -- --figuren figuren.json --assets DIR --out DIR
        [--fps 12] [--samples 16] [--breite 540] [--clips gehen,rennen,...]
Schreibt out/<nr>_<clip>_<bild>.png und out/posentest.json (Renderzeiten).
"""
import bpy, os, sys, json, math, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hy_basis as B
import hy_figur
import hy_posen

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def arg(n, d=None):
    return ARGS[ARGS.index(n) + 1] if n in ARGS else d


FIG = json.load(open(arg("--figuren", "figuren.json"), encoding="utf-8"))["figuren"]
OUT = os.path.abspath(arg("--out", "posen_out"))
FPS = int(arg("--fps", "12"))
SAMPLES = int(arg("--samples", "16"))
BREITE = int(arg("--breite", "540"))
CLIPS = (arg("--clips", "") or "gehen,rennen,springen,zeigen,winken,jubeln,haende_hoch_schock,achselzucken,"
         "kopfschuetteln,facepalm,objekt_geben,hinfallen").split(",")
os.makedirs(OUT, exist_ok=True)
B.init(arg("--assets", "assets"))

bpy.ops.wm.read_factory_settings(use_empty=True)
B.himmel()
B.sonne()
B.plane("Boden", 30, 30, (0, 0, 0), B.mat("Boden", "#9fb7a0", rough=0.9))
F = hy_figur.baue("nex", FIG["nex"], ort=(0, 0, 0), yaw=math.radians(-25))
basis = hy_posen.Basis(F)
kopf_z = F["kopf_z"]
cam = B.kamera("Kam", (1.7, -4.6, kopf_z * 0.62), (0, 0, kopf_z * 0.5), 40, 8.0, (0, 0, kopf_z * 0.5))
bpy.context.scene.camera = cam
B.render_setup((BREITE, int(BREITE * 16 / 9)), 100, SAMPLES, transparent=False, exposure=0.3)
B.compositor(mit_nebel=False)
sc = bpy.context.scene
log = {"fps": FPS, "samples": SAMPLES, "breite": BREITE, "clips": []}
for nr, clip in enumerate(CLIPS):
    dauer = hy_posen.P.clip_dauer(clip)
    dauer = 1.2 if dauer == math.inf else min(dauer + 0.2, 1.6)
    n = max(2, int(round(dauer * FPS)))
    zeiten = []
    for i in range(n):
        t = i / FPS
        hy_posen.anwenden(F, hy_posen.P.pose(clip, t), basis, mit_vorwaerts=False)
        bpy.context.view_layer.update()
        sc.render.filepath = os.path.join(OUT, f"{nr:02d}_{clip}_{i:03d}.png")
        t0 = time.time()
        bpy.ops.render.render(write_still=True)
        zeiten.append(round(time.time() - t0, 2))
    log["clips"].append({"clip": clip, "bilder": n, "s_pro_bild": round(sum(zeiten) / len(zeiten), 2)})
    print("CLIP", clip, n, "Bilder", log["clips"][-1]["s_pro_bild"], "s/Bild", flush=True)
    json.dump(log, open(os.path.join(OUT, "posentest.json"), "w"), indent=1)
print("FERTIG", flush=True)
