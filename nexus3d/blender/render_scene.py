"""Blender-Szenenbau und Rendering für NEXUS 3D.

Aufruf (headless):
  blender -b --factory-startup -P nexus3d/blender/render_scene.py -- \
      --timeline build/timeline.json --out frames --start 0 --end 120 \
      [--res 720x1280] [--samples 16] [--frames 10,200,400]

Baut aus der Zeitachse: Kulissen (Küche, Wohnzimmer), Katzenfiguren mit Gelenk-Rig,
Requisiten, Licht, Kameras mit Schnitten (Timeline-Marker) und alle Keyframes.
Alles wird prozedural erzeugt – keine externen Assets, keine Lizenzfragen.
"""
import json
import math
import os
import random
import sys
import time

import bpy
from mathutils import Vector

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from nexus3d.rig import JOINTS  # noqa: E402
from nexus3d.locations import LOCATIONS  # noqa: E402


# ------------------------------------------------------------------ Argumente
def args():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out = {"res": "720x1280", "samples": 16, "start": 0, "end": -1, "frames": ""}
    i = 0
    while i < len(a):
        k = a[i].lstrip("-")
        out[k] = a[i + 1]
        i += 2
    return out


A = args()
T0 = time.time()
TL = json.load(open(A["timeline"], encoding="utf-8"))
FPS = TL["fps"]

bpy.ops.wm.read_factory_settings(use_empty=True)
SCENE = bpy.context.scene
COLL = SCENE.collection
RNG = random.Random(42)


# ------------------------------------------------------------------ Materialien
_MATS = {}


def hexcol(h, a=1.0):
    h = h.lstrip("#")
    srgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in srgb]
    return (*lin, a)


def mat(name, color, rough=0.6, metal=0.0, emit=None, strength=1.0, sheen=0.0):
    key = (name, color, rough, metal, emit, strength)
    if key in _MATS:
        return _MATS[key]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = hexcol(color)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        for nm in ("Emission Color", "Emission"):
            if nm in b.inputs:
                b.inputs[nm].default_value = hexcol(emit)
                break
        b.inputs["Emission Strength"].default_value = strength
    if sheen and "Sheen Weight" in b.inputs:
        b.inputs["Sheen Weight"].default_value = sheen
    _MATS[key] = m
    return m


def ramp_mat(name, c1, c2, kind="wave", scale=6.0, rough=0.7, detail=2.0, stops=(0.45, 0.55), coords="Object",
             distortion=4.0):
    """Muster-Material: Wellen (Tigerstreifen/Holz) oder Schachbrett (Fliesen) über ColorRamp."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    b.inputs["Roughness"].default_value = rough
    tc = nt.nodes.new("ShaderNodeTexCoord")
    if kind == "wave":
        tx = nt.nodes.new("ShaderNodeTexWave")
        tx.wave_type = "BANDS"
        tx.bands_direction = "Z"
        tx.inputs["Scale"].default_value = scale
        tx.inputs["Distortion"].default_value = distortion
        tx.inputs["Detail"].default_value = detail
        out_socket = tx.outputs["Fac"]
    else:
        tx = nt.nodes.new("ShaderNodeTexChecker")
        tx.inputs["Scale"].default_value = scale
        tx.inputs["Color1"].default_value = (1, 1, 1, 1)
        tx.inputs["Color2"].default_value = (0, 0, 0, 1)
        out_socket = tx.outputs["Fac"]
    nt.links.new(tc.outputs[coords], tx.inputs["Vector"])
    rp = nt.nodes.new("ShaderNodeValToRGB")
    rp.color_ramp.elements[0].position = stops[0]
    rp.color_ramp.elements[0].color = hexcol(c1)
    rp.color_ramp.elements[1].position = stops[1]
    rp.color_ramp.elements[1].color = hexcol(c2)
    nt.links.new(out_socket, rp.inputs["Fac"])
    nt.links.new(rp.outputs["Color"], b.inputs["Base Color"])
    return m


# ------------------------------------------------------------------ Grundkörper
def _finish(obj, name, material, parent, loc, rot, scale, smooth):
    obj.name = name
    if material is not None:
        obj.data.materials.append(material)
    if smooth and obj.type == "MESH":
        for p in obj.data.polygons:
            p.use_smooth = True
    if parent is not None:
        obj.parent = parent
    obj.location = loc
    obj.rotation_euler = [math.radians(r) for r in rot]
    obj.scale = scale
    return obj


def sphere(name, loc, radii, material, parent=None, rot=(0, 0, 0), seg=28):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=max(8, seg // 2), radius=1.0)
    r = radii if isinstance(radii, (list, tuple)) else (radii,) * 3
    return _finish(bpy.context.active_object, name, material, parent, loc, rot, r, True)


def box(name, loc, size, material, parent=None, rot=(0, 0, 0), bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1.0)
    o = _finish(bpy.context.active_object, name, material, parent, loc, rot, size, False)
    if bevel > 0:
        md = o.modifiers.new("bevel", "BEVEL")
        md.width = bevel
        md.segments = 3
        md.limit_method = "NONE"
        md.use_clamp_overlap = True
        # Bevel mit skaliertem Würfel: Skalierung anwenden, damit die Rundung gleichmäßig wird
        o.data.transform(__import__("mathutils").Matrix.Diagonal((*size, 1.0)))
        o.scale = (1, 1, 1)
        for p in o.data.polygons:
            p.use_smooth = True
        if hasattr(o.data, "set_sharp_from_angle"):
            o.data.set_sharp_from_angle(angle=math.radians(35))
    return o


def cyl(name, loc, radius, depth, material, parent=None, rot=(0, 0, 0), verts=32, r2=None):
    if r2 is None:
        bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=1.0, depth=1.0)
        o = _finish(bpy.context.active_object, name, material, parent, loc, rot,
                    (radius if not isinstance(radius, tuple) else radius[0],
                     radius if not isinstance(radius, tuple) else radius[1], depth), True)
    else:
        bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=radius, radius2=r2, depth=depth)
        o = _finish(bpy.context.active_object, name, material, parent, loc, rot, (1, 1, 1), True)
    return o


def cone(name, loc, radius, depth, material, parent=None, rot=(0, 0, 0), scale=(1, 1, 1)):
    bpy.ops.mesh.primitive_cone_add(vertices=32, radius1=radius, radius2=0.0, depth=depth)
    return _finish(bpy.context.active_object, name, material, parent, loc, rot, scale, True)


def torus(name, loc, major, minor, material, parent=None, rot=(0, 0, 0), scale=(1, 1, 1)):
    bpy.ops.mesh.primitive_torus_add(major_radius=major, minor_radius=minor, major_segments=40, minor_segments=14)
    return _finish(bpy.context.active_object, name, material, parent, loc, rot, scale, True)


def text(name, body, loc, size, material, parent=None, rot=(90, 0, 0)):
    cu = bpy.data.curves.new(name, "FONT")
    cu.body = body
    cu.size = size
    cu.extrude = size * 0.08
    cu.align_x = "CENTER"
    cu.align_y = "CENTER"
    o = bpy.data.objects.new(name, cu)
    COLL.objects.link(o)
    o.data.materials.append(material)
    if parent:
        o.parent = parent
    o.location = loc
    o.rotation_euler = [math.radians(r) for r in rot]
    return o


def empty(name, parent=None, loc=(0, 0, 0)):
    o = bpy.data.objects.new(name, None)
    o.empty_display_size = 0.05
    COLL.objects.link(o)
    if parent:
        o.parent = parent
    o.location = loc
    return o


def area_light(name, loc, target, energy, size, color="#FFFFFF", size_y=None):
    ld = bpy.data.lights.new(name, "AREA")
    ld.energy = energy
    ld.color = hexcol(color)[:3]
    if size_y:
        ld.shape = "RECTANGLE"
        ld.size = size
        ld.size_y = size_y
    else:
        ld.size = size
    o = bpy.data.objects.new(name, ld)
    COLL.objects.link(o)
    o.location = loc
    d = Vector(target) - Vector(loc)
    o.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    return o


def point_light(name, loc, energy, color="#FFD9A0", radius=0.1):
    ld = bpy.data.lights.new(name, "POINT")
    ld.energy = energy
    ld.color = hexcol(color)[:3]
    ld.shadow_soft_size = radius
    o = bpy.data.objects.new(name, ld)
    COLL.objects.link(o)
    o.location = loc
    return o


# ------------------------------------------------------------------ Kulissen
def room_shell(ox, size, wall_mat, floor_mat, ceil_color="#F4F1EA", door=True):
    """Raum mit Rückwand, Seitenwänden, Boden und Decke – zur Kamera hin offen, aber lang genug,
    dass auch Totalen komplett im Raum stehen (kein Blick ins Leere)."""
    w, d = size
    H = 3.2
    back = 2.6
    front = -11.0
    box("floor", (ox, (back + front) / 2, -0.025), (w + 10, back - front + 2, 0.05), floor_mat)
    box("ceiling", (ox, (back + front) / 2, H + 0.025), (w + 0.4, back - front, 0.05), mat("ceil", ceil_color, 0.9))
    box("wall_back", (ox, back + 0.05, H / 2), (w + 0.2, 0.1, H), wall_mat)
    box("wall_front", (ox, front - 0.05, H / 2), (w + 0.2, 0.1, H), wall_mat)
    box("baseboard_b", (ox, back - 0.01, 0.06), (w, 0.03, 0.12), mat("base", "#FFFFFF", 0.5))
    box("wall_right", (ox + w / 2 + 0.05, (back + front) / 2, H / 2), (0.1, back - front, H), wall_mat)
    if door:
        box("wall_left_a", (ox - w / 2 - 0.05, (back + 0.6) / 2, H / 2), (0.1, back - 0.6, H), wall_mat)
        box("wall_left_lintel", (ox - w / 2 - 0.05, (0.6 - 1.3) / 2, 2.6), (0.1, 1.9, 1.2), wall_mat)
        box("wall_left_b", (ox - w / 2 - 0.05, (-1.3 + front) / 2, H / 2), (0.1, -1.3 - front, H), wall_mat)
        box("door_frame_a", (ox - w / 2, 0.62, 1.1), (0.14, 0.06, 2.2), mat("frame", "#FFFFFF", 0.4))
        box("door_frame_b", (ox - w / 2, -1.32, 1.1), (0.14, 0.06, 2.2), mat("frame", "#FFFFFF", 0.4))
        box("hall_wall", (ox - w / 2 - 2.2, -0.35, H / 2), (0.1, 3, H), mat("hall", "#CFC8BC", 0.9))
        box("hall_ceiling", (ox - w / 2 - 1.1, -0.35, H + 0.025), (2.3, 3, 0.05), mat("ceil", ceil_color, 0.9))
        area_light("hall_light", (ox - w / 2 - 1.1, -0.35, 3.0), (ox - w / 2 - 1.1, -0.35, 0), 120, 1.2, "#FFF1DC")
    else:
        box("wall_left", (ox - w / 2 - 0.05, (back + front) / 2, H / 2), (0.1, back - front, H), wall_mat)


def window(ox, x, z, w, h, sky, sky_strength, glow_color, glow_energy, curtains=None):
    y = 2.58
    fm = mat("winframe", "#FFFFFF", 0.35)
    box("win_glass", (ox + x, y + 0.02, z), (w, 0.02, h), mat("sky_" + sky, sky, 1.0, emit=sky, strength=sky_strength))
    for i, (dx, dz, sx, sz) in enumerate([(0, h / 2, w + 0.12, 0.08), (0, -h / 2, w + 0.16, 0.1),
                                          (-w / 2, 0, 0.08, h), (w / 2, 0, 0.08, h), (0, 0, 0.05, h), (0, 0, w, 0.05)]):
        box(f"win_f{i}", (ox + x + dx, y - 0.02, z + dz), (sx, 0.08, sz), fm)
    box("win_sill", (ox + x, y - 0.1, z - h / 2 - 0.05), (w + 0.3, 0.22, 0.05), fm)
    area_light("win_light", (ox + x, y + 1.2, z + 0.3), (ox + x - 0.3, 0.2, 0.4), glow_energy, w * 1.2,
               glow_color, size_y=h * 1.2)
    if curtains:
        cm = mat("curtain", curtains, 0.9, sheen=0.5)
        for s in (-1, 1):
            box(f"curtain{s}", (ox + x + s * (w / 2 + 0.25), y - 0.12, z + 0.1), (0.38, 0.08, h + 0.6), cm, bevel=0.03)


def plant(name, loc, scale=1.0):
    x, y, z = loc
    cyl(name + "_pot", (x, y, z + 0.16 * scale), 0.15 * scale, 0.32 * scale, mat("pot", "#C9653A", 0.6), r2=0.11 * scale)
    leaf = mat("leaf", "#3E8E4A", 0.55)
    for i in range(7):
        a = i / 7 * 2 * math.pi
        r = 0.12 * scale
        sphere(f"{name}_leaf{i}", (x + math.cos(a) * r, y + math.sin(a) * r, z + (0.45 + 0.12 * (i % 3)) * scale),
               (0.13 * scale, 0.07 * scale, 0.2 * scale), leaf, rot=(RNG.uniform(-25, 25), RNG.uniform(-25, 25), math.degrees(a)), seg=16)


def build_kitchen(ox):
    wall = mat("kitchen_wall", "#BFE0D4", 0.85)
    floor = ramp_mat("kitchen_floor", "#EFE6D6", "#C97B57", kind="checker", scale=10.0, rough=0.35,
                     stops=(0.49, 0.51), coords="Generated")
    room_shell(ox, LOCATIONS["kitchen_day"]["size"], wall, floor)
    # Fliesenspiegel
    box("backsplash", (ox - 1.1, 2.54, 1.2), (4.6, 0.02, 0.6), mat("tiles", "#FFFFFF", 0.2))
    white = mat("cabinet", "#FAF7F0", 0.45)
    wood = ramp_mat("wood_top", "#8A5A35", "#B07A4C", kind="wave", scale=14, rough=0.4)
    handle = mat("handle", "#C8C8C8", 0.25, metal=1.0)
    # Unterschränke + Arbeitsplatte
    x0, x1 = -3.4, 1.2
    box("counter", (ox + (x0 + x1) / 2, 2.27, 0.44), (x1 - x0, 0.62, 0.88), white, bevel=0.01)
    box("countertop", (ox + (x0 + x1) / 2, 2.25, 0.9), (x1 - x0 + 0.04, 0.68, 0.05), wood, bevel=0.008)
    n = 6
    for i in range(n):
        cx = x0 + (i + 0.5) * (x1 - x0) / n
        box(f"door{i}", (ox + cx, 1.955, 0.44), ((x1 - x0) / n - 0.04, 0.02, 0.74), white, bevel=0.006)
        cyl(f"handle{i}", (ox + cx, 1.93, 0.7), 0.012, 0.14, handle, rot=(0, 90, 0))
    # Oberschränke
    for i in range(4):
        cx = -3.0 + i * 0.75
        box(f"upper{i}", (ox + cx, 2.4, 2.05), (0.72, 0.38, 0.7), white, bevel=0.01)
        cyl(f"uhandle{i}", (ox + cx, 2.2, 1.78), 0.01, 0.12, handle, rot=(0, 90, 0))
    # Herd mit Topf (die Soße!)
    box("cooktop", (ox + 0.4, 2.25, 0.93), (0.6, 0.5, 0.02), mat("glass_black", "#111111", 0.15))
    for i, (dx, dy) in enumerate([(-0.15, -0.1), (0.15, -0.1), (-0.15, 0.12), (0.15, 0.12)]):
        torus(f"burner{i}", (ox + 0.4 + dx, 2.25 + dy, 0.945), 0.07, 0.006, mat("burner", "#666666", 0.4))
    pot = mat("pot_red", "#C0392B", 0.3)
    cyl("pot", (ox + 0.25, 2.15, 1.04), 0.13, 0.2, pot)
    cyl("sauce", (ox + 0.25, 2.15, 1.13), 0.12, 0.02, mat("sauce", "#8E2A10", 0.25))
    cyl("pot_handle", (ox + 0.42, 2.15, 1.1), 0.015, 0.14, handle, rot=(0, 90, 0))
    # Spüle + Wasserhahn
    box("sink", (ox - 2.2, 2.25, 0.92), (0.6, 0.42, 0.02), mat("steel", "#B8BEC4", 0.2, metal=1.0))
    cyl("faucet", (ox - 2.2, 2.45, 1.08), 0.02, 0.3, handle)
    cyl("faucet_arm", (ox - 2.2, 2.36, 1.22), 0.018, 0.2, handle, rot=(90, 0, 0))
    # Kühlschrank
    box("fridge", (ox + 2.35, 2.2, 0.95), (0.8, 0.72, 1.9), mat("fridge", "#E9EEF2", 0.3), bevel=0.03)
    box("fridge_line", (ox + 2.35, 1.835, 1.25), (0.78, 0.01, 0.01), mat("dark", "#90989F", 0.5))
    cyl("fridge_h1", (ox + 2.05, 1.8, 1.55), 0.015, 0.4, handle)
    cyl("fridge_h2", (ox + 2.05, 1.8, 0.85), 0.015, 0.35, handle)
    for i, c in enumerate(["#E74C3C", "#F1C40F", "#3498DB", "#2ECC71"]):
        box(f"magnet{i}", (ox + 2.2 + (i % 2) * 0.2, 1.835, 1.55 + (i // 2) * 0.15), (0.07, 0.015, 0.05), mat("mag" + c, c, 0.4))
    # Tisch + Stühle
    t = (1.55, 0.95)
    box("table_top", (ox + t[0], t[1], 0.75), (1.1, 0.75, 0.05), wood, bevel=0.01)
    for dx in (-0.48, 0.48):
        for dy in (-0.3, 0.3):
            box("table_leg", (ox + t[0] + dx, t[1] + dy, 0.37), (0.05, 0.05, 0.74), wood)
    chair = mat("chair", "#E8B04B", 0.5)
    for s in (-1, 1):
        cx = t[0] + s * 0.75
        box("chair_seat", (ox + cx, t[1], 0.46), (0.42, 0.42, 0.05), chair, bevel=0.01)
        box("chair_back", (ox + cx + s * 0.19, t[1], 0.75), (0.05, 0.42, 0.55), chair, bevel=0.01)
        for dx in (-0.18, 0.18):
            for dy in (-0.18, 0.18):
                box("chair_leg", (ox + cx + dx, t[1] + dy, 0.22), (0.035, 0.035, 0.44), chair)
    # Obstschale, Teller
    cyl("fruit_bowl", (ox + t[0] - 0.15, t[1] + 0.1, 0.81), 0.16, 0.07, mat("bowlw", "#FFFFFF", 0.3), r2=0.11)
    for i, c in enumerate(["#F39C12", "#E74C3C", "#F39C12", "#27AE60"]):
        sphere(f"fruit{i}", (ox + t[0] - 0.15 + (i % 2 - 0.5) * 0.12, t[1] + 0.1 + (i // 2 - 0.5) * 0.1, 0.88), 0.055,
               mat("fruit" + c, c, 0.35), seg=16)
    cyl("plate_k", (ox + t[0] + 0.25, t[1] - 0.15, 0.785), 0.13, 0.015, mat("plate", "#FFFFFF", 0.25))
    # Lampe über dem Tisch
    cyl("lamp_cord", (ox + t[0], t[1], 2.75), 0.005, 0.9, mat("cord", "#222222", 0.5))
    cyl("lamp_shade", (ox + t[0], t[1], 2.2), 0.28, 0.22, mat("shade", "#2C3E50", 0.4), r2=0.06)
    sphere("lamp_bulb", (ox + t[0], t[1], 2.08), 0.05, mat("bulb", "#FFF3D6", emit="#FFE2A8", strength=12))
    point_light("lamp_k", (ox + t[0], t[1], 2.0), 60, "#FFD9A0", 0.08)
    # Uhr, Bild, Pflanze, Fenster
    cyl("clock", (ox - 0.2, 2.54, 2.45), 0.2, 0.04, mat("clockf", "#FFFFFF", 0.3), rot=(90, 0, 0))
    torus("clock_rim", (ox - 0.2, 2.52, 2.45), 0.2, 0.018, mat("clockr", "#E67E22", 0.3), rot=(90, 0, 0))
    box("clock_h1", (ox - 0.2, 2.5, 2.5), (0.015, 0.01, 0.11), mat("dark2", "#222222", 0.5))
    box("clock_h2", (ox - 0.15, 2.5, 2.45), (0.1, 0.01, 0.012), mat("dark2", "#222222", 0.5))
    window(ox, 1.9, 1.85, 1.2, 1.1, "#BFE3FF", 3.0, "#FFF1D6", 900)
    plant("plant_k", (ox + 3.0, 1.2, 0.0), 1.2)
    # Napf von Max + Futtersack
    bx, by, _ = LOCATIONS["kitchen_day"]["props"]["bowl"]
    cyl("bowl", (ox + bx, by, 0.045), 0.15, 0.09, mat("bowl_blue", "#2E86DE", 0.25), r2=0.12)
    cyl("bowl_in", (ox + bx, by, 0.088), 0.11, 0.005, mat("bowl_in", "#D6E4F0", 0.3))
    text("bowl_txt", "MAX", (ox + bx, by - 0.142, 0.05), 0.05, mat("txtw", "#FFFFFF", 0.4), rot=(80, 0, 0))
    box("foodbag", (ox + bx - 0.55, by + 0.3, 0.28), (0.3, 0.16, 0.56), mat("bag", "#F5B041", 0.6), rot=(0, 0, 12), bevel=0.02)
    box("foodbag_lbl", (ox + bx - 0.58, by + 0.215, 0.3), (0.2, 0.01, 0.16), mat("lbl", "#C0392B", 0.5), rot=(0, 0, 12))
    # Licht
    area_light("k_ceiling", (ox, 0.6, 3.1), (ox, 0.6, 0), 650, 3.0, "#FFFFFF", size_y=2.4)
    area_light("k_fill", (ox, -3.5, 1.8), (ox, 0.8, 0.7), 260, 3.0, "#FFF6EA")
    area_light("k_rim", (ox - 2.6, 1.8, 2.6), (ox, 0.3, 0.8), 150, 1.2, "#E7F2FF")


def build_living(ox):
    wall = mat("living_wall", "#33505C", 0.9)
    floor = ramp_mat("living_floor", "#7A4E2D", "#A06A40", kind="wave", scale=3.0, rough=0.45, detail=4)
    room_shell(ox, LOCATIONS["living_evening"]["size"], wall, floor, ceil_color="#D9D2C5")
    # Teppich
    cyl("rug", (ox + 0.0, 0.7, 0.006), (2.0, 1.3), 0.012,
        ramp_mat("rug", "#C0504D", "#E8C47A", kind="checker", scale=6, rough=0.95, stops=(0.49, 0.51), coords="Generated"))
    # Sofa
    sm = mat("sofa", "#D9A441", 0.85, sheen=0.6)
    cush = mat("cushion", "#E8B95A", 0.85, sheen=0.6)
    sx, sy = -0.35, 1.72
    box("sofa_base", (ox + sx, sy, 0.22), (2.3, 0.95, 0.36), sm, bevel=0.05)
    for i in (-1, 0, 1):
        box(f"sofa_seat{i}", (ox + sx + i * 0.7, sy - 0.06, 0.47), (0.68, 0.82, 0.16), cush, bevel=0.06)
        box(f"sofa_back{i}", (ox + sx + i * 0.7, sy + 0.38, 0.8), (0.68, 0.22, 0.55), cush, bevel=0.08)
    for s in (-1, 1):
        box(f"sofa_arm{s}", (ox + sx + s * 1.22, sy, 0.55), (0.2, 0.95, 0.5), sm, bevel=0.07)
    box("pillow1", (ox + sx - 0.85, sy + 0.18, 0.7), (0.38, 0.14, 0.38), mat("pil1", "#2E86AB", 0.9), rot=(-15, 0, 12), bevel=0.08)
    box("pillow2", (ox + sx + 0.85, sy + 0.18, 0.7), (0.38, 0.14, 0.38), mat("pil2", "#E07A5F", 0.9), rot=(-15, 0, -10), bevel=0.08)
    # Couchtisch
    tx, ty, _ = LOCATIONS["living_evening"]["props"]["coffee_table"]
    wood = ramp_mat("wood_dark", "#4A2F1D", "#6B4429", kind="wave", scale=12, rough=0.35)
    cyl("ctable_top", (ox + tx, ty, 0.41), 0.38, 0.04, wood)
    cyl("ctable_leg", (ox + tx, ty, 0.2), 0.05, 0.4, wood)
    cyl("ctable_foot", (ox + tx, ty, 0.02), 0.22, 0.03, wood)
    cyl("mug", (ox + tx - 0.15, ty + 0.12, 0.47), 0.04, 0.09, mat("mug", "#F4F4F4", 0.3))
    # Stehlampe (warmes Licht)
    lx, ly = 1.75, 2.0
    cyl("flamp_pole", (ox + lx, ly, 0.8), 0.02, 1.6, mat("brass", "#C9A227", 0.3, metal=1.0))
    cyl("flamp_base", (ox + lx, ly, 0.02), 0.18, 0.04, mat("brass", "#C9A227", 0.3, metal=1.0))
    cyl("flamp_shade", (ox + lx, ly, 1.65), 0.3, 0.32, mat("lshade", "#F7E7C6", 0.8, emit="#FFD38A", strength=1.2), r2=0.2)
    point_light("flamp", (ox + lx, ly, 1.6), 180, "#FFC37A", 0.15)
    # Bücherregal
    shelf = mat("shelf", "#5B3A29", 0.6)
    bx = -2.7
    box("shelf_body", (ox + bx, 2.38, 1.0), (1.2, 0.36, 2.0), shelf, bevel=0.01)
    for i in range(4):
        z = 0.25 + i * 0.48
        box(f"shelf_b{i}", (ox + bx, 2.2, z), (1.1, 0.32, 0.03), mat("shelfb", "#6E4A35", 0.6))
        x = bx - 0.5
        while x < bx + 0.45:
            w = RNG.uniform(0.04, 0.08)
            h = RNG.uniform(0.25, 0.38)
            c = RNG.choice(["#C0392B", "#2980B9", "#27AE60", "#F39C12", "#8E44AD", "#ECF0F1", "#16A085"])
            box("book", (ox + x + w / 2, 2.22, z + 0.015 + h / 2), (w, 0.24, h), mat("book" + c, c, 0.7),
                rot=(0, RNG.uniform(-4, 4), 0))
            x += w + 0.008
    # Fernseher auf Board (leuchtet bläulich)
    box("tv_board", (ox + 2.9, 2.25, 0.28), (1.3, 0.45, 0.5), mat("board", "#2B2B2B", 0.5), bevel=0.01)
    box("tv", (ox + 2.9, 2.35, 0.95), (1.2, 0.06, 0.7), mat("tvbody", "#111111", 0.3))
    box("tv_screen", (ox + 2.9, 2.315, 0.95), (1.12, 0.01, 0.62), mat("screen", "#3A6EA5", 0.2, emit="#4A90E2", strength=2.5))
    area_light("tv_glow", (ox + 2.9, 2.0, 0.95), (ox + 1.5, 0.0, 0.8), 60, 1.0, "#6FA8FF")
    # Bilder an der Wand
    for i, (x, c) in enumerate([(-0.8, "#E07A5F"), (0.1, "#81B29A"), (0.75, "#F2CC8F")]):
        box(f"frame{i}", (ox + x, 2.53, 1.75 + (i % 2) * 0.15), (0.5, 0.03, 0.4), mat("pframe", "#F2EFE6", 0.4))
        box(f"art{i}", (ox + x, 2.51, 1.75 + (i % 2) * 0.15), (0.4, 0.01, 0.3), mat("art" + c, c, 0.6))
    # Fenster (Nacht) + Mond
    window(ox, 3.3 - 4.0 + 4.0 - 0.1, 1.7, 1.0, 1.2, "#1B2A4A", 1.2, "#8FA9FF", 120, curtains="#7A2E3B")
    plant("plant_l", (ox - 3.5, 1.5, 0.0), 1.4)
    # Licht
    area_light("l_ceiling", (ox, 0.6, 3.1), (ox, 0.6, 0), 140, 2.5, "#FFE2C2", size_y=2.0)
    area_light("l_fill", (ox, -3.6, 1.7), (ox, 0.8, 0.7), 140, 3.0, "#FFD9B0")
    area_light("l_key", (ox + 2.2, -0.8, 2.4), (ox - 0.2, 0.9, 0.7), 160, 1.2, "#FFCB8E")


# ------------------------------------------------------------------ Figuren
def build_cat(cdef):
    cid = cdef["id"]
    s = cdef["body"]["height"]
    g = cdef["body"]["girth"]
    hs = cdef["body"]["head"]
    es = cdef["body"]["ear"]
    ts = cdef["body"]["tail"]
    fur = cdef["fur"]
    if fur["pattern"] == "tabby_stripes":
        furm = ramp_mat(cid + "_fur", fur["base"], fur["pattern_color"], kind="wave", scale=1.6, rough=0.75,
                        detail=0.0, stops=(0.68, 0.74), distortion=1.2)
    else:
        furm = mat(cid + "_fur", fur["base"], 0.75, sheen=0.4)
    plain = mat(cid + "_furplain", fur["base"], 0.75, sheen=0.4)
    belly = mat(cid + "_belly", fur["belly"], 0.75, sheen=0.4)
    dark = mat(cid + "_dark", "#3A2A22", 0.6)
    white = mat("eyewhite", "#FBFBF7", 0.15)
    iris = mat(cid + "_iris", cdef["eyes"]["color"], 0.2)
    black = mat("pupil", "#050505", 0.1)
    shine = mat("shine", "#FFFFFF", 0.1, emit="#FFFFFF", strength=4)
    pink = mat("nose", "#E58A9A", 0.4)
    mouthm = mat("mouth", "#4A1016", 0.6)
    tongue = mat("tongue", "#E46C7B", 0.4)
    paw = belly if fur["pattern"] == "bicolor" else plain

    J = {}
    for name, (parent, fn) in JOINTS.items():
        J[name] = empty(f"{cid}_{name}", J.get(parent), fn(s, g))

    # Rumpf
    sphere(cid + "_pelvis", (0, 0, 0.03 * s), (0.2 * s * g, 0.17 * s * g, 0.15 * s), furm, J["hips"])
    sphere(cid + "_torso", (0, 0, 0.12 * s), (0.2 * s * g, 0.17 * s * g, 0.25 * s), furm, J["spine"])
    sphere(cid + "_belly", (0, -0.075 * s * g, 0.08 * s), (0.155 * s * g, 0.11 * s * g, 0.22 * s), belly, J["spine"])
    # Kopf
    hr = 0.22 * s * hs
    sphere(cid + "_head", (0, 0, 0.13 * s), (hr, hr * 0.94, hr * 0.9), furm, J["head"])
    for sx in (-1, 1):
        sphere(f"{cid}_cheek{sx}", (sx * 0.125 * s, -0.07 * s, 0.07 * s), (0.11 * s, 0.1 * s, 0.085 * s), plain, J["head"])
        sphere(f"{cid}_muzzle{sx}", (sx * 0.042 * s, -0.205 * s, 0.065 * s), 0.07 * s, belly, J["head"])
        for k, (dz, ang) in enumerate([(0.07, 8), (0.055, 0), (0.04, -8)]):
            cyl(f"{cid}_whisker{sx}{k}", (sx * 0.16 * s, -0.225 * s, dz * s), 0.0025 * s, 0.17 * s,
                mat("whisker", "#F5F5F5", 0.3), J["head"], rot=(0, 90, sx * 12 + ang * sx), verts=6)
    sphere(cid + "_chin", (0, -0.19 * s, 0.015 * s), (0.055 * s, 0.05 * s, 0.04 * s), belly, J["head"])
    sphere(cid + "_nose", (0, -0.262 * s, 0.098 * s), (0.032 * s, 0.022 * s, 0.022 * s), pink, J["head"])
    # Mund (öffnet sich per Skalierung), Mundlinien (Lächeln/Schmollen)
    sphere(cid + "_mouthhole", (0, 0, 0), (0.042 * s, 0.022 * s, 0.035 * s), mouthm, J["mouth"])
    sphere(cid + "_tongue", (0, -0.008 * s, -0.018 * s), (0.026 * s, 0.016 * s, 0.014 * s), tongue, J["mouth"])
    for side, jn in ((1, "mouth_L"), (-1, "mouth_R")):
        cyl(f"{cid}_mline{side}", (side * 0.024 * s, 0, 0), 0.0055 * s, 0.05 * s, dark, J[jn], rot=(0, 90, 0), verts=8)
    # Augen
    for side, jn in ((1, "L"), (-1, "R")):
        sphere(f"{cid}_eyewhite{jn}", (0, 0, 0), (0.06 * s, 0.045 * s, 0.07 * s), white, J["eye_" + jn])
        sphere(f"{cid}_iris{jn}", (0, 0.012 * s, 0), (0.042 * s, 0.012 * s, 0.05 * s), iris, J["pupil_" + jn])
        sphere(f"{cid}_pupil{jn}", (0, 0.004 * s, 0), (0.018 * s, 0.01 * s, 0.036 * s), black, J["pupil_" + jn])
        sphere(f"{cid}_shine{jn}", (0.013 * s, -0.004 * s, 0.018 * s), 0.009 * s, shine, J["pupil_" + jn], seg=12)
        cyl(f"{cid}_brow{jn}", (0, 0, 0), 0.011 * s, 0.075 * s, dark, J["brow_" + jn], rot=(0, 90, 0), verts=10)
    # Ohren
    for side, jn in ((1, "ear_L"), (-1, "ear_R")):
        cone(f"{cid}_ear{side}", (0, 0, 0.075 * s * es), 0.085 * s * es, 0.18 * s * es, plain, J[jn], scale=(1, 0.55, 1))
        cone(f"{cid}_earin{side}", (0, -0.018 * s, 0.065 * s * es), 0.058 * s * es, 0.13 * s * es, pink, J[jn],
             scale=(1, 0.3, 1))
    # Arme
    for side, jn in ((1, "L"), (-1, "R")):
        sphere(f"{cid}_shoulder{jn}", (0, 0, 0), 0.065 * s * g, furm, J["sh_" + jn])
        sphere(f"{cid}_upper{jn}", (0, 0, -0.085 * s), (0.058 * s * g, 0.058 * s * g, 0.1 * s), furm, J["sh_" + jn])
        sphere(f"{cid}_fore{jn}", (0, 0, -0.07 * s), (0.052 * s * g, 0.052 * s * g, 0.09 * s), furm, J["el_" + jn])
        sphere(f"{cid}_paw{jn}", (0, -0.01 * s, -0.155 * s), (0.062 * s, 0.065 * s, 0.055 * s), paw, J["el_" + jn])
    # Beine
    for side, jn in ((1, "L"), (-1, "R")):
        sphere(f"{cid}_thigh{jn}", (0, -0.01 * s, -0.12 * s), (0.08 * s * g, 0.085 * s * g, 0.15 * s), furm, J["leg_" + jn])
        sphere(f"{cid}_foot{jn}", (0, -0.065 * s, -0.31 * s), (0.072 * s, 0.11 * s, 0.048 * s), paw, J["leg_" + jn])
    # Schwanz
    for k, (jn, ln, r) in enumerate([("tail1", 0.14, 0.042), ("tail2", 0.13, 0.038), ("tail3", 0.13, 0.034)]):
        sphere(f"{cid}_tail{k}", (0, 0, ln * s * ts / 2), (r * s, r * s, ln * s * ts * 0.62), furm, J[jn])
    tipm = belly if fur["pattern"] == "bicolor" else mat(cid + "_tip", fur["pattern_color"], 0.75)
    sphere(cid + "_tailtip", (0, 0, 0.13 * s * ts), 0.036 * s, tipm, J["tail3"])
    # Accessoires
    if "red_bandana" in cdef.get("accessories", []):
        red = mat("bandana", "#D62828", 0.7, sheen=0.3)
        torus(cid + "_collar", (0, 0, 0.3 * s), 0.13 * s * g, 0.022 * s, red, J["spine"], scale=(1, 0.9, 1))
        cone(cid + "_bandana", (0, -0.13 * s * g, 0.24 * s), 0.1 * s, 0.13 * s, red, J["spine"],
             rot=(180 + 15, 0, 0), scale=(1, 0.25, 1))
        sphere(cid + "_bell", (0, -0.155 * s * g, 0.28 * s), 0.022 * s, mat("gold", "#E2B13C", 0.25, metal=1.0), J["spine"])
    if "pink_bow" in cdef.get("accessories", []):
        pinkb = mat("bow", "#FF5DA2", 0.5, sheen=0.3)
        for side in (-1, 1):
            sphere(f"{cid}_bow{side}", (0.1 * s + side * 0.045 * s, -0.04 * s, 0.33 * s), (0.045 * s, 0.02 * s, 0.03 * s),
                   pinkb, J["head"], rot=(0, side * 20, 0))
        sphere(cid + "_bowknot", (0.1 * s, -0.045 * s, 0.33 * s), 0.018 * s, pinkb, J["head"])
    return J, s


# ------------------------------------------------------------------ Requisiten
def build_props(J_by_char):
    out = {}
    luna = J_by_char.get("cat_luna")
    if luna:
        J, s = luna
        out["sauce"] = [sphere("sauce_on_mouth", (0.055 * s, -0.255 * s, 0.035 * s), (0.032 * s, 0.014 * s, 0.022 * s),
                               mat("sauce_m", "#7E2410", 0.25), J["head"]),
                        sphere("sauce_drip", (0.07 * s, -0.25 * s, 0.005 * s), (0.012 * s, 0.01 * s, 0.02 * s),
                               mat("sauce_m", "#7E2410", 0.25), J["head"])]
        out["plate_hand"] = plate("plate_hand", (0, -0.33 * s, 0.02 * s), J["spine"])
    lx, ly, lz = LOCATIONS["living_evening"]["props"]["plate_table"]
    ox = LOCATIONS["living_evening"]["origin"][0]
    out["plate_table"] = plate("plate_table", (ox + lx, ly, lz), None)
    return out


def plate(name, loc, parent):
    root = empty(name + "_root", parent, loc)
    objs = [cyl(name + "_plate", (0, 0, 0), 0.14, 0.018, mat("plate", "#FFFFFF", 0.25), root, r2=0.11)]
    fish = mat("fish", "#E39B5B", 0.35)
    objs.append(sphere(name + "_fish", (0, 0, 0.035), (0.085, 0.035, 0.03), fish, root))
    objs.append(cone(name + "_fishtail", (0.1, 0, 0.035), 0.035, 0.06, fish, root, rot=(0, -90, 0), scale=(0.4, 1, 1)))
    objs.append(sphere(name + "_garnish", (-0.06, 0.05, 0.03), 0.02, mat("herb", "#4CAF50", 0.5), root))
    return objs


# ------------------------------------------------------------------ Keyframes
def bulk(obj, path, index, values, frames):
    ad = obj.animation_data or obj.animation_data_create()
    if ad.action is None:
        ad.action = bpy.data.actions.new(obj.name + "_act")
    fc = ad.action.fcurves.find(path, index=index)
    if fc is None:
        fc = ad.action.fcurves.new(path, index=index)
    n = len(frames)
    fc.keyframe_points.add(n)
    co = [0.0] * (2 * n)
    co[0::2] = frames
    co[1::2] = values
    fc.keyframe_points.foreach_set("co", co)
    fc.keyframe_points.foreach_set("interpolation", [1] * n)   # LINEAR
    fc.update()


def animate_char(J, s, ch, frames):
    R = math.radians

    def sel(c):
        return [ch[c][f] for f in frames]

    rest = {n: fn(s, 1.0) for n, (p, fn) in JOINTS.items()}
    rest_g = {n: JOINTS[n][1] for n in JOINTS}
    _ = rest_g
    bulk(J["root"], "location", 0, sel("x"), frames)
    bulk(J["root"], "location", 1, sel("y"), frames)
    bulk(J["root"], "rotation_euler", 2, [R(v) for v in sel("yaw")], frames)
    hz0 = J["hips"].location[2]
    bulk(J["hips"], "location", 2, [hz0 + v for v in sel("hips_z")], frames)
    bulk(J["hips"], "rotation_euler", 0, [R(v) for v in sel("hips_rx")], frames)
    for i, c in enumerate(("spine_rx", "spine_ry", "spine_rz")):
        bulk(J["spine"], "rotation_euler", i, [R(v) for v in sel(c)], frames)
    for i, c in enumerate(("head_rx", "head_ry", "head_rz")):
        bulk(J["head"], "rotation_euler", i, [R(v) for v in sel(c)], frames)
    eb, es_ = sel("ear_back"), sel("ear_spread")
    bulk(J["ear_L"], "rotation_euler", 0, [R(-v) for v in eb], frames)
    bulk(J["ear_R"], "rotation_euler", 0, [R(-v) for v in eb], frames)
    bulk(J["ear_L"], "rotation_euler", 1, [R(14 + v + b * 0.35) for v, b in zip(es_, eb)], frames)
    bulk(J["ear_R"], "rotation_euler", 1, [R(-(14 + v + b * 0.35)) for v, b in zip(es_, eb)], frames)
    for side, sgn in (("L", -1), ("R", 1)):
        bulk(J["sh_" + side], "rotation_euler", 0, [R(v) for v in sel(f"sh{side}_rx")], frames)
        bulk(J["sh_" + side], "rotation_euler", 1, [R(sgn * v) for v in sel(f"sh{side}_out")], frames)
        bulk(J["sh_" + side], "rotation_euler", 2, [R(v) for v in sel(f"sh{side}_rz")], frames)
        bulk(J["el_" + side], "rotation_euler", 0, [R(v) for v in sel(f"el{side}_rx")], frames)
        bulk(J["leg_" + side], "rotation_euler", 0, [R(v) for v in sel(f"leg{side}_rx")], frames)
    for t in ("tail1", "tail2", "tail3"):
        bulk(J[t], "rotation_euler", 0, [R(v) for v in sel(t + "_rx")], frames)
        bulk(J[t], "rotation_euler", 1, [R(v) for v in sel(t + "_ry")], frames)
    eo, ew = sel("eye_open"), sel("eye_wide")
    ps, pdx, pdz = sel("pupil_s"), sel("pupil_dx"), sel("pupil_dz")
    ba, bu = sel("brow_angle"), sel("brow_up")
    for side, sgn in (("L", -1), ("R", 1)):
        e = J["eye_" + side]
        bulk(e, "scale", 0, ew, frames)
        bulk(e, "scale", 1, ew, frames)
        bulk(e, "scale", 2, [w * o for w, o in zip(ew, eo)], frames)
        p = J["pupil_" + side]
        px0, pz0 = p.location[0], p.location[2]
        bulk(p, "scale", 0, ps, frames)
        bulk(p, "scale", 2, ps, frames)
        bulk(p, "location", 0, [px0 + d * 0.014 * s for d in pdx], frames)
        bulk(p, "location", 2, [pz0 + d * 0.014 * s for d in pdz], frames)
        b = J["brow_" + side]
        bz0 = b.location[2]
        bulk(b, "rotation_euler", 1, [R(sgn * a) for a in ba], frames)
        bulk(b, "location", 2, [bz0 + u * 0.014 * s for u in bu], frames)
    mo, sm = sel("mouth_open"), sel("smile")
    bulk(J["mouth"], "scale", 2, [0.12 + 0.95 * o for o in mo], frames)
    bulk(J["mouth"], "scale", 0, [1.0 + 0.25 * o - 0.1 * max(0, -m) for o, m in zip(mo, sm)], frames)
    bulk(J["mouth_L"], "rotation_euler", 1, [R(-v * 28) for v in sm], frames)
    bulk(J["mouth_R"], "rotation_euler", 1, [R(v * 28) for v in sm], frames)
    _ = rest


def key_visibility(objs, changes, frame_end):
    state = {}
    for f, v in sorted(changes):
        state[f] = v
    for o in objs:
        o.hide_render = not state.get(min(state), False) if state else False
        for f, v in sorted(state.items()):
            o.hide_render = not v
            o.keyframe_insert("hide_render", frame=f)
        if o.animation_data and o.animation_data.action:
            for fc in o.animation_data.action.fcurves:
                for k in fc.keyframe_points:
                    k.interpolation = "CONSTANT"


# ------------------------------------------------------------------ Kameras
CAMS = []


def camera_for(f):
    """Aktive Kamera für ein Frame (zusätzlich zu den Timeline-Markern explizit gesetzt)."""
    cam = CAMS[0][1]
    for f0, c in CAMS:
        if f0 <= f:
            cam = c
    return cam


def build_cameras(shots):
    for i, sh in enumerate(shots):
        cd = bpy.data.cameras.new(f"cam{i:02d}")
        cd.sensor_width = 36
        cd.clip_start = 0.05
        cd.clip_end = 60
        cam = bpy.data.objects.new(f"cam{i:02d}_{sh['kind']}", cd)
        COLL.objects.link(cam)
        f0, f1 = sh["f0"], max(sh["f0"] + 1, sh["f1"] - 1)
        for f, loc, tgt in ((f0, sh["loc0"], sh["tgt0"]), (f1, sh["loc1"], sh["tgt1"])):
            cam.location = loc
            cam.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
            cam.keyframe_insert("location", frame=f)
            cam.keyframe_insert("rotation_euler", frame=f)
        cd.lens = sh["lens0"]
        cd.keyframe_insert("lens", frame=f0)
        fl = f0 + 6 if sh["ease"] == "punch" else f1
        cd.lens = sh["lens1"]
        cd.keyframe_insert("lens", frame=fl)
        CAMS.append((sh["f0"], cam))
        m = SCENE.timeline_markers.new(f"shot{i:02d}", frame=sh["f0"])
        m.camera = cam
        if i == 0:
            SCENE.camera = cam


# ------------------------------------------------------------------ Welt + Render
def setup_render():
    w = bpy.data.worlds.new("world")
    w.use_nodes = True
    bg = w.node_tree.nodes.get("Background")
    bg.inputs[0].default_value = hexcol("#9FB6C8")
    bg.inputs[1].default_value = 0.35
    SCENE.world = w
    r = SCENE.render
    rx, ry = [int(v) for v in A["res"].split("x")]
    r.resolution_x, r.resolution_y, r.resolution_percentage = rx, ry, 100
    r.fps = FPS
    r.engine = "CYCLES"
    c = SCENE.cycles
    c.device = "CPU"
    c.samples = int(A["samples"])
    c.use_adaptive_sampling = True
    c.adaptive_threshold = 0.03
    c.use_denoising = True
    try:
        c.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        pass
    c.max_bounces, c.diffuse_bounces, c.glossy_bounces = 4, 2, 2
    c.transmission_bounces, c.transparent_max_bounces = 2, 4
    c.caustics_reflective = c.caustics_refractive = False
    c.blur_glossy = 1.0
    r.use_persistent_data = True
    r.image_settings.file_format = "JPEG"
    r.image_settings.quality = 93
    try:
        SCENE.view_settings.view_transform = "AgX"
        SCENE.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass


def main():
    build_kitchen(LOCATIONS["kitchen_day"]["origin"][0])
    build_living(LOCATIONS["living_evening"]["origin"][0])
    J_by_char = {}
    for cid, c in TL["characters"].items():
        J_by_char[cid] = build_cat(c["def"])
    props = build_props(J_by_char)
    t_build = time.time() - T0

    n = TL["frames"]
    start = int(A["start"])
    end = n - 1 if int(A["end"]) < 0 else min(n - 1, int(A["end"]))
    only = [int(x) for x in A["frames"].split(",") if x.strip()] if A["frames"] else []
    # Keyframes für den benötigten Bereich (+Rand) – spart Zeit bei Teil-Renderings
    lo = max(0, (min(only) if only else start) - 2)
    hi = min(n - 1, (max(only) if only else end) + 2)
    frames = list(range(lo, hi + 1))
    for cid, (J, s) in J_by_char.items():
        animate_char(J, s, TL["characters"][cid]["channels"], frames)
    for name, objs in props.items():
        changes = TL["props"].get(name, [])
        key_visibility(objs, changes, n)
    build_cameras(TL["shots"])
    setup_render()
    t_anim = time.time() - T0 - t_build

    os.makedirs(A["out"], exist_ok=True)
    SCENE.frame_start, SCENE.frame_end = lo, hi
    timings = []
    todo = only or list(range(start, end + 1))
    for f in todo:
        t = time.time()
        SCENE.frame_set(f)
        SCENE.camera = camera_for(f)
        SCENE.render.filepath = os.path.join(A["out"], f"f_{f:05d}.jpg")
        bpy.ops.render.render(write_still=True)
        timings.append(round(time.time() - t, 2))
        if len(timings) % 10 == 1:
            print(f"[nexus3d] Frame {f} gerendert in {timings[-1]} s", flush=True)
    report = {"frames": len(todo), "range": [todo[0], todo[-1]], "build_s": round(t_build, 1),
              "anim_s": round(t_anim, 1), "render_s": round(sum(timings), 1),
              "avg_frame_s": round(sum(timings) / max(1, len(timings)), 2),
              "objects": len(bpy.data.objects), "blender": bpy.app.version_string,
              "res": A["res"], "samples": int(A["samples"])}
    with open(os.path.join(A["out"], f"render_report_{todo[0]:05d}.json"), "w") as fh:
        json.dump(report, fh)
    print("[nexus3d] " + json.dumps(report), flush=True)


main()
