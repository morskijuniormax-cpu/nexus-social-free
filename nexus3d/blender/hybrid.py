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
    # Figuren-Durchgang schlank halten: Welt-Geometrie fliegt raus (Licht kommt von Sonne, Himmel, Flächenlichtern);
    # in Innenräumen bleiben nur Wände/Decke (unsichtbar für die Kamera) für indirektes Licht.
    # Schatten fängt nur eine kleine Fläche unter der Gruppe auf.
    mx, my = W["mitte"]
    for o in welt_objekte:
        if o.type in ("LIGHT", "CAMERA"):
            continue
        o.hide_render = True
    if W.get("innen"):
        # Innenraum ohne Wände: Himmel dämpfen, Raumlicht als große weiche Flächenlichter ersetzen (spart teure Mehrfach-Reflexe)
        for n in bpy.context.scene.world.node_tree.nodes:
            if n.type == "BACKGROUND":
                n.inputs["Strength"].default_value *= 0.35
        B.flaechenlicht("Raumlicht_vorn", 260, 5.0, (mx, my - 4.0, 2.4), (math.radians(70), 0, 0), color=(1.0, 0.96, 0.9))
        B.flaechenlicht("Wand_Reflex", 120, 5.0, (mx + 4.0, my + 1.0, 1.6), (0, math.radians(-90), 0), color=(0.9, 0.95, 1.0))
    # glatte, neutrale Fläche: ein Schattenfänger mit Textur/Normalen würde das Bodenmuster mit abbilden
    fang = B.plane("Schattenfaenger", 9.0, 9.0, (mx, my - 0.5, 0.002), B.mat("Fangflaeche", "#9a9a9a", rough=1.0))
    fang.is_shadow_catcher = True
    sc_ = bpy.context.scene
    cy = sc_.cycles
    cy.max_bounces = 3; cy.diffuse_bounces = 1; cy.glossy_bounces = 1; cy.transparent_max_bounces = 2
    # Schnelle globale Beleuchtung (AO-Näherung nach dem ersten Abprall) – deutlich schneller auf CPU
    try:
        cy.use_fast_gi = True
        cy.fast_gi_method = "REPLACE"
        cy.ao_bounces_render = 1
        sc_.world.light_settings.distance = 3.0
    except Exception as e:
        B.warn(f"Fast GI: {e}")
    # Subsurface (Haut) kostet auf CPU viel und ist bei dieser Bildgröße kaum sichtbar → aus
    for mt in bpy.data.materials:
        if mt.use_nodes:
            for n in mt.node_tree.nodes:
                if n.type == "BSDF_PRINCIPLED" and n.inputs.get("Subsurface Weight") is not None:
                    n.inputs["Subsurface Weight"].default_value = 0.0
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
    from bpy_extras.object_utils import world_to_camera_view
    from mathutils import Vector as V
    sonne_dir = W["sonne"].matrix_world.to_quaternion() @ V((0, 0, -1))
    schatten = V((sonne_dir.x, sonne_dir.y)).normalized() * (1.9 / max(0.3, math.tan(math.asin(min(0.99, -sonne_dir.z)))))

    def bereich(cam):
        pts = []
        for k in cast:
            x, y, _ = W["marks"][k]
            for dx in (-0.75, 0.75):
                for dy in (-0.75, 0.75):
                    for z in (0.0, F[k]["kopf_z"] + 0.45):
                        pts.append(V((x + dx, y + dy, z)))
            pts.append(V((x + schatten.x, y + schatten.y, 0.0)))
        xs, ys = [], []
        for p in pts:
            c = world_to_camera_view(sc, cam, p)
            if c.z > 0:
                xs.append(c.x); ys.append(c.y)
        if not xs:
            return (0, 1, 0, 1)
        m = 0.05
        return (max(0.0, min(xs) - m), min(1.0, max(xs) + m), max(0.0, min(ys) - m), min(1.0, max(ys) + m))

    sc.render.image_settings.compression = 0     # schneller speichern (Zwischenbilder, nur lokal)
    sc.render.use_border = True
    sc.render.use_crop_to_border = False
    for teil in PLAN["teile"]:
        if teil["job"] != JOB or teil["welt"] != WELT:
            continue
        sc.camera = cams[teil["setup"]]
        bpy.context.view_layer.update()      # Kameramatrix aktualisieren, sonst stimmt die Projektion nicht
        b = bereich(sc.camera)
        sc.render.border_min_x, sc.render.border_max_x, sc.render.border_min_y, sc.render.border_max_y = b
        LOG.setdefault("bereiche", {})[teil["id"]] = [round(v, 3) for v in b]
        t_teil = time.time()
        for m in teil["figurbilder"]:
            t = m / PLAN["fps_figur"]
            regie.anwenden(t)
            dt = render(os.path.join(OUT, f"fig_{teil['id']:03d}_{m:05d}.png"))
            LOG["bilder"].append({"teil": teil["id"], "m": m, "s": dt})
        n_ = len(teil["figurbilder"])
        print("TEIL", teil["id"], teil["setup"], n_, "Bilder", round((time.time() - t_teil) / max(1, n_), 1), "s/Bild",
              "Bereich", [round(v, 2) for v in b], flush=True)

LOG["gesamt_s"] = round(time.time() - LOG["start"], 1)
LOG["render_s"] = round(sum(b["s"] for b in LOG["bilder"]), 1)
LOG["warnungen"] = B.LOG["warnungen"]
LOG["assets"] = sorted(set(B.LOG["assets"]))
json.dump(LOG, open(os.path.join(OUT, f"log_{MODUS}_{WELT}_{JOB}.json"), "w"), ensure_ascii=False, indent=1)
print("FERTIG", json.dumps({k: v for k, v in LOG.items() if k != "bilder"}, ensure_ascii=False), flush=True)
