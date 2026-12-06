"""NEXUS film renderer: builds Maple Street (hy_stadt) in the film's season, the cast with their seasonal outfits,
then renders a frame range. All direction values (positions, facing, motion clips, faces, mouth, blinking,
camera) come from nexus3d/film/filmlogik.py, so every render job produces identical frames.

Usage: blender -b --factory-startup -noaudio -P film.py -- --film F.json --zeilen ton/zeilen.json
       --figuren nexus/studio/figuren.json --assets assets --out frames --von 0 --bis 120
       [--breite 810] [--samples 16] [--jeder 1]
"""
import bpy, os, sys, json, math, time
HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
sys.path.insert(0, os.path.join(HIER, "..", "film"))
import hy_basis as B
import hy_figur, hy_stadt
import hy_posen as HP
import filmlogik as L
from mathutils import Vector

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def arg(n, d=None):
    return ARGS[ARGS.index(n) + 1] if n in ARGS else d


OUT = os.path.abspath(arg("--out", "frames"))
os.makedirs(OUT, exist_ok=True)
BREITE = int(arg("--breite", "810"))
SAMPLES = int(arg("--samples", "16"))
JEDER = int(arg("--jeder", "1"))
B.init(arg("--assets", "assets"))
film = L.lade(arg("--film"), arg("--zeilen"))
FPS = film.fps
GESAMT = int(math.ceil(film.dauer * FPS))
VON = int(arg("--von", "0"))
BIS = min(GESAMT, int(arg("--bis", str(GESAMT))))
LISTE = [int(x) for x in (arg("--liste", "") or "").split(",") if x.strip()]
if LISTE:   # probe: only these frames, split over the probe jobs
    LISTE = LISTE[int(arg("--teil", "0"))::max(1, int(arg("--teile", "1")))]

bpy.ops.wm.read_factory_settings(use_empty=True)
S = hy_stadt.baue_strasse(film.f.get("saison", "winter"), film.f.get("weihnachten", True))

# ---- cast with seasonal outfits
FIG = json.load(open(arg("--figuren"), encoding="utf-8"))["figuren"]
F = {}
for k, c in film.f["besetzung"].items():
    spec = json.loads(json.dumps(FIG[c["look_basis"]]))
    look = spec["look"]
    look["extras"] = [e for e in look.get("extras", []) if e not in c.get("extras_minus", [])] + c.get("extras_plus", [])
    for key in ("jackenfarbe", "muetzenfarbe", "schalfarbe"):
        if key in c:
            look[key] = c[key]
    p = film.pos(k, 0.0)
    F[k] = hy_figur.baue(k, spec, ort=(p[0], p[1], 0.17), yaw=0.0, groesse=L.G)
    hy_figur.sichtbar(F[k]["handy"], False)
BASIS = {k: HP.Basis(F[k]) for k in F}

cam = B.kamera("Filmkamera", (0, -8, 2), (0, 5, 1), 35, 5.6, (0, 5, 1))
bpy.context.scene.camera = cam
B.render_setup((BREITE, int(round(BREITE * 16 / 9 / 2)) * 2), 100, SAMPLES, transparent=False, exposure=S["exposure"])
B.compositor(mit_nebel=True)
sc = bpy.context.scene
sc.cycles.max_bounces = 4; sc.cycles.diffuse_bounces = 2; sc.cycles.glossy_bounces = 1
sc.cycles.light_sampling_threshold = 0.02
# Emissive meshes (snowflakes, bulbs, windows) are only seen, they do not need to be sampled as lights:
# thousands of emissive triangles in the light tree made probe frames take ~58 s. Real lighting comes from lamps.
for m_ in bpy.data.materials:
    try:
        m_.cycles.emission_sampling = "NONE"
    except AttributeError:
        pass
sc.world.mist_settings.start = 18; sc.world.mist_settings.depth = 110

# gift hidden until the reveal
geschenk = S["geschenk"]


def setze_sichtbar(ob, an):
    ob.hide_render = not an
    for c_ in ob.children_recursive:
        c_.hide_render = not an


def frame(t):
    for k, f in F.items():
        x, y = film.pos(k, t)
        f["root"].location = (x, y, 0.17)
        yw = film.yaw(k, t)
        BASIS[k].loc = Vector((x, y, 0.17))
        BASIS[k].yaw = yw
        f["root"].rotation_euler.z = yw
        HP.anwenden(f, film.pose(k, t), BASIS[k], mit_vorwaerts=False)
        alt, neu, w = film.mimik(k, t)
        werte = HP.mimik_mischen(HP.mimik_werte(alt), HP.mimik_werte(neu), w)
        HP.mimik_anwenden(f, werte, film.mund(k, t))
        bl = film.blinzeln(k, t)
        if bl > 0:
            for eye in f["augen"]:
                eye.scale = (1.0, 1.0, max(0.06, eye.scale[2] * (1 - bl)))
        setze_sichtbar(f["root"], film.anwesend(k, t))
        setze_sichtbar(f["handy"], False)       # the phone prop is not part of this story (setze_sichtbar re-shows children)
    if film.t_enthuellung is not None:
        offen = t >= film.t_enthuellung
        setze_sichtbar(geschenk, offen)
        setze_sichtbar(S["schneemann_schal"], not offen)
    pos, ziel, lens = film.kamera(t)
    if "schneefall" in S:
        S["schneefall"].setze(t, kamera=pos)
    cam.location = Vector(pos)
    cam.rotation_euler = (Vector(ziel) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens
    cam.data.dof.focus_distance = max(0.3, (Vector(ziel) - Vector(pos)).length)
    cam.data.dof.aperture_fstop = 2.8 if lens >= 45 else 5.6


log = {"von": VON, "bis": BIS, "fps": FPS, "breite": BREITE, "samples": SAMPLES, "bilder": []}
for i in (LISTE or range(VON, BIS, JEDER)):
    t = i / FPS
    frame(t)
    bpy.context.view_layer.update()
    sc.render.filepath = os.path.join(OUT, f"f_{i:05d}.png")
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    log["bilder"].append({"i": i, "s": round(time.time() - t0, 2), "shot": film.shot_bei(t)["typ"]})
    print("BILD", i, log["bilder"][-1]["shot"], log["bilder"][-1]["s"], flush=True)
json.dump(log, open(os.path.join(OUT, f"log_{(LISTE[0] if LISTE else VON):05d}.json"), "w"), indent=1)
print("FERTIG", flush=True)
