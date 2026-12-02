"""Blender-Skript (läuft IN Blender): Lab-Szene nur aus fertigen CC0-Assets + Benchmark eines Renderers.

Szene (10 s, 300 Bilder, 30 fps, 1080×1920):
  - Küche aus dem KayKit-Restaurant-/Furniture-Baukasten (fertige Module, nur angeordnet)
  - Mensch: KayKit "Rogue" mit vorhandenen Animationen (Walking_A, Interact, Cheer, Unarmed_Idle)
  - Katze: "Cat Pilot" (OpenGameArt, CC0) mit ihren vorhandenen Animationen;
    Ersatz, falls sie nicht lädt: Katze aus Quaternius "Animal Pack Vol.2" (CC0)
  - 4 Kameraeinstellungen (Totale, Halbnahe Mensch, Katze nah, Zweier)

Aufruf:
  blender -b --factory-startup -noaudio -P nexus3d/lab/scene.py -- \
      --assets assets --engine CYCLES --out frames --frames 0:300:12 --shard 0
"""
import argparse
import json
import math
import sys
import time
import traceback
from pathlib import Path

import bpy
from mathutils import Vector

FPS = 30
NFRAMES = 300
ENGINES = {"CYCLES": "CYCLES", "EEVEE": "BLENDER_EEVEE_NEXT", "WORKBENCH": "BLENDER_WORKBENCH"}

# Kameraeinstellungen: (erstes Bild, Name, Position, Ziel, Brennweite mm)
SHOTS = [
    (0, "totale", (0.0, -4.8, 1.3), (0.0, 0.4, 1.55), 24.0),
    (90, "halbnah_mensch", (0.95, -4.6, 1.35), (0.7, -2.2, 1.2), 30.0),
    (165, "nah_katze", (-0.45, -3.9, 0.75), (-0.6, -2.2, 0.6), 32.0),
    (235, "zweier", (0.05, -5.2, 1.3), (0.05, -2.2, 1.05), 24.0),
]

LOG = []


def log(*a):
    s = " ".join(str(x) for x in a)
    LOG.append(s)
    print("[lab]", s, flush=True)


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--assets", default="assets")
    ap.add_argument("--engine", default="CYCLES", choices=list(ENGINES))
    ap.add_argument("--out", default="frames")
    ap.add_argument("--res", default="1080x1920")
    ap.add_argument("--frames", default="0:300:1", help="start:stop:step oder Liste 0,150,299")
    ap.add_argument("--samples", type=int, default=16)
    ap.add_argument("--shard", default="0")
    return ap.parse_args(argv)


def frame_list(spec: str):
    if ":" in spec:
        a, b, c = (int(x) for x in spec.split(":"))
        return list(range(a, min(b, NFRAMES), c))
    return [int(x) for x in spec.split(",") if x.strip()]


# ---------------------------------------------------------------- Import-Helfer
def import_gltf(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(path))
    return [o for o in bpy.data.objects if o not in before]


KIT_CACHE = {}


def kit(path: Path):
    """Ein Baukasten-Teil einmal importieren und als Collection für Instanzen bereitstellen."""
    key = str(path)
    if key in KIT_CACHE:
        return KIT_CACHE[key]
    col = bpy.data.collections.new("KIT_" + path.stem)
    scene = bpy.context.scene
    scene.collection.children.link(col)
    vl = bpy.context.view_layer
    vl.active_layer_collection = vl.layer_collection.children[col.name]
    new = import_gltf(path)
    vl.active_layer_collection = vl.layer_collection
    for o in new:  # sicherstellen, dass das Teil nur in seiner Collection liegt
        for c in list(o.users_collection):
            if c != col:
                c.objects.unlink(o)
        if col not in o.users_collection:
            col.objects.link(o)
    scene.collection.children.unlink(col)
    KIT_CACHE[key] = col
    return col


def place(path, x, y, z=0.0, rot=0.0, s=1.0):
    col = kit(path)
    e = bpy.data.objects.new(f"I_{path.stem}", None)
    e.instance_type = "COLLECTION"
    e.instance_collection = col
    e.location = (x, y, z)
    e.rotation_euler = (0, 0, math.radians(rot))
    e.scale = (s, s, s)
    bpy.context.scene.collection.objects.link(e)
    return e


def material(name, rgb, rough=0.8):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Roughness"].default_value = rough
    return m


# ---------------------------------------------------------------- Küche (fertige Module)
def build_kitchen(A: Path):
    R = A / "kaykit_restaurant" / "gltf"
    F = A / "kaykit_furniture" / "gltf"
    used = set()

    def P(base, name):
        p = base / f"{name}.gltf"
        if not p.exists():
            log("fehlt:", p)
            return None
        used.add(f"{base.parent.name}/{name}")
        return p

    def put(base, name, *a, **k):
        p = P(base, name)
        return place(p, *a, **k) if p else None

    for x in (-2, 2):
        for y in (-6, -2, 2):
            put(R, "floor_kitchen", x, y, -0.5)
    put(R, "wall", -2, 4)
    put(R, "wall_window_closed", 2, 4)
    put(R, "wall_window_closed", -4, 2, rot=90)
    put(R, "wall", -4, -2, rot=90)
    put(R, "wall", 4, 2, rot=90)
    put(R, "wall_doorway", 4, -2, rot=90)
    # Arbeitsplatten an der Rückwand (Front zeigt in den Raum)
    put(R, "kitchencounter_straight_A_backsplash", -3, 2.75)
    put(R, "kitchencounter_sink", -1, 2.75)
    put(R, "kitchencounter_straight_B_backsplash", 1, 2.75)
    put(R, "stove_multi_countertop", 1, 2.75)
    put(R, "kitchencounter_straight_A_backsplash", 3, 2.75)
    for x in (-3, -1, 3):
        put(R, "kitchencabinet", x, 3.75)
    put(R, "extractorhood", 1, 3.75)
    # Esstisch mit Essen
    put(F, "rug_rectangle_stripes_A", 0.2, -0.6)
    put(R, "kitchentable_A", 0.2, -0.6)
    put(R, "chair_A", -1.05, -0.6, rot=-90)
    put(R, "chair_A", 1.45, -0.6, rot=90)
    put(R, "food_dinner", 0.1, -0.55, 1.0, s=0.55)
    put(R, "plate", 0.75, -0.9, 1.0, s=0.6)
    put(F, "cactus_medium_A", 3.2, 2.6, 1.0)
    put(F, "lamp_standing", -3.2, -3.1)
    # Decke (schlichte Fläche), damit das Hochformat nicht in den Himmel schaut
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, -2.5, 4.0))
    ceil = bpy.context.object
    ceil.scale = (9, 14, 1)
    ceil.rotation_euler = (math.pi, 0, 0)
    ceil.data.materials.append(material("decke", (0.92, 0.9, 0.86)))
    return sorted(used)


def build_living(A: Path):
    """Wohnzimmer aus KayKit Furniture Bits + Wände aus Restaurant Bits (fertige Module, nur angeordnet)."""
    R = A / "kaykit_restaurant" / "gltf"
    F = A / "kaykit_furniture" / "gltf"
    used = set()

    def put(base, name, *a, **k):
        p = base / f"{name}.gltf"
        if not p.exists():
            log("fehlt:", p)
            return None
        used.add(f"{base.parent.name}/{name}")
        return place(p, *a, **k)

    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, -2.0, 0.0))
    fl = bpy.context.object
    fl.scale = (8.0, 12.0, 1)
    fl.data.materials.append(material("holzboden", (0.55, 0.36, 0.22), 0.6))
    put(R, "wall_window_closed", -2, 4)
    put(R, "wall", 2, 4)
    put(R, "wall", -4, 2, rot=90)
    put(R, "wall_window_closed", -4, -2, rot=90)
    put(R, "wall", 4, 2, rot=90)
    put(R, "wall_doorway", 4, -2, rot=90)
    put(F, "rug_rectangle_A", 0.0, 1.0, s=1.8)
    put(F, "couch_pillows", 0.0, 2.9)
    put(F, "table_low", 0.0, 1.2)
    put(F, "book_set", 0.35, 1.2, 0.5)
    put(F, "armchair_pillows", 2.6, 1.0)
    put(F, "cabinet_medium_decorated", -2.7, 3.2)
    put(F, "shelf_B_large_decorated", -2.6, 3.75, 2.2)
    put(F, "pictureframe_large_A", 0.0, 3.75, 2.3)
    put(F, "lamp_standing", 2.0, 3.1)
    put(F, "cactus_medium_A", -3.3, -0.5)
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, -2.5, 4.0))
    ceil = bpy.context.object
    ceil.scale = (9, 14, 1)
    ceil.rotation_euler = (math.pi, 0, 0)
    ceil.data.materials.append(material("decke", (0.92, 0.9, 0.86)))
    return sorted(used)


def lights():
    sc = bpy.context.scene
    w = bpy.data.worlds.new("welt")
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.55, 0.6, 0.68, 1)
    w.node_tree.nodes["Background"].inputs[1].default_value = 0.5
    sc.world = w

    def L(name, kind, loc, energy, size=1.0, rot=(0, 0, 0)):
        d = bpy.data.lights.new(name, kind)
        d.energy = energy
        if kind == "AREA":
            d.size = size
        if kind == "SUN":
            d.angle = math.radians(8)
        o = bpy.data.objects.new(name, d)
        o.location = loc
        o.rotation_euler = rot
        sc.collection.objects.link(o)
        return o

    L("decke", "AREA", (0, -0.5, 3.85), 900, size=5.0)
    L("fuell", "AREA", (0.3, -4.0, 2.8), 350, size=3.0, rot=(math.radians(65), 0, 0))
    L("sonne", "SUN", (0, 0, 10), 1.5, rot=(math.radians(50), 0, math.radians(-35)))


# ---------------------------------------------------------------- Animation (vorhandene Clips per NLA)
def find_action(name, pool):
    for a in pool:
        if a.name == name:
            return a
    for a in pool:
        if a.name.startswith(name + "_") or a.name.startswith(name + ".") or a.name.endswith("|" + name):
            return a
    return None


def nla_sequence(obj, plan, pool, blend=6):
    ad = obj.animation_data or obj.animation_data_create()
    ad.action = None
    for t in list(ad.nla_tracks):
        ad.nla_tracks.remove(t)
    used = []
    for i, (act, f0, f1) in enumerate(plan):
        if act is None:
            continue
        tr = ad.nla_tracks.new()
        tr.name = f"{i:02d}_{act.name}"
        start = f0 - (blend if i else 0)
        a0, a1 = act.frame_range
        length = max(1.0, a1 - a0)
        st = tr.strips.new(act.name, int(start), act)
        st.action_frame_start, st.action_frame_end = a0, a1
        st.repeat = max(0.05, (f1 - start) / length)
        if i:
            st.blend_in = min(blend, (f1 - start) * 0.5)
        st.extrapolation = "HOLD" if i == 0 else "HOLD_FORWARD"
        used.append({"action": act.name, "start": f0, "end": f1, "clip_frames": round(length, 1)})
    return used


def key_motion(obj, keys):
    """keys: [(frame, (x, y, z), yaw_deg)] – lineare Bewegung des ganzen Objekts."""
    for f, loc, yaw in keys:
        obj.location = loc
        obj.rotation_euler = (0, 0, math.radians(yaw))
        obj.keyframe_insert("location", frame=f)
        obj.keyframe_insert("rotation_euler", frame=f)
    if obj.animation_data and obj.animation_data.action:
        for fc in obj.animation_data.action.fcurves:
            for k in fc.keyframe_points:
                k.interpolation = "LINEAR"


def yaw_to(dx, dy):
    """Gierwinkel für Modelle, die in Ruhe Richtung −Y schauen (zur Kamera)."""
    return math.degrees(math.atan2(dx, -dy))


# ---------------------------------------------------------------- Mensch
HUMAN_KITCHEN = {"plan": [("Walking_A", 0, 110), ("Interact", 110, 160), ("Cheer", 160, 220), ("Unarmed_Idle", 220, 300)],
                 "path": [(2.0, 1.2), (2.0, -1.9), (0.7, -2.2)], "keys": [0, 70, 76, 104, 114]}
HUMAN_LIVING = {"plan": [("Walking_A", 0, 90), ("Unarmed_Idle", 90, 150), ("Interact", 150, 210), ("PickUp", 210, 255),
                         ("Unarmed_Idle", 255, 300)],
                "path": [(3.3, -2.0), (2.2, -1.2), (0.8, -0.8)], "keys": [0, 40, 46, 84, 94]}
CAT_KITCHEN = {"plan": [("walk", 0, 150), ("cheer", 150, 300)],
               "path": [(-2.3, 1.0), (-2.2, -1.9), (-0.6, -2.2)], "keys": [0, 90, 96, 140, 152]}
CAT_LIVING = {"plan": [("walk", 0, 120), ("goggle", 120, 210), ("cheer", 210, 300)],
              "path": [(-3.0, -1.6), (-2.0, -1.4), (-0.8, -1.0)], "keys": [0, 50, 56, 112, 122]}


def path_keys(spec):
    """Wegpunkte a→b→c mit Drehungen, danach Blick zur Kamera (Gier 0)."""
    (a, b, c), (k0, k1, k2, k3, k4) = spec["path"], spec["keys"]
    y1, y2 = yaw_to(b[0] - a[0], b[1] - a[1]), yaw_to(c[0] - b[0], c[1] - b[1])
    return [(k0, (*a, 0), y1), (k1, (*b, 0), y1), (k2, (*b, 0), y2), (k3, (*c, 0), y2), (k4, (*c, 0), 0.0),
            (NFRAMES, (*c, 0), 0.0)]


def load_human(A: Path, spec=None):
    spec = spec or HUMAN_KITCHEN
    path = A / "kaykit_adventurers" / "gltf" / "Rogue.glb"
    before_actions = set(bpy.data.actions)
    objs = import_gltf(path)
    arm = next(o for o in objs if o.type == "ARMATURE")
    hidden = []
    for o in objs:
        if any(k in o.name for k in ("Knife", "Crossbow", "Throwable", "Arrow", "Quiver")):
            o.hide_render = o.hide_viewport = True
            hidden.append(o.name)
    pool = [a for a in bpy.data.actions if a not in before_actions]
    plan_names = spec["plan"]
    plan = [(find_action(n, pool), f0, f1) for n, f0, f1 in plan_names]
    for (n, _, _), (a, _, _) in zip(plan_names, plan):
        if a is None:
            log("Animation fehlt beim Menschen:", n)
    used = nla_sequence(arm, plan, pool)
    key_motion(arm, path_keys(spec))
    return {"asset": "kaykit_adventurers/gltf/Rogue.glb", "armature": arm.name, "animations_used": used,
            "animations_available": len(pool), "hidden_props": hidden}


# ---------------------------------------------------------------- Katze
def _related_to_armature(o):
    p = o
    while p:
        if p.type == "ARMATURE":
            return True
        p = p.parent
    return any(m.type == "ARMATURE" for m in getattr(o, "modifiers", []))


def _texture_fix(meshes, tex: Path):
    if not tex or not tex.exists():
        return 0
    img = bpy.data.images.load(str(tex), check_existing=True)
    fixed = 0
    for o in meshes:
        if not o.material_slots:
            o.data.materials.append(bpy.data.materials.new("katze_tex"))
        for slot in o.material_slots:
            m = slot.material or bpy.data.materials.new("katze_tex")
            slot.material = m
            m.use_nodes = True
            nt = m.node_tree
            if any(n.type == "TEX_IMAGE" and n.image for n in nt.nodes):
                continue
            bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if bsdf is None:
                bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
                outn = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None) or nt.nodes.new("ShaderNodeOutputMaterial")
                nt.links.new(bsdf.outputs[0], outn.inputs[0])
            t = nt.nodes.new("ShaderNodeTexImage")
            t.image = img
            nt.links.new(t.outputs["Color"], bsdf.inputs["Base Color"])
            fixed += 1
    return fixed


def _normalize(objs, target_h, name):
    keep = set(objs)
    tops = [o for o in objs if o.parent not in keep]
    mover = bpy.data.objects.new(name + "_bewegung", None)
    norm = bpy.data.objects.new(name + "_norm", None)
    bpy.context.scene.collection.objects.link(mover)
    bpy.context.scene.collection.objects.link(norm)
    norm.parent = mover
    for o in tops:
        mw = o.matrix_world.copy()
        o.parent = norm
        o.matrix_world = mw
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    pts = []
    for o in objs:
        if o.type == "MESH" and not o.hide_render:
            oe = o.evaluated_get(deps)
            pts += [oe.matrix_world @ Vector(c) for c in oe.bound_box]
    if not pts:
        raise RuntimeError("Katze: keine sichtbaren Meshes")
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    h = max(1e-4, mx.z - mn.z)
    s = target_h / h
    norm.scale = (s, s, s)
    norm.location = (-(mn.x + mx.x) / 2 * s, -(mn.y + mx.y) / 2 * s, -mn.z * s)
    return mover, {"original_height": round(h, 3), "scale": round(s, 4),
                   "bbox_original": [round(v, 3) for v in (*mn, *mx)]}


def _pick(pool, *words):
    for w in words:
        for a in pool:
            if w in a.name.lower():
                return a
    return None


CAT_WORDS = {"walk": ("walk", "run"), "cheer": ("cheer", "happy", "jump", "idle"), "goggle": ("putongoggles", "goggle", "idle")}


def _animate_cat(arm, pool, mover, info, spec=None):
    spec = spec or CAT_KITCHEN
    longest = max(pool, key=lambda a: a.frame_range[1] - a.frame_range[0]) if pool else None
    plan = [(_pick(pool, *CAT_WORDS.get(w, (w,))) or longest, f0, f1) for w, f0, f1 in spec["plan"]]
    info["actions_available"] = [f"{a.name} ({a.frame_range[0]:.0f}-{a.frame_range[1]:.0f})" for a in pool][:30]
    info["animations_used"] = nla_sequence(arm, plan, pool) if arm and pool else []
    key_motion(mover, path_keys(spec))


def load_cat_pilot(A: Path, spec=None):
    d = A / "cat_pilot"
    blend = d / "CatPilot.blend"
    before_actions = set(bpy.data.actions)
    with bpy.data.libraries.load(str(blend), link=False) as (src, dst):
        dst.objects = list(src.objects)
    objs = [o for o in dst.objects if o is not None]
    arms = [o for o in objs if o.type == "ARMATURE"]
    keep = [o for o in objs if o.type in ("ARMATURE", "MESH") and (_related_to_armature(o) or not arms)]
    col = bpy.data.collections.new("KATZE")
    bpy.context.scene.collection.children.link(col)
    for o in keep:
        col.objects.link(o)
    meshes = [o for o in keep if o.type == "MESH"]
    fixed = _texture_fix(meshes, d / "catPilotTex.png")
    arm = arms[0] if arms else None
    pool = [a for a in bpy.data.actions if a not in before_actions]
    if arm and arm.animation_data and arm.animation_data.action and arm.animation_data.action not in pool:
        pool.append(arm.animation_data.action)
    mover, info = _normalize(keep, 1.05, "katze")
    info.update({"asset": "cat_pilot/CatPilot.blend", "objects": [o.name for o in keep][:20],
                 "dropped_objects": [o.name for o in objs if o not in keep][:20], "textures_fixed": fixed})
    _animate_cat(arm, pool, mover, info, spec)
    return info


def load_cat_quaternius(A: Path, spec=None):
    root = A / "quaternius_animals_vol2" / "unzip"
    cands = sorted(p for p in root.rglob("*") if p.suffix.lower() in (".fbx", ".glb", ".gltf") and "cat" in p.name.lower())
    if not cands:
        raise RuntimeError("Quaternius: keine Katzen-Datei im Paket")
    path = cands[0]
    before_actions = set(bpy.data.actions)
    before = set(bpy.data.objects)
    if path.suffix.lower() == ".fbx":
        bpy.ops.import_scene.fbx(filepath=str(path), automatic_bone_orientation=True)
    else:
        bpy.ops.import_scene.gltf(filepath=str(path))
    objs = [o for o in bpy.data.objects if o not in before and o.type in ("ARMATURE", "MESH")]
    arm = next((o for o in objs if o.type == "ARMATURE"), None)
    pool = [a for a in bpy.data.actions if a not in before_actions]
    mover, info = _normalize(objs, 0.7, "katze")
    info.update({"asset": str(path.relative_to(A)), "objects": [o.name for o in objs][:20]})
    _animate_cat(arm, pool, mover, info, spec)
    return info


# ---------------------------------------------------------------- Kamera, Renderer
def cameras():
    cams = []
    for f0, name, loc, tgt, lens in SHOTS:
        d = bpy.data.cameras.new(name)
        d.lens = lens
        d.sensor_fit = "AUTO"
        d.clip_start = 0.05
        o = bpy.data.objects.new("CAM_" + name, d)
        o.location = loc
        direction = Vector(tgt) - Vector(loc)
        o.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        bpy.context.scene.collection.objects.link(o)
        cams.append((f0, o))
    return cams


def cam_for(f, cams):
    cur = cams[0][1]
    for f0, o in cams:
        if f >= f0:
            cur = o
    return cur


def setup_render(engine, res, samples):
    sc = bpy.context.scene
    w, h = (int(x) for x in res.lower().split("x"))
    r = sc.render
    r.engine = ENGINES[engine]
    r.resolution_x, r.resolution_y, r.resolution_percentage = w, h, 100
    r.fps = FPS
    r.image_settings.file_format = "JPEG"
    r.image_settings.quality = 92
    r.use_file_extension = True
    vs = sc.view_settings
    if engine == "CYCLES":
        c = sc.cycles
        c.device = "CPU"
        c.samples = samples
        c.use_adaptive_sampling = True
        c.use_denoising = True
        try:
            c.denoiser = "OPENIMAGEDENOISE"
        except Exception:  # noqa: BLE001
            pass
        c.max_bounces = 4
        c.diffuse_bounces = 2
        c.glossy_bounces = 2
        c.transparent_max_bounces = 4
        vs.view_transform = "AgX"
    elif engine == "EEVEE":
        e = sc.eevee
        e.taa_render_samples = samples
        for attr, val in (("use_raytracing", False), ("use_shadows", True), ("use_gtao", True)):
            try:
                setattr(e, attr, val)
            except Exception:  # noqa: BLE001
                pass
        vs.view_transform = "AgX"
    else:
        d = sc.display
        d.render_aa = "8"
        s = d.shading
        s.light = "FLAT"
        s.color_type = "TEXTURE"
        s.show_shadows = True
        s.show_cavity = True
        s.cavity_type = "WORLD"
        vs.view_transform = "Standard"


def main():
    args = parse_args()
    A = Path(args.assets).resolve()
    out = Path(args.out).resolve() / args.engine
    out.mkdir(parents=True, exist_ok=True)
    rep = {"engine": args.engine, "blender_engine": ENGINES[args.engine], "shard": args.shard,
           "res": args.res, "samples": args.samples, "blender": bpy.app.version_string, "frames": {}, "ok": False}
    t0 = time.time()
    try:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        sc = bpy.context.scene
        sc.render.fps = FPS
        sc.frame_start, sc.frame_end = 0, NFRAMES - 1
        rep["kitchen_parts"] = build_kitchen(A)
        lights()
        rep["human"] = load_human(A)
        try:
            rep["cat"] = load_cat_pilot(A)
        except Exception as e:  # noqa: BLE001
            log("Cat Pilot nicht nutzbar:", e)
            rep["cat_pilot_error"] = str(e)[:300]
            try:
                rep["cat"] = load_cat_quaternius(A)
            except Exception as e2:  # noqa: BLE001
                log("Quaternius-Katze nicht nutzbar:", e2)
                rep["cat_quaternius_error"] = str(e2)[:300]
        cams = cameras()
        setup_render(args.engine, args.res, args.samples)
        rep["objects"] = len(bpy.data.objects)
        rep["setup_s"] = round(time.time() - t0, 2)
        for f in frame_list(args.frames):
            sc.frame_set(f)
            sc.camera = cam_for(f, cams)
            sc.render.filepath = str(out / f"f_{f:05d}")
            t = time.time()
            bpy.ops.render.render(write_still=True)
            rep["frames"][str(f)] = round(time.time() - t, 3)
            if len(rep["frames"]) == 1 and args.engine != "CYCLES":
                try:
                    import gpu
                    rep["gpu"] = {"vendor": gpu.platform.vendor_get(), "renderer": gpu.platform.renderer_get(),
                                  "version": gpu.platform.version_get()}
                except Exception as e:  # noqa: BLE001
                    rep["gpu"] = {"error": str(e)[:200]}
            log(f"Bild {f}: {rep['frames'][str(f)]:.2f} s")
        rep["ok"] = True
    except Exception as e:  # noqa: BLE001
        rep["error"] = f"{e}\n{traceback.format_exc()[-1500:]}"
        log("FEHLER:", e)
    rep["total_s"] = round(time.time() - t0, 2)
    rep["log"] = LOG[-60:]
    (Path(args.out).resolve() / f"report_{args.engine}_{args.shard}.json").write_text(
        json.dumps(rep, ensure_ascii=False, indent=1))
    if not rep["ok"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
