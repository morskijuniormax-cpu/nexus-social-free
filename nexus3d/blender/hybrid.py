"""NEXUS Hybrid-Renderer (Blender 4.2, Cycles).

Modus "platte":  rendert Hintergründe (Welt ohne Figuren) für Kameraeinstellungen – einmal pro Welt/Einstellung,
                 danach wiederverwendbar.
Modus "figuren": rendert nur die animierten Figuren vor transparentem Hintergrund (Welt bleibt für Licht,
                 Schatten und Reflexe in der Szene, ist aber für die Kamera unsichtbar; der Boden fängt Schatten).

Aufruf: blender -b --factory-startup -P hybrid.py -- --modus platte|figuren --welt schulhof --plan plan.json
        --figuren figuren.json --assets DIR --out DIR [--setups a,b] [--job N] [--samples N] [--prozent P]
"""
import bpy, os, sys, json, time, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hy_basis as B
import hy_figur, hy_welten, hy_anim

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def arg(n, d=None):
    return ARGS[ARGS.index(n) + 1] if n in ARGS else d


MODUS = arg("--modus", "platte")
WELT = arg("--welt", "schulhof")
PLAN = json.load(open(arg("--plan", "plan.json"), encoding="utf-8"))
FIG = json.load(open(arg("--figuren", "figuren.json"), encoding="utf-8"))["figuren"]
OUT = os.path.abspath(arg("--out", "out"))
SAMPLES = int(arg("--samples", "40" if MODUS == "platte" else "12"))
PROZENT = int(arg("--prozent", "100" if MODUS == "platte" else "70"))
JOB = int(arg("--job", "0"))
CANVAS = tuple(PLAN["canvas"])          # z. B. (1350, 2400) = 1,25 × 1080×1920
OVERSCAN = PLAN["overscan"]
os.makedirs(OUT, exist_ok=True)
B.init(arg("--assets", "assets"))
LOG = {"modus": MODUS, "welt": WELT, "job": JOB, "bilder": [], "start": time.time()}

t_aufbau = time.time()
bpy.ops.wm.read_factory_settings(use_empty=True)
cast = PLAN["besetzung"]
kopf_z = {}
F = {}
groessen = {k: (0.32 if int(FIG[k].get("alter", 17)) <= 16 else 0.34) for k in cast}
for k in cast:
    kopf_z[k] = (hy_figur.Z_SHOULDER + 0.05 + 0.13 + hy_figur.HEAD_H / 2) * groessen[k]
W = hy_welten.WELTEN[WELT](cast, kopf_z)
welt_objekte = set(bpy.data.objects)

if MODUS == "figuren":
    for k in cast:
        x, y, yaw = W["marks"][k]
        F[k] = hy_figur.baue(k, FIG[k], ort=(x, y, 0), yaw=yaw, groesse=groessen[k])

cams = {}
for name, (loc, tgt, lens, fstop, focus) in W["setups"].items():
    cams[name] = B.kamera(f"Kam_{name}", loc, tgt, lens, fstop, focus, overscan=OVERSCAN)

if MODUS == "platte":
    B.render_setup(CANVAS, PROZENT, SAMPLES, transparent=False, exposure=W["exposure"])
    B.compositor(mit_nebel=True)
else:
    B.render_setup(CANVAS, PROZENT, SAMPLES, transparent=True, exposure=W["exposure"])
    B.compositor(mit_nebel=False)
    mx, my = W["mitte"]
    for o in welt_objekte:
        if o.type in ("LIGHT", "CAMERA"):
            continue
        if o == W["boden"]:
            o.is_shadow_catcher = True
            continue
        try:
            o.visible_camera = False
        except Exception:
            pass
        # weit entfernte Objekte (Wolken, ferne Gebäude) tragen kaum Licht bei → ganz weglassen
        p = o.matrix_world.translation
        if math.hypot(p.x - mx, p.y - my) > 45 and o.parent is None and o.type == "MESH":
            o.hide_render = True
LOG["aufbau_s"] = round(time.time() - t_aufbau, 1)
print("AUFBAU", LOG["aufbau_s"], "s", flush=True)

sc = bpy.context.scene


def render(pfad):
    sc.render.filepath = pfad
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    return round(time.time() - t0, 2)


if MODUS == "platte":
    for s in (arg("--setups", "") or "").split(","):
        if not s:
            continue
        if s not in cams:
            B.warn(f"Einstellung {s} fehlt in {WELT}")
            continue
        sc.camera = cams[s]
        dt = render(os.path.join(OUT, f"platte_{WELT}_{s}.png"))
        LOG["bilder"].append({"setup": s, "s": dt})
        print("PLATTE", s, dt, "s", flush=True)
else:
    regie = hy_anim.Regie(PLAN, W, F)
    for teil in PLAN["teile"]:
        if teil["job"] != JOB or teil["welt"] != WELT:
            continue
        sc.camera = cams[teil["setup"]]
        for m in teil["figurbilder"]:
            t = m / PLAN["fps_figur"]
            regie.anwenden(t)
            dt = render(os.path.join(OUT, f"fig_{teil['id']:03d}_{m:05d}.png"))
            LOG["bilder"].append({"teil": teil["id"], "m": m, "s": dt})
        print("TEIL", teil["id"], teil["setup"], len(teil["figurbilder"]), "Bilder", flush=True)

LOG["gesamt_s"] = round(time.time() - LOG["start"], 1)
LOG["render_s"] = round(sum(b["s"] for b in LOG["bilder"]), 1)
LOG["warnungen"] = B.LOG["warnungen"]
LOG["assets"] = sorted(set(B.LOG["assets"]))
json.dump(LOG, open(os.path.join(OUT, f"log_{MODUS}_{WELT}_{JOB}.json"), "w"), ensure_ascii=False, indent=1)
print("FERTIG", json.dumps({k: v for k, v in LOG.items() if k != "bilder"}, ensure_ascii=False), flush=True)
