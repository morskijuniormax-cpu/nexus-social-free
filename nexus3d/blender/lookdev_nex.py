"""NEXUS Look-Dev: eine hochwertige Testszene mit Nex (Blender 4.2, Eevee Next oder Cycles).

Ziel: prüfen, ob echte 3D-Modellierung + PBR-Materialien + physikalisches Licht + Nachbearbeitung
die Qualität der Referenz erreichen. Alles wird im Code gebaut; Texturen/HDRI sind CC0 von Poly Haven
(vom Workflow vorab geladen). Fehlt eine Textur, wird ein prozedurales Material verwendet.

Aufruf:  blender -b --factory-startup -P lookdev_nex.py -- --engine EEVEE|CYCLES --out DIR --assets DIR
"""
import bpy, bmesh, math, os, sys, json, time, random
from mathutils import Vector, Euler

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def arg(name, default=None):
    return ARGS[ARGS.index(name) + 1] if name in ARGS else default


ENGINE = arg("--engine", "EEVEE").upper()
OUT = os.path.abspath(arg("--out", "out"))
ASSETS = os.path.abspath(arg("--assets", "assets"))
SHOTS = arg("--shots", "nah,halbnah,totale,untersicht").split(",")
RES = [int(x) for x in arg("--res", "1080x1920").split("x")]
# Tempo-Profil: --samples N (Eevee TAA bzw. Cycles spp), --rt 0/1 (Eevee-Raytracing), --prozent P (Renderauflösung)
SAMPLES = int(arg("--samples", "0")) or None
RT = arg("--rt", "1") != "0"
PROZENT = int(arg("--prozent", "100"))
TAG = arg("--tag", "")
os.makedirs(OUT, exist_ok=True)
random.seed(7)
LOG = {"engine": ENGINE, "shots": {}, "warnungen": [], "assets": []}


def warn(t):
    print("WARNUNG:", t)
    LOG["warnungen"].append(t)


def hexrgb(h, a=1.0):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(((x / 12.92) if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4) for x in c) + (a,)


# ---------------------------------------------------------------- Szene leeren
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
COL = sc.collection

# ---------------------------------------------------------------- Materialien
def bsdf_of(mat):
    return next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")


def setin(node, name, val):
    s = node.inputs.get(name)
    if s is not None:
        try:
            s.default_value = val
        except Exception as e:  # noqa
            warn(f"{node.name}.{name}: {e}")


def tex_path(slot, kind):
    p = os.path.join(ASSETS, f"{slot}_{kind}.jpg")
    return p if os.path.exists(p) else None


def mat(name, color, rough=0.5, metal=0.0, sss=0.0, coat=0.0, sheen=0.0, emit=None, emit_str=0.0,
        slot=None, scale=1.0, tint=1.0, nstr=0.6, bump_noise=0.0, transmission=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = bsdf_of(m)
    setin(b, "Base Color", hexrgb(color) if isinstance(color, str) else color)
    setin(b, "Roughness", rough)
    setin(b, "Metallic", metal)
    if sss:
        setin(b, "Subsurface Weight", sss)
        setin(b, "Subsurface Radius", (0.35, 0.18, 0.1))
        setin(b, "Subsurface Scale", 0.05)
    if coat:
        setin(b, "Coat Weight", coat)
        setin(b, "Coat Roughness", 0.25)
    if sheen:
        setin(b, "Sheen Weight", sheen)
        setin(b, "Sheen Roughness", 0.4)
    if transmission:
        setin(b, "Transmission Weight", transmission)
    if emit:
        setin(b, "Emission Color", hexrgb(emit))
        setin(b, "Emission Strength", emit_str)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (scale, scale, scale)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    normal_src = None
    if slot:
        d, n, r = tex_path(slot, "diff"), tex_path(slot, "nor"), tex_path(slot, "rough")
        if d:
            LOG["assets"].append(slot)
            ti = nt.nodes.new("ShaderNodeTexImage")
            ti.image = bpy.data.images.load(d, check_existing=True)
            ti.projection = "BOX"
            ti.projection_blend = 0.25
            nt.links.new(mp.outputs["Vector"], ti.inputs["Vector"])
            # Farbe der Figur bleibt, Textur liefert Helligkeitsvariation (Stoffstruktur)
            bw = nt.nodes.new("ShaderNodeRGBToBW")
            nt.links.new(ti.outputs["Color"], bw.inputs["Color"])
            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.inputs["To Min"].default_value = 1.0 - 0.35 * tint
            mr.inputs["To Max"].default_value = 1.0 + 0.25 * tint
            nt.links.new(bw.outputs["Val"], mr.inputs["Value"])
            mix = nt.nodes.new("ShaderNodeMix")
            mix.data_type = "RGBA"
            mix.blend_type = "MULTIPLY"
            mix.inputs["Factor"].default_value = 1.0
            mix.inputs[6].default_value = hexrgb(color) if isinstance(color, str) else color
            nt.links.new(mr.outputs["Result"], mix.inputs[7])
            nt.links.new(mix.outputs[2], b.inputs["Base Color"])
            if r:
                tr = nt.nodes.new("ShaderNodeTexImage")
                tr.image = bpy.data.images.load(r, check_existing=True)
                tr.image.colorspace_settings.name = "Non-Color"
                tr.projection = "BOX"; tr.projection_blend = 0.25
                nt.links.new(mp.outputs["Vector"], tr.inputs["Vector"])
                rr = nt.nodes.new("ShaderNodeMapRange")
                rr.inputs["To Min"].default_value = max(0.0, rough - 0.25)
                rr.inputs["To Max"].default_value = min(1.0, rough + 0.2)
                nt.links.new(tr.outputs["Color"], rr.inputs["Value"])
                nt.links.new(rr.outputs["Result"], b.inputs["Roughness"])
            if n:
                tn = nt.nodes.new("ShaderNodeTexImage")
                tn.image = bpy.data.images.load(n, check_existing=True)
                tn.image.colorspace_settings.name = "Non-Color"
                tn.projection = "BOX"; tn.projection_blend = 0.25
                nt.links.new(mp.outputs["Vector"], tn.inputs["Vector"])
                nm = nt.nodes.new("ShaderNodeNormalMap")
                nm.inputs["Strength"].default_value = nstr
                nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
                normal_src = nm.outputs["Normal"]
        else:
            warn(f"Textur {slot} fehlt – prozedurales Material")
            bump_noise = max(bump_noise, 0.15)
    if bump_noise and normal_src is None:
        nz = nt.nodes.new("ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = 60.0 * scale
        nz.inputs["Detail"].default_value = 6.0
        nt.links.new(mp.outputs["Vector"], nz.inputs["Vector"])
        bp = nt.nodes.new("ShaderNodeBump")
        bp.inputs["Strength"].default_value = bump_noise
        nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
        normal_src = bp.outputs["Normal"]
    if normal_src is not None:
        nt.links.new(normal_src, b.inputs["Normal"])
    return m


def mat_random_color(name, c1, c2, rough=0.6, sss=0.0, translucent=0.0):
    """Farbvariation je Instanz (Gras, Blätter) über Object Info → Random."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = bsdf_of(m)
    oi = nt.nodes.new("ShaderNodeObjectInfo")
    cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.color_ramp.elements[0].color = hexrgb(c1)
    cr.color_ramp.elements[1].color = hexrgb(c2)
    nt.links.new(oi.outputs["Random"], cr.inputs["Fac"])
    # leichter Verlauf nach oben (Spitzen heller)
    gc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(gc.outputs["Generated"], sep.inputs["Vector"])
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"; mix.blend_type = "SCREEN"
    nt.links.new(sep.outputs["Z"], mix.inputs["Factor"])
    nt.links.new(cr.outputs["Color"], mix.inputs[6])
    mix.inputs[7].default_value = (0.08, 0.07, 0.0, 1)
    nt.links.new(mix.outputs[2], b.inputs["Base Color"])
    setin(b, "Roughness", rough)
    if sss:
        setin(b, "Subsurface Weight", sss)
    if translucent:
        setin(b, "Transmission Weight", 0.0)
        setin(b, "Sheen Weight", 0.15)
    return m


# ---------------------------------------------------------------- Geometrie-Helfer
def link(ob, parent=None):
    COL.objects.link(ob)
    if parent:
        ob.parent = parent
    return ob


def smooth(me):
    for p in me.polygons:
        p.use_smooth = True


def rbox(name, size, loc, m, bevel=0.06, seg=3, parent=None, rot=(0, 0, 0), subsurf=1):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    bm.to_mesh(me); bm.free()
    smooth(me)
    ob = link(bpy.data.objects.new(name, me), parent)
    ob.location = loc; ob.rotation_euler = rot
    if bevel:
        bv = ob.modifiers.new("bevel", "BEVEL")
        bv.width = bevel; bv.segments = seg; bv.limit_method = "NONE"
    if subsurf:
        sd = ob.modifiers.new("subsurf", "SUBSURF")
        sd.levels = subsurf; sd.render_levels = subsurf
    me.materials.append(m)
    return ob


def sphere(name, r, loc, m, parent=None, scale=(1, 1, 1), seg=32, rot=(0, 0, 0)):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg // 2, radius=r)
    bm.to_mesh(me); bm.free()
    smooth(me)
    ob = link(bpy.data.objects.new(name, me), parent)
    ob.location = loc; ob.scale = scale; ob.rotation_euler = rot
    me.materials.append(m)
    return ob


def ico(name, r, loc, m, parent=None, scale=(1, 1, 1), sub=3):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=r)
    bm.to_mesh(me); bm.free()
    smooth(me)
    ob = link(bpy.data.objects.new(name, me), parent)
    ob.location = loc; ob.scale = scale
    me.materials.append(m)
    return ob


def cyl(name, r1, r2, h, loc, m, parent=None, rot=(0, 0, 0), seg=24, bevel=0.0):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r1, radius2=r2, depth=h)
    bm.to_mesh(me); bm.free()
    smooth(me)
    ob = link(bpy.data.objects.new(name, me), parent)
    ob.location = loc; ob.rotation_euler = rot
    if bevel:
        bv = ob.modifiers.new("bevel", "BEVEL"); bv.width = bevel; bv.segments = 3; bv.limit_method = "ANGLE"
    me.materials.append(m)
    return ob


def tube(name, pts, radius, m, parent=None):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = radius
    cu.bevel_resolution = 4
    cu.use_fill_caps = True
    sp = cu.splines.new("BEZIER")
    sp.bezier_points.add(len(pts) - 1)
    for bp, p in zip(sp.bezier_points, pts):
        bp.co = p
        bp.handle_left_type = bp.handle_right_type = "AUTO"
    ob = link(bpy.data.objects.new(name, cu), parent)
    cu.materials.append(m)
    return ob


# ================================================================== NEX
SKIN = "#c58e62"; HAIR = "#2e1d12"; HOODIE = "#f07f1d"
M_SKIN = bpy.data.materials.new("Haut")
M_SKIN.use_nodes = True
_nt = M_SKIN.node_tree; _b = bsdf_of(M_SKIN)
# Haut mit Bartschatten: Maske über die lokale Z-Höhe des Kopfes (unteres Drittel + Wangen), feines Rauschen = Stoppeln
_tc = _nt.nodes.new("ShaderNodeTexCoord"); _sep = _nt.nodes.new("ShaderNodeSeparateXYZ")
_nt.links.new(_tc.outputs["Object"], _sep.inputs["Vector"])
_mr = _nt.nodes.new("ShaderNodeMapRange")
_mr.inputs["From Min"].default_value = -0.06; _mr.inputs["From Max"].default_value = -0.26   # weicher Übergang unterhalb der Nase
_mr.interpolation_type = "SMOOTHSTEP"
_nt.links.new(_sep.outputs["Z"], _mr.inputs["Value"])
_mr2 = _nt.nodes.new("ShaderNodeMapRange")   # nicht am Hinterkopf (Generated Y: 0 = vorne)
_mr2.inputs["From Min"].default_value = 0.35; _mr2.inputs["From Max"].default_value = 0.0   # vorne + Seiten, nicht Nacken
_mr2.interpolation_type = "SMOOTHSTEP"
_nt.links.new(_sep.outputs["Y"], _mr2.inputs["Value"])
_mul = _nt.nodes.new("ShaderNodeMath"); _mul.operation = "MULTIPLY"
_nt.links.new(_mr.outputs["Result"], _mul.inputs[0]); _nt.links.new(_mr2.outputs["Result"], _mul.inputs[1])
_nz = _nt.nodes.new("ShaderNodeTexNoise"); _nz.inputs["Scale"].default_value = 320.0
_nt.links.new(_tc.outputs["Object"], _nz.inputs["Vector"])
_st = _nt.nodes.new("ShaderNodeMath"); _st.operation = "MULTIPLY"
_nt.links.new(_mul.outputs[0], _st.inputs[0])
_nzr = _nt.nodes.new("ShaderNodeMapRange"); _nzr.inputs["From Min"].default_value = 0.35; _nzr.inputs["To Min"].default_value = 0.72
_nt.links.new(_nz.outputs["Fac"], _nzr.inputs["Value"]); _nt.links.new(_nzr.outputs["Result"], _st.inputs[1])
_mx = _nt.nodes.new("ShaderNodeMix"); _mx.data_type = "RGBA"
_mx.inputs[6].default_value = hexrgb(SKIN); _mx.inputs[7].default_value = hexrgb("#5c3f2c")
_nt.links.new(_st.outputs[0], _mx.inputs["Factor"])
_nt.links.new(_mx.outputs[2], _b.inputs["Base Color"])
setin(_b, "Roughness", 0.48); setin(_b, "Subsurface Weight", 0.18)
setin(_b, "Subsurface Radius", (0.4, 0.2, 0.12)); setin(_b, "Subsurface Scale", 0.04)

M_SKIN_PLAIN = mat("Haut_glatt", SKIN, rough=0.48, sss=0.18)
M_HAIR = mat("Haare", HAIR, rough=0.42, coat=0.35, sheen=0.2, bump_noise=0.25, scale=3.0)
M_HOODIE = mat("Hoodie", HOODIE, rough=0.82, sheen=0.35, slot="hoodie", scale=1.6, tint=0.8, nstr=0.8)
M_RIB = mat("Rippenbund", "#d86b12", rough=0.85, sheen=0.3, slot="hoodie", scale=3.2, tint=0.9, nstr=1.0)
M_JEANS = mat("Jeans", "#1f2d4a", rough=0.78, sheen=0.15, slot="jeans", scale=1.4, tint=1.0, nstr=0.9)
M_SOLE = mat("Sohle", "#f2f0ea", rough=0.55)
M_SHOE = mat("Schuh", "#262a33", rough=0.5, sheen=0.1, bump_noise=0.05)
M_WHITE = mat("Weiss", "#f6f4ef", rough=0.45)
M_EYE_W = mat("Augenweiss", "#f4f1ea", rough=0.15, coat=0.6)
M_IRIS = mat("Iris", "#4a2c17", rough=0.2, coat=1.0)
M_PUPIL = mat("Pupille", "#08080a", rough=0.15, coat=1.0)
M_SHINE = mat("Glanz", "#ffffff", rough=0.1, emit="#ffffff", emit_str=2.5)
M_BROW = mat("Brauen", HAIR, rough=0.6)
M_MOUTH = mat("Mund", "#5a2420", rough=0.4)
M_AGLET = mat("Aglet", "#c9c9c9", rough=0.25, metal=1.0)

nex = bpy.data.objects.new("Nex", None)
link(nex)
# Proportionen: Roblox-artig (Kopf, Torso, 4 Glieder), aber gerundet, mit Stoff, Nähten und echten Gesichtsdetails
TH = 2.0  # Beinhöhe
leg_h, torso_h, head_h = 2.0, 2.0, 1.05
z_hip = leg_h
z_shoulder = z_hip + torso_h

# Beine (Jeans) + Schuhe
for sx in (-0.5, 0.5):
    rbox("Bein", (0.96, 0.92, leg_h - 0.25), (sx, 0, 0.25 + (leg_h - 0.25) / 2), M_JEANS, bevel=0.1, parent=nex)
    rbox("Saum", (0.98, 0.94, 0.12), (sx, 0, 0.33), M_JEANS, bevel=0.05, parent=nex)
    rbox("Sohle", (1.0, 1.24, 0.14), (sx, -0.12, 0.07), M_SOLE, bevel=0.06, parent=nex)
    rbox("Schuh", (0.94, 1.12, 0.26), (sx, -0.1, 0.24), M_SHOE, bevel=0.1, parent=nex)
    for i in range(3):
        rbox("Schnuerung", (0.36, 0.05, 0.035), (sx, -0.52 + i * 0.13, 0.36 + i * 0.015), M_WHITE, bevel=0.015, parent=nex, rot=(0.25, 0, 0), subsurf=0)
# Torso (Hoodie)
rbox("Torso", (2.0, 1.0, torso_h - 0.2), (0, 0, z_hip + 0.1 + (torso_h - 0.2) / 2), M_HOODIE, bevel=0.16, seg=4, parent=nex)
rbox("Bund", (2.02, 1.02, 0.22), (0, 0, z_hip + 0.11), M_RIB, bevel=0.08, parent=nex)
rbox("Tasche", (1.25, 0.08, 0.55), (0, -0.5, z_hip + 0.6), M_HOODIE, bevel=0.04, parent=nex)
rbox("Tasche_Naht", (1.28, 0.06, 0.04), (0, -0.53, z_hip + 0.88), M_RIB, bevel=0.015, parent=nex, subsurf=0)
# Kapuze liegt hinten auf den Schultern, Kragen vorne
sphere("Kapuze", 1.0, (0, 0.42, z_shoulder - 0.05), M_HOODIE, parent=nex, scale=(0.82, 0.42, 0.34))
tube("Kragen", [(-0.55, -0.05, z_shoulder - 0.02), (0, -0.42, z_shoulder - 0.12), (0.55, -0.05, z_shoulder - 0.02)], 0.09, M_RIB, parent=nex)
for sx in (-0.22, 0.22):
    tube("Kordel", [(sx, -0.47, z_shoulder - 0.15), (sx * 1.05, -0.53, z_shoulder - 0.55), (sx * 1.1, -0.54, z_shoulder - 0.85)], 0.025, M_WHITE, parent=nex)
    cyl("Aglet", 0.032, 0.032, 0.12, (sx * 1.1, -0.54, z_shoulder - 0.92), M_AGLET, parent=nex)
# Arme: Ärmel, Bündchen, Hände; leicht angewinkelt (A-Pose + Gewicht auf einem Bein)
for side, sx in ((-1, -1.5), (1, 1.5)):
    arm = bpy.data.objects.new("Arm", None); link(arm, nex)
    arm.location = (sx, 0, z_shoulder - 0.15)
    arm.rotation_euler = (0.08 if side < 0 else -0.12, 0, side * 0.12)
    rbox("Aermel", (0.92, 0.92, 1.55), (0, 0, -0.75), M_HOODIE, bevel=0.14, seg=4, parent=arm)
    rbox("Buendchen", (0.86, 0.86, 0.18), (0, 0, -1.55), M_RIB, bevel=0.06, parent=arm)
    rbox("Hand", (0.74, 0.74, 0.42), (0, 0, -1.85), M_SKIN_PLAIN, bevel=0.16, seg=4, parent=arm)
# Hals + Kopf
cyl("Hals", 0.3, 0.3, 0.3, (0, 0, z_shoulder + 0.05), M_SKIN_PLAIN, parent=nex)
head = bpy.data.objects.new("Kopfgruppe", None); link(head, nex)
head.location = (0, 0, z_shoulder + 0.18 + head_h / 2)
head.rotation_euler = (0.03, 0, -0.06)
kopf = rbox("Kopf", (1.12, 1.06, head_h), (0, 0, 0), M_SKIN, bevel=0.22, seg=5, parent=head)
# Ohren
for sx in (-0.57, 0.57):
    sphere("Ohr", 0.14, (sx, 0.05, 0.02), M_SKIN_PLAIN, parent=head, scale=(0.45, 0.9, 1.1))
# Augen: Augapfel, Iris, Pupille, Glanzlicht – leicht in den Kopf eingelassen
FY = -0.53
for sx in (-0.24, 0.24):
    sphere("Auge", 0.15, (sx, FY + 0.03, 0.08), M_EYE_W, parent=head, scale=(0.95, 0.45, 1.15))
    sphere("Iris", 0.095, (sx + 0.01, FY - 0.02, 0.06), M_IRIS, parent=head, scale=(1, 0.35, 1.1))
    sphere("Pupille", 0.05, (sx + 0.01, FY - 0.045, 0.06), M_PUPIL, parent=head, scale=(1, 0.3, 1.1))
    sphere("Glanz", 0.022, (sx + 0.05, FY - 0.06, 0.12), M_SHINE, parent=head, scale=(1, 0.5, 1))
    rbox("Braue", (0.3, 0.07, 0.075), (sx, FY - 0.01, 0.3 + (0.02 if sx > 0 else 0)), M_BROW, bevel=0.03, parent=head,
         rot=(0, (-0.12 if sx < 0 else 0.18), 0), subsurf=1)
# Nase (dezent) und Mund (Lächeln, Bezier-Röhre)
sphere("Nase", 0.07, (0, FY - 0.01, -0.07), M_SKIN_PLAIN, parent=head, scale=(0.9, 0.8, 0.8))
tube("Mund", [(-0.2, FY - 0.005, -0.22), (0, FY - 0.03, -0.29), (0.21, FY - 0.005, -0.21)], 0.026, M_MOUTH, parent=head)
# Haare: Kappe + einzelne Strähnen-Büschel (Pony nach rechts gestrichen), kurz an den Seiten
rbox("Haarkappe", (1.18, 1.08, 0.32), (0, 0.05, 0.56), M_HAIR, bevel=0.15, seg=4, parent=head)
rbox("Haar_hinten", (1.16, 0.3, 0.62), (0, 0.42, 0.18), M_HAIR, bevel=0.12, seg=4, parent=head)
for sx in (-0.58, 0.58):
    rbox("Haar_Seite", (0.08, 0.8, 0.42), (sx, 0.08, 0.28), M_HAIR, bevel=0.035, parent=head)
for i in range(4):
    x = -0.42 + i * 0.27
    s_ = ico(f"Straehne{i}", 0.26, (x, -0.40, 0.55 + 0.03 * i), M_HAIR, parent=head, scale=(1.25, 1.05, 0.42), sub=3)
    s_.rotation_euler = (0.45, 0.30, 0.55)
for i in range(3):
    s_ = ico(f"Top{i}", 0.34, (-0.3 + i * 0.3, 0.05 + 0.08 * i, 0.70), M_HAIR, parent=head, scale=(1.3, 1.5, 0.42), sub=3)
    s_.rotation_euler = (0.15, 0.2, 0.5)
NS = 0.34
nex.scale = (NS, NS, NS)   # Weltmaßstab: Nex ≈ 1,9 m
nex.location = (0, 0, 0)
nex.rotation_euler = (0, 0, math.radians(12))
NEX_HEAD_Z = (z_shoulder + 0.18 + head_h / 2) * NS

# ================================================================== WELT: Stadtpark am Nachmittag
def mat_boden(name, c1, c2, c3):
    """Rasenboden: großflächige Farbflecken (Rauschen) + feine Struktur – kein einfarbiges Grün."""
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; b = bsdf_of(m)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 0.18; nz.inputs["Detail"].default_value = 6
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.color_ramp.elements[0].position = 0.35; cr.color_ramp.elements[0].color = hexrgb(c1)
    cr.color_ramp.elements[1].position = 0.65; cr.color_ramp.elements[1].color = hexrgb(c2)
    e = cr.color_ramp.elements.new(0.5); e.color = hexrgb(c3)
    nt.links.new(nz.outputs["Fac"], cr.inputs["Fac"]); nt.links.new(cr.outputs["Color"], b.inputs["Base Color"])
    fz = nt.nodes.new("ShaderNodeTexNoise"); fz.inputs["Scale"].default_value = 60
    nt.links.new(tc.outputs["Object"], fz.inputs["Vector"])
    bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.35
    nt.links.new(fz.outputs["Fac"], bp.inputs["Height"]); nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    setin(b, "Roughness", 0.92)
    return m


M_GRASS_GROUND = mat_boden("Rasenboden", "#33601f", "#5f9a2e", "#4a7d27")
M_PATH = mat("Weg", "#b9ab95", rough=0.75, slot="weg", scale=0.35, tint=1.0, nstr=1.0)
M_BARK = mat("Rinde", "#5b3f2a", rough=0.85, slot="rinde", scale=0.8, tint=1.0, nstr=1.0)
M_LEAF = mat_random_color("Laub", "#3f8f2a", "#8cc63f", rough=0.6, translucent=1)
M_BUSH = mat_random_color("Busch", "#2f6e22", "#5fa832", rough=0.65)
M_GRASS = mat_random_color("Gras", "#4c8a24", "#a3cf4a", rough=0.55)
M_WOOD = mat("Holz", "#8a5a34", rough=0.6, slot="holz", scale=0.9, tint=1.0, nstr=0.8)
M_METAL = mat("Metall_gruen", "#1d3b2c", rough=0.35, metal=0.8)
M_LAMP = mat("Lampe", "#ffd9a0", rough=0.2, emit="#ffcf8a", emit_str=6.0)
M_PLASTER = [mat("Putz_a", "#efe3cf", rough=0.85, slot="putz", scale=0.5), mat("Putz_b", "#cfe0ec", rough=0.85, slot="putz", scale=0.5),
             mat("Putz_c", "#f2c9b0", rough=0.85, slot="putz", scale=0.5)]
M_ROOF = mat("Dach", "#9c3d2c", rough=0.7, slot="dach", scale=0.6, tint=1.0, nstr=1.0)
M_GLASS = mat("Glas", "#1f3550", rough=0.05, coat=1.0)
M_WINDOW_WARM = mat("Fenster_Licht", "#ffe1a8", rough=0.3, emit="#ffd28a", emit_str=1.5)
M_FRAME = mat("Rahmen", "#f6f3ec", rough=0.5)
M_FLOWER = [mat("Bluete_" + c, c, rough=0.5, sss=0.2) for c in ("#f25f8f", "#ffd23f", "#ffffff", "#b388ff", "#ff7a3d")]
M_ROCK = mat("Fels", "#8d8579", rough=0.8, slot="fels", scale=0.6, nstr=1.0)


def plane(name, sx, sy, loc, m, sub=0):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=max(1, sub), y_segments=max(1, sub), size=0.5)
    bmesh.ops.scale(bm, vec=Vector((sx, sy, 1)), verts=bm.verts)
    bm.to_mesh(me); bm.free()
    ob = link(bpy.data.objects.new(name, me)); ob.location = loc
    me.materials.append(m)
    return ob


# Boden: großer Rasen, leicht hügelig; Weg als eigene Fläche
ground = plane("Boden", 220, 220, (0, 0, 0), M_GRASS_GROUND, sub=80)
dsp = ground.modifiers.new("huegel", "DISPLACE")
tx = bpy.data.textures.new("huegel", "CLOUDS"); tx.noise_scale = 18.0
dsp.texture = tx; dsp.strength = 1.4; dsp.mid_level = 0.5
# flache Zone um die Szene (keine Hügel unter Nex): Vertex-Gruppe
vg = ground.vertex_groups.new(name="huegel")
for v in ground.data.vertices:
    d = math.hypot(v.co.x, v.co.y)
    vg.add([v.index], min(1.0, max(0.0, (d - 14) / 25)), "REPLACE")
dsp.vertex_group = "huegel"


def path_x(y):
    return 1.6 * math.sin(y * 0.12) + 1.8


weg_me = bpy.data.meshes.new("Weg")
bm = bmesh.new()
rows = []
for i in range(81):
    y = -40 + i * 1.0
    cx = path_x(y)
    rows.append((bm.verts.new((cx - 1.1, y, 0.015)), bm.verts.new((cx + 1.1, y, 0.015))))
for a, b2 in zip(rows, rows[1:]):
    bm.faces.new((a[0], a[1], b2[1], b2[0]))
bm.to_mesh(weg_me); bm.free()
weg = link(bpy.data.objects.new("Weg", weg_me)); weg_me.materials.append(M_PATH)

# ---------------------------------------------------------------- Gras + Blumen (Geometry Nodes)
gras_col = bpy.data.collections.new("GrasHalme"); sc.collection.children.link(gras_col)


def blade(name, h, bend, m):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    pts = []
    n = 5
    for i in range(n + 1):
        t = i / n
        w = 0.022 * (1 - t) + 0.002
        y = bend * t * t
        pts.append((bm.verts.new((-w, y, h * t)), bm.verts.new((w, y, h * t))))
    for a, b2 in zip(pts, pts[1:]):
        bm.faces.new((a[0], a[1], b2[1], b2[0]))
    bm.to_mesh(me); bm.free()
    smooth(me)
    ob = bpy.data.objects.new(name, me); gras_col.objects.link(ob)
    me.materials.append(m)
    return ob


for i, (h, b) in enumerate([(0.22, 0.05), (0.3, 0.09), (0.18, 0.03), (0.26, 0.12), (0.34, 0.06)]):
    blade(f"Halm{i}", h, b, M_GRASS)
gras_col.hide_render = False
blumen_col = bpy.data.collections.new("Blumen"); sc.collection.children.link(blumen_col)
for i, mf in enumerate(M_FLOWER):
    stem = bpy.data.objects.new(f"Blume{i}", None); blumen_col.objects.link(stem)
    me = bpy.data.meshes.new(f"Blume{i}")
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=6, radius1=0.006, radius2=0.004, depth=0.24)
    bmesh.ops.translate(bm, vec=Vector((0, 0, 0.12)), verts=bm.verts)
    for k in range(5):
        a = k / 5 * math.tau
        r = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.028)
        bmesh.ops.scale(bm, vec=Vector((1.0, 0.55, 0.3)), verts=r["verts"])
        bmesh.ops.rotate(bm, cent=Vector((0, 0, 0)), matrix=Euler((0, 0, a)).to_matrix(), verts=r["verts"])
        bmesh.ops.translate(bm, vec=Vector((0.03 * math.cos(a), 0.03 * math.sin(a), 0.245)), verts=r["verts"])
    c = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.018)
    bmesh.ops.translate(bm, vec=Vector((0, 0, 0.25)), verts=c["verts"])
    bm.to_mesh(me); bm.free(); smooth(me)
    ob = bpy.data.objects.new(f"BlumeMesh{i}", me); blumen_col.objects.link(ob)
    me.materials.append(M_GRASS); me.materials.append(mf)
    for p in me.polygons:
        p.material_index = 1 if p.center.z > 0.2 else 0
    bpy.data.objects.remove(stem)
for c in (gras_col, blumen_col):
    c.hide_viewport = True   # nur über Instanzen sichtbar
    lc = bpy.context.view_layer.layer_collection.children.get(c.name)
    if lc:
        lc.exclude = True


def scatter(target, coll, density, smin, smax, seed, name):
    ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N = ng.nodes
    gi = N.new("NodeGroupInput"); go = N.new("NodeGroupOutput")
    dist = N.new("GeometryNodeDistributePointsOnFaces")
    dist.inputs["Density"].default_value = density
    dist.inputs["Seed"].default_value = seed
    ci = N.new("GeometryNodeCollectionInfo")
    ci.inputs["Collection"].default_value = coll
    ci.inputs["Separate Children"].default_value = True
    ci.inputs["Reset Children"].default_value = True
    iop = N.new("GeometryNodeInstanceOnPoints")
    iop.inputs["Pick Instance"].default_value = True
    rr = N.new("FunctionNodeRandomValue"); rr.data_type = "FLOAT_VECTOR"
    rr.inputs[0].default_value = (-0.15, -0.15, 0.0); rr.inputs[1].default_value = (0.15, 0.15, 6.283)
    rs = N.new("FunctionNodeRandomValue"); rs.data_type = "FLOAT"
    rs.inputs[2].default_value = smin; rs.inputs[3].default_value = smax
    ri = N.new("FunctionNodeRandomValue"); ri.data_type = "INT"
    ri.inputs[4].default_value = 0; ri.inputs[5].default_value = 50
    join = N.new("GeometryNodeJoinGeometry")
    L = ng.links
    L.new(gi.outputs[0], dist.inputs["Mesh"])
    L.new(dist.outputs["Points"], iop.inputs["Points"])
    L.new(ci.outputs[0], iop.inputs["Instance"])
    L.new(rr.outputs[0], iop.inputs["Rotation"])
    L.new(rs.outputs[1], iop.inputs["Scale"])
    L.new(ri.outputs[2], iop.inputs["Instance Index"])
    L.new(gi.outputs[0], join.inputs[0])
    L.new(iop.outputs[0], join.inputs[0])
    L.new(join.outputs[0], go.inputs[0])
    md = target.modifiers.new(name, "NODES"); md.node_group = ng
    return md


# Rasenstück rund um die Szene (Gras nur in Kameranähe – spart Renderzeit), Weg ausgespart
lawn_me = bpy.data.meshes.new("Rasen")
bm = bmesh.new()
bmesh.ops.create_grid(bm, x_segments=120, y_segments=140, size=0.5)
bmesh.ops.scale(bm, vec=Vector((40, 48, 1)), verts=bm.verts)
bmesh.ops.translate(bm, vec=Vector((0, 13, 0.0)), verts=bm.verts)
weg_faces = [f for f in bm.faces if abs(f.calc_center_median().x - path_x(f.calc_center_median().y)) < 1.25]
bmesh.ops.delete(bm, geom=weg_faces, context="FACES")
bm.to_mesh(lawn_me); bm.free()
lawn = link(bpy.data.objects.new("Rasen", lawn_me)); lawn_me.materials.append(M_GRASS_GROUND)
scatter(lawn, gras_col, 300.0, 0.45, 1.0, 3, "Gras")
fl_me = lawn_me.copy(); flowers = link(bpy.data.objects.new("BlumenFlaeche", fl_me)); flowers.location.z = 0.002
scatter(flowers, blumen_col, 5.0, 0.8, 1.4, 11, "Blumen")

# ---------------------------------------------------------------- Bäume, Büsche, Steine
def tree(loc, h=4.5, r=2.2, seed=0):
    rnd = random.Random(seed)
    t = bpy.data.objects.new("Baum", None); link(t); t.location = loc
    cyl("Stamm", 0.28, 0.18, h, (0, 0, h / 2), M_BARK, parent=t, seg=16, bevel=0.03)
    for k in range(3):
        a = rnd.uniform(0, math.tau)
        br = cyl("Ast", 0.09, 0.05, 1.4, (0.5 * math.cos(a), 0.5 * math.sin(a), h * 0.72), M_BARK, parent=t, seg=10)
        br.rotation_euler = (math.cos(a) * 0.9, -math.sin(a) * 0.9, 0)
    tex = bpy.data.textures.new("laub", "CLOUDS"); tex.noise_scale = 0.45
    for k in range(7):
        a = rnd.uniform(0, math.tau); d = rnd.uniform(0.0, r * 0.55)
        z = h + rnd.uniform(-0.3, 1.2)
        s = rnd.uniform(0.8, 1.25) * r * 0.55
        b = ico("Krone", 1.0, (d * math.cos(a), d * math.sin(a), z), M_LEAF, parent=t, scale=(s, s, s * 0.85), sub=4)
        dm = b.modifiers.new("buschig", "DISPLACE"); dm.texture = tex; dm.strength = 0.35
    return t


TREES = [((-6.5, 9, 0), 5.2, 2.6), ((7.5, 14, 0), 6.0, 3.0), ((-3.5, 22, 0), 5.5, 2.8), ((12, 26, 0), 6.5, 3.2),
         ((-13, 18, 0), 6.2, 3.1), ((4, 34, 0), 7.0, 3.4), ((-9, 34, 0), 6.0, 3.0), ((16, 8, 0), 5.0, 2.5)]
for i, (p, h, r) in enumerate(TREES):
    tree(p, h, r, seed=i)
btex = bpy.data.textures.new("busch", "CLOUDS"); btex.noise_scale = 0.3
for i, p in enumerate([(-3.2, 6.5, 0.45), (-2.1, 7.2, 0.4), (5.2, 9.5, 0.5), (6.3, 10.2, 0.45), (-8.5, 12.5, 0.55), (9.5, 18, 0.5)]):
    b = ico("Busch", 1.0, p, M_BUSH, scale=(0.95, 0.85, 0.7), sub=4)
    dm = b.modifiers.new("buschig", "DISPLACE"); dm.texture = btex; dm.strength = 0.25
for p, s in [((-2.6, 4.2, 0.1), 0.45), ((3.8, 6.1, 0.05), 0.3), ((-5.5, 15, 0.1), 0.7)]:
    rk = ico("Stein", s, p, M_ROCK, scale=(1.3, 1.0, 0.7), sub=3)
    dm = rk.modifiers.new("form", "DISPLACE"); dm.texture = btex; dm.strength = 0.2

# Bank + Laterne neben dem Weg
bank = bpy.data.objects.new("Bank", None); link(bank); bank.location = (-1.6, 3.2, 0); bank.rotation_euler = (0, 0, math.radians(15))
for i in range(4):
    rbox("Latte", (1.9, 0.12, 0.05), (0, -0.2 + i * 0.14, 0.48), M_WOOD, bevel=0.015, parent=bank, subsurf=0)
for i in range(3):
    rbox("Lehne", (1.9, 0.05, 0.11), (0, 0.33, 0.68 + i * 0.15), M_WOOD, bevel=0.015, parent=bank, subsurf=0, rot=(0.18, 0, 0))
for sx in (-0.8, 0.8):
    rbox("Fuss", (0.07, 0.6, 0.48), (sx, 0.05, 0.24), M_METAL, bevel=0.02, parent=bank, subsurf=0)
lat = bpy.data.objects.new("Laterne", None); link(lat); lat.location = (3.6, 5.0, 0)
cyl("Mast", 0.07, 0.05, 3.6, (0, 0, 1.8), M_METAL, parent=lat, seg=16)
cyl("Sockel", 0.16, 0.12, 0.4, (0, 0, 0.2), M_METAL, parent=lat, seg=16)
rbox("Leuchte", (0.32, 0.32, 0.42), (0, 0, 3.75), M_LAMP, bevel=0.04, parent=lat)
rbox("Leuchtendach", (0.46, 0.46, 0.08), (0, 0, 4.0), M_METAL, bevel=0.03, parent=lat)

# Häuserzeile im Hintergrund (Fassaden mit Fenstern, Rahmen, Dächern)
def house(loc, w, d, h, mplaster, rot=0.0, seed=0):
    rnd = random.Random(seed)
    hs = bpy.data.objects.new("Haus", None); link(hs); hs.location = loc; hs.rotation_euler = (0, 0, rot)
    rbox("Wand", (w, d, h), (0, 0, h / 2), mplaster, bevel=0.05, parent=hs, subsurf=0)
    me = bpy.data.meshes.new("Dach"); bm = bmesh.new()
    v = [bm.verts.new(p) for p in [(-w / 2 - 0.3, -d / 2 - 0.3, h), (w / 2 + 0.3, -d / 2 - 0.3, h), (w / 2 + 0.3, d / 2 + 0.3, h),
                                    (-w / 2 - 0.3, d / 2 + 0.3, h), (-w / 2 - 0.3, 0, h + d * 0.45), (w / 2 + 0.3, 0, h + d * 0.45)]]
    for f in [(0, 1, 5, 4), (3, 4, 5, 2), (0, 4, 3), (1, 2, 5), (0, 3, 2, 1)]:
        bm.faces.new([v[i] for i in f])
    bm.to_mesh(me); bm.free()
    roof = link(bpy.data.objects.new("Dach", me), hs); me.materials.append(M_ROOF)
    bv = roof.modifiers.new("bevel", "BEVEL"); bv.width = 0.05; bv.segments = 2
    floors = max(1, int(h // 2.8))
    cols = max(1, int(w // 1.9))
    for fz in range(floors):
        for cx in range(cols):
            x = -w / 2 + (cx + 0.5) * w / cols
            z = 1.5 + fz * 2.8
            if fz == 0 and cx == cols // 2:
                rbox("Tuer", (0.95, 0.1, 2.0), (x, -d / 2 - 0.03, 1.0), M_WOOD, bevel=0.03, parent=hs, subsurf=0)
                continue
            rbox("Rahmen", (1.0, 0.12, 1.35), (x, -d / 2 - 0.04, z), M_FRAME, bevel=0.03, parent=hs, subsurf=0)
            rbox("Fenster", (0.82, 0.12, 1.17), (x, -d / 2 - 0.06, z), M_WINDOW_WARM if rnd.random() < 0.25 else M_GLASS,
                 bevel=0.01, parent=hs, subsurf=0)
            rbox("Sims", (1.15, 0.25, 0.08), (x, -d / 2 - 0.1, z - 0.72), M_FRAME, bevel=0.02, parent=hs, subsurf=0)
    return hs


for i, (x, y, w, h) in enumerate([(-16, 44, 7.5, 9.5), (-7.5, 46, 8.0, 11.5), (1.5, 45, 7.0, 8.5), (10, 46, 8.5, 12.0), (19, 44, 7.0, 9.0)]):
    house((x, y, 0), w, 7.0, h, M_PLASTER[i % 3], rot=math.radians(random.uniform(-3, 3)), seed=i)

# ================================================================== Licht, Himmel, Farbmanagement
world = bpy.data.worlds.new("Welt"); sc.world = world; world.use_nodes = True
wn = world.node_tree
bg = next(n for n in wn.nodes if n.type == "BACKGROUND")
hdr = os.path.join(ASSETS, "himmel.hdr")
if os.path.exists(hdr) and arg("--himmel", "sonnig") == "hdri":
    et = wn.nodes.new("ShaderNodeTexEnvironment"); et.image = bpy.data.images.load(hdr)
    mpw = wn.nodes.new("ShaderNodeMapping"); tcw = wn.nodes.new("ShaderNodeTexCoord")
    mpw.inputs["Rotation"].default_value = (0, 0, math.radians(140))
    wn.links.new(tcw.outputs["Generated"], mpw.inputs["Vector"]); wn.links.new(mpw.outputs["Vector"], et.inputs["Vector"])
    wn.links.new(et.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 0.9
    LOG["assets"].append("himmel")
else:
    sky = wn.nodes.new("ShaderNodeTexSky"); sky.sky_type = "NISHITA"; sky.sun_elevation = math.radians(38); sky.sun_rotation = math.radians(-38 + 180); sky.sun_disc = False
    sky.air_density = 1.2; sky.dust_density = 0.6
    wn.links.new(sky.outputs["Color"], bg.inputs["Color"]); bg.inputs["Strength"].default_value = 0.32
    LOG["assets"].append("himmel_nishita")
    out_w = next(n for n in wn.nodes if n.type == "OUTPUT_WORLD")
    tcg = wn.nodes.new("ShaderNodeTexCoord"); sepg = wn.nodes.new("ShaderNodeSeparateXYZ")
    wn.links.new(tcg.outputs["Generated"], sepg.inputs["Vector"])
    mrg = wn.nodes.new("ShaderNodeMapRange"); mrg.inputs["From Min"].default_value = 0.0; mrg.inputs["From Max"].default_value = 0.7
    wn.links.new(sepg.outputs["Z"], mrg.inputs["Value"])
    rmp = wn.nodes.new("ShaderNodeValToRGB")
    rmp.color_ramp.elements[0].color = hexrgb("#d2ecff"); rmp.color_ramp.elements[1].color = hexrgb("#1f6fd6")
    e_ = rmp.color_ramp.elements.new(0.35); e_.color = hexrgb("#6fb4f2")
    wn.links.new(mrg.outputs["Result"], rmp.inputs["Fac"])
    bgc = wn.nodes.new("ShaderNodeBackground"); bgc.inputs["Strength"].default_value = 1.0
    wn.links.new(rmp.outputs["Color"], bgc.inputs["Color"])
    lp = wn.nodes.new("ShaderNodeLightPath"); mxs = wn.nodes.new("ShaderNodeMixShader")
    wn.links.new(lp.outputs["Is Camera Ray"], mxs.inputs["Fac"])
    wn.links.new(bg.outputs["Background"], mxs.inputs[1]); wn.links.new(bgc.outputs["Background"], mxs.inputs[2])
    wn.links.new(mxs.outputs[0], out_w.inputs["Surface"])
# stilisierte Wolken (eigene Geometrie, weich weiß) – sonniger Comic-Himmel wie in der Referenz-Optik
M_CLOUD = mat("Wolke", "#ffffff", rough=1.0, sss=0.3, emit="#fff6ea", emit_str=0.35)
for ci_ in range(8):
    cx, cy, cz = random.uniform(-90, 90), random.uniform(110, 170), random.uniform(32, 62)
    for k in range(random.randint(5, 8)):
        r_ = random.uniform(5, 10)
        ico(f"Wolke{ci_}_{k}", r_, (cx + random.uniform(-14, 14), cy + random.uniform(-4, 4), cz + random.uniform(-2, 4) + (r_ - 5) * 0.3),
            M_CLOUD, scale=(1.3, 1.0, 0.75), sub=3)
world.mist_settings.start = 12; world.mist_settings.depth = 90; world.mist_settings.falloff = "QUADRATIC"

sun = bpy.data.lights.new("Sonne", "SUN"); sun.energy = 5.2; sun.color = (1.0, 0.9, 0.74); sun.angle = math.radians(2.0)
so = link(bpy.data.objects.new("Sonne", sun)); so.rotation_euler = (math.radians(52), 0, math.radians(-38))
# weiches Fülllicht von der Kamera-Seite (Himmelsblau), Kante/Rim von hinten
fill = bpy.data.lights.new("Fuell", "AREA"); fill.energy = 220; fill.size = 6; fill.color = (0.75, 0.85, 1.0)
fo = link(bpy.data.objects.new("Fuell", fill)); fo.location = (-3, -7, 3.5); fo.rotation_euler = (math.radians(70), 0, math.radians(-25))
rim = bpy.data.lights.new("Rim", "AREA"); rim.energy = 160; rim.size = 2; rim.color = (1.0, 0.85, 0.65)
ro = link(bpy.data.objects.new("Rim", rim)); ro.location = (2.2, 3.0, 3.2); ro.rotation_euler = (math.radians(-60), 0, math.radians(200))
lamp = bpy.data.lights.new("Laternenlicht", "POINT"); lamp.energy = 60; lamp.color = (1.0, 0.8, 0.5); lamp.shadow_soft_size = 0.2
link(bpy.data.objects.new("Laternenlicht", lamp)).location = (3.6, 5.0, 3.7)

vs = sc.view_settings
try:
    vs.view_transform = "AgX"; vs.look = "AgX - Punchy"
except Exception as e:
    warn(f"AgX: {e}")
vs.exposure = 0.15
sc.render.resolution_x, sc.render.resolution_y = RES
sc.render.resolution_percentage = PROZENT
sc.render.image_settings.file_format = "PNG"
sc.render.image_settings.color_depth = "8"
sc.view_layers[0].use_pass_mist = True

if ENGINE == "CYCLES":
    sc.render.engine = "CYCLES"
    cy = sc.cycles
    cy.device = "CPU"; cy.samples = SAMPLES or 96; cy.use_adaptive_sampling = True; cy.adaptive_threshold = 0.02
    cy.use_denoising = True
    try:
        cy.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        pass
    cy.max_bounces = 6; cy.diffuse_bounces = 3; cy.glossy_bounces = 2; cy.transmission_bounces = 4; cy.volume_bounces = 0
    cy.caustics_reflective = False; cy.caustics_refractive = False
    sc.render.use_persistent_data = True
else:
    for eng in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
        try:
            sc.render.engine = eng; break
        except Exception:
            continue
    ev = sc.eevee
    for k, v in (("taa_render_samples", SAMPLES or 64), ("use_raytracing", RT), ("use_shadows", True), ("shadow_ray_count", 3),
                 ("shadow_step_count", 8), ("use_gtao", True), ("gtao_distance", 1.5), ("use_volumetric_shadows", True)):
        try:
            setattr(ev, k, v)
        except Exception as e:
            warn(f"eevee.{k}: {e}")
    try:
        ev.ray_tracing_options.resolution_scale = "1"
    except Exception:
        pass

# ---------------------------------------------------------------- Nachbearbeitung (Compositor)
try:
    sc.use_nodes = True
    T = sc.node_tree
    for n in list(T.nodes):
        T.nodes.remove(n)
    rl = T.nodes.new("CompositorNodeRLayers")
    comp = T.nodes.new("CompositorNodeComposite")
    # Luftperspektive: Nebel nach Tiefe (Mist-Pass), leicht blau
    mist_mix = T.nodes.new("CompositorNodeMixRGB"); mist_mix.blend_type = "MIX"
    mist_mix.inputs[2].default_value = (0.75, 0.87, 1.0, 1)
    mm = T.nodes.new("CompositorNodeMath"); mm.operation = "MULTIPLY"; mm.inputs[1].default_value = 0.25
    T.links.new(rl.outputs["Mist"], mm.inputs[0]); T.links.new(mm.outputs[0], mist_mix.inputs[0])
    T.links.new(rl.outputs["Image"], mist_mix.inputs[1])
    # dezentes Bloom
    gl = T.nodes.new("CompositorNodeGlare"); gl.glare_type = "FOG_GLOW"; gl.quality = "HIGH"; gl.threshold = 0.85; gl.size = 8; gl.mix = -0.72
    T.links.new(mist_mix.outputs[0], gl.inputs[0])
    # Grading: warme Lichter, kühle Schatten, etwas mehr Sättigung
    cb = T.nodes.new("CompositorNodeColorBalance"); cb.correction_method = "LIFT_GAMMA_GAIN"
    cb.lift = (0.985, 1.0, 1.03); cb.gain = (1.05, 1.0, 0.94)
    T.links.new(gl.outputs[0], cb.inputs[1])
    hs = T.nodes.new("CompositorNodeHueSat")
    hs.inputs["Saturation"].default_value = 1.12
    T.links.new(cb.outputs[0], hs.inputs["Image"])
    # Vignette
    em = T.nodes.new("CompositorNodeEllipseMask"); em.width = 0.95; em.height = 0.92
    bl = T.nodes.new("CompositorNodeBlur"); bl.size_x = 220; bl.size_y = 220; bl.filter_type = "GAUSS"
    T.links.new(em.outputs[0], bl.inputs[0])
    vig_r = T.nodes.new("CompositorNodeMapRange")
    vig_r.inputs["From Min"].default_value = 0; vig_r.inputs["From Max"].default_value = 1
    vig_r.inputs["To Min"].default_value = 0.78; vig_r.inputs["To Max"].default_value = 1.0
    T.links.new(bl.outputs[0], vig_r.inputs[0])
    vig = T.nodes.new("CompositorNodeMixRGB"); vig.blend_type = "MULTIPLY"; vig.inputs[0].default_value = 1.0
    T.links.new(hs.outputs[0], vig.inputs[1]); T.links.new(vig_r.outputs[0], vig.inputs[2])
    T.links.new(vig.outputs[0], comp.inputs[0])
except Exception as e:
    warn(f"Compositor: {e}")

# ================================================================== Kameras
def cam(name, loc, target, lens, fstop, focus_obj_loc=None):
    cd = bpy.data.cameras.new(name); cd.lens = lens; cd.sensor_width = 36; cd.sensor_fit = "AUTO"
    co = link(bpy.data.objects.new(name, cd)); co.location = loc
    tgt = Vector(target)
    co.rotation_euler = (tgt - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    cd.dof.use_dof = True; cd.dof.aperture_fstop = fstop
    cd.dof.focus_distance = (Vector(focus_obj_loc or target) - Vector(loc)).length
    cd.clip_end = 400
    return co


HZ = NEX_HEAD_Z
CAMS = {
    "nah": cam("nah", (0.45, -2.1, HZ - 0.03), (0.02, 0, HZ - 0.05), 85, 1.8),
    "halbnah": cam("halbnah", (0.7, -2.1, 1.45), (0.0, 0, 1.3), 50, 2.8, (0, 0, HZ)),
    "totale": cam("totale", (1.7, -5.0, 0.8), (0.3, 3.0, 1.45), 26, 5.6, (0, 0, 1.0)),
    "untersicht": cam("untersicht", (0.7, -2.4, 0.18), (0.0, 0.4, 1.75), 18, 6.0, (0, 0, 1.2)),
}

# ================================================================== Rendern
for name in SHOTS:
    if name not in CAMS:
        continue
    sc.camera = CAMS[name]
    sc.render.filepath = os.path.join(OUT, f"{ENGINE.lower()}{TAG}_{name}.png")
    t0 = time.time()
    try:
        bpy.ops.render.render(write_still=True)
        LOG["shots"][name] = {"sekunden": round(time.time() - t0, 1), "datei": os.path.basename(sc.render.filepath)}
    except Exception as e:
        LOG["shots"][name] = {"fehler": str(e)[:300]}
    print("SHOT", name, LOG["shots"][name], flush=True)

LOG["engine_effektiv"] = sc.render.engine
LOG["objekte"] = len(bpy.data.objects)
LOG["profil"] = {"samples": SAMPLES, "raytracing": RT, "prozent": PROZENT, "res": RES}
json.dump(LOG, open(os.path.join(OUT, f"log_{ENGINE.lower()}{TAG}.json"), "w"), ensure_ascii=False, indent=1)
print("FERTIG", json.dumps(LOG, ensure_ascii=False))
