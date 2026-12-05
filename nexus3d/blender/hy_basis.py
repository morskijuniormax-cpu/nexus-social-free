"""NEXUS Hybrid: gemeinsame Bausteine (Materialien, Grundkörper, Himmel, Render- und Farbeinstellungen).

Wird von hy_figur.py, hy_welten.py und hybrid.py in Blender 4.2 importiert. Texturen sind CC0 (Poly Haven),
alles andere wird im Code erzeugt. Keine Roblox-Assets.
"""
import bpy, bmesh, math, os, random
from mathutils import Vector, Euler

ASSETS = "assets"
LOG = {"warnungen": [], "assets": []}


def init(assets):
    global ASSETS
    ASSETS = os.path.abspath(assets)


def warn(t):
    print("WARNUNG:", t, flush=True)
    LOG["warnungen"].append(t)


def hexrgb(h, a=1.0):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(((x / 12.92) if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4) for x in c) + (a,)


def shade(h, f):
    """Farbe heller (f>1) oder dunkler (f<1) als Hex."""
    h = h.lstrip("#")
    c = [min(255, max(0, int(int(h[i:i + 2], 16) * f))) for i in (0, 2, 4)]
    return "#%02x%02x%02x" % tuple(c)


def col():
    return bpy.context.scene.collection


def bsdf_of(m):
    return next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")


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


_MATS = {}


def mat(name, color, rough=0.5, metal=0.0, sss=0.0, coat=0.0, sheen=0.0, emit=None, emit_str=0.0,
        slot=None, scale=1.0, tint=1.0, nstr=0.6, bump_noise=0.0, alpha=1.0):
    key = (name, color, rough, metal, sss, coat, sheen, emit, emit_str, slot, scale, tint, nstr, bump_noise, alpha)
    if key in _MATS:
        return _MATS[key]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = bsdf_of(m)
    setin(b, "Base Color", hexrgb(color))
    setin(b, "Roughness", rough)
    setin(b, "Metallic", metal)
    if sss:
        setin(b, "Subsurface Weight", sss)
        setin(b, "Subsurface Radius", (0.35, 0.18, 0.1))
        setin(b, "Subsurface Scale", 0.05)
    if coat:
        setin(b, "Coat Weight", coat); setin(b, "Coat Roughness", 0.25)
    if sheen:
        setin(b, "Sheen Weight", sheen); setin(b, "Sheen Roughness", 0.4)
    if emit:
        setin(b, "Emission Color", hexrgb(emit)); setin(b, "Emission Strength", emit_str)
    if alpha < 1.0:
        setin(b, "Alpha", alpha)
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
            ti.projection = "BOX"; ti.projection_blend = 0.25
            nt.links.new(mp.outputs["Vector"], ti.inputs["Vector"])
            bw = nt.nodes.new("ShaderNodeRGBToBW")
            nt.links.new(ti.outputs["Color"], bw.inputs["Color"])
            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.inputs["To Min"].default_value = 1.0 - 0.35 * tint
            mr.inputs["To Max"].default_value = 1.0 + 0.25 * tint
            nt.links.new(bw.outputs["Val"], mr.inputs["Value"])
            mix = nt.nodes.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.blend_type = "MULTIPLY"
            mix.inputs["Factor"].default_value = 1.0
            mix.inputs[6].default_value = hexrgb(color)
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
    _MATS[key] = m
    return m


def mat_random_color(name, c1, c2, rough=0.6):
    """Farbvariation je Objekt/Instanz (Laub, Gras) über Object Info → Random."""
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; b = bsdf_of(m)
    oi = nt.nodes.new("ShaderNodeObjectInfo")
    cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.color_ramp.elements[0].color = hexrgb(c1); cr.color_ramp.elements[1].color = hexrgb(c2)
    nt.links.new(oi.outputs["Random"], cr.inputs["Fac"])
    gc = nt.nodes.new("ShaderNodeTexCoord"); sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(gc.outputs["Generated"], sep.inputs["Vector"])
    mix = nt.nodes.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.blend_type = "SCREEN"
    nt.links.new(sep.outputs["Z"], mix.inputs["Factor"])
    nt.links.new(cr.outputs["Color"], mix.inputs[6])
    mix.inputs[7].default_value = (0.08, 0.07, 0.0, 1)
    nt.links.new(mix.outputs[2], b.inputs["Base Color"])
    setin(b, "Roughness", rough)
    return m


def mat_flecken(name, c1, c2, c3, scale=0.18, rough=0.92, bump=0.35):
    """Fläche mit großen Farbflecken + feiner Struktur (Rasen, Asphalt)."""
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; b = bsdf_of(m)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = scale; nz.inputs["Detail"].default_value = 6
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.color_ramp.elements[0].position = 0.35; cr.color_ramp.elements[0].color = hexrgb(c1)
    cr.color_ramp.elements[1].position = 0.65; cr.color_ramp.elements[1].color = hexrgb(c2)
    e = cr.color_ramp.elements.new(0.5); e.color = hexrgb(c3)
    nt.links.new(nz.outputs["Fac"], cr.inputs["Fac"]); nt.links.new(cr.outputs["Color"], b.inputs["Base Color"])
    fz = nt.nodes.new("ShaderNodeTexNoise"); fz.inputs["Scale"].default_value = 60
    nt.links.new(tc.outputs["Object"], fz.inputs["Vector"])
    bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = bump
    nt.links.new(fz.outputs["Fac"], bp.inputs["Height"]); nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    setin(b, "Roughness", rough)
    return m


# ---------------------------------------------------------------- Geometrie
def link(ob, parent=None):
    col().objects.link(ob)
    if parent is not None:
        ob.parent = parent
    return ob


def empty(name, loc=(0, 0, 0), parent=None):
    e = bpy.data.objects.new(name, None)
    link(e, parent)
    e.location = loc
    return e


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
        bv = ob.modifiers.new("bevel", "BEVEL"); bv.width = bevel; bv.segments = seg; bv.limit_method = "NONE"
    if subsurf:
        sd = ob.modifiers.new("subsurf", "SUBSURF"); sd.levels = subsurf; sd.render_levels = subsurf
    me.materials.append(m)
    return ob


def box(name, size, loc, m, parent=None, rot=(0, 0, 0), bevel=0.0):
    """Kantiger Quader (Architektur) – günstig, optional mit kleiner Fase."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    bm.to_mesh(me); bm.free()
    ob = link(bpy.data.objects.new(name, me), parent)
    ob.location = loc; ob.rotation_euler = rot
    if bevel:
        bv = ob.modifiers.new("bevel", "BEVEL"); bv.width = bevel; bv.segments = 1; bv.limit_method = "ANGLE"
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


def ico(name, r, loc, m, parent=None, scale=(1, 1, 1), sub=3, rot=(0, 0, 0)):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=r)
    bm.to_mesh(me); bm.free()
    smooth(me)
    ob = link(bpy.data.objects.new(name, me), parent)
    ob.location = loc; ob.scale = scale; ob.rotation_euler = rot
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
    cu.dimensions = "3D"; cu.bevel_depth = radius; cu.bevel_resolution = 4; cu.use_fill_caps = True
    sp = cu.splines.new("BEZIER")
    sp.bezier_points.add(len(pts) - 1)
    for bp, p in zip(sp.bezier_points, pts):
        bp.co = p
        bp.handle_left_type = bp.handle_right_type = "AUTO"
    ob = link(bpy.data.objects.new(name, cu), parent)
    cu.materials.append(m)
    return ob


def plane(name, sx, sy, loc, m, sub=0, parent=None, rot=(0, 0, 0)):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=max(1, sub), y_segments=max(1, sub), size=0.5)
    bmesh.ops.scale(bm, vec=Vector((sx, sy, 1)), verts=bm.verts)
    bm.to_mesh(me); bm.free()
    ob = link(bpy.data.objects.new(name, me), parent)
    ob.location = loc; ob.rotation_euler = rot
    me.materials.append(m)
    return ob


def text(name, body, loc, size, m, parent=None, rot=(math.radians(90), 0, 0), extrude=0.02):
    cu = bpy.data.curves.new(name, "FONT")
    cu.body = body; cu.size = size; cu.extrude = extrude; cu.align_x = "CENTER"; cu.align_y = "CENTER"
    ob = link(bpy.data.objects.new(name, cu), parent)
    ob.location = loc; ob.rotation_euler = rot
    cu.materials.append(m)
    return ob


# ---------------------------------------------------------------- Himmel + Wolken
def himmel(sonne_elev=38.0, sonne_rot=-38.0, staerke=0.32):
    """Licht: Nishita-Himmel. Kamera sieht einen gesättigten Comic-Verlauf (wie Look-Dev 3)."""
    sc = bpy.context.scene
    world = bpy.data.worlds.new("Welt"); sc.world = world; world.use_nodes = True
    wn = world.node_tree
    bg = next(n for n in wn.nodes if n.type == "BACKGROUND")
    out_w = next(n for n in wn.nodes if n.type == "OUTPUT_WORLD")
    sky = wn.nodes.new("ShaderNodeTexSky"); sky.sky_type = "NISHITA"
    sky.sun_elevation = math.radians(sonne_elev); sky.sun_rotation = math.radians(sonne_rot + 180); sky.sun_disc = False
    sky.air_density = 1.2; sky.dust_density = 0.6
    wn.links.new(sky.outputs["Color"], bg.inputs["Color"]); bg.inputs["Strength"].default_value = staerke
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
    world.mist_settings.start = 12; world.mist_settings.depth = 90; world.mist_settings.falloff = "QUADRATIC"
    return world


def wolken(rnd, n=8, ymin=110, ymax=170):
    m = mat("Wolke", "#ffffff", rough=1.0, sss=0.3, emit="#fff6ea", emit_str=0.35)
    obs = []
    for ci in range(n):
        cx, cy, cz = rnd.uniform(-90, 90), rnd.uniform(ymin, ymax), rnd.uniform(32, 62)
        for k in range(rnd.randint(5, 8)):
            r_ = rnd.uniform(5, 10)
            obs.append(ico(f"Wolke{ci}_{k}", r_, (cx + rnd.uniform(-14, 14), cy + rnd.uniform(-4, 4), cz + rnd.uniform(-2, 4) + (r_ - 5) * 0.3),
                           m, scale=(1.3, 1.0, 0.75), sub=3))
    return obs


def sonne(energy=5.2, elev=38.0, rot=-38.0, color=(1.0, 0.9, 0.74), angle=2.0):
    s = bpy.data.lights.new("Sonne", "SUN"); s.energy = energy; s.color = color; s.angle = math.radians(angle)
    so = link(bpy.data.objects.new("Sonne", s))
    so.rotation_euler = (math.radians(90 - elev), 0, math.radians(rot))
    return so


def flaechenlicht(name, energy, size, loc, rot, color=(1, 1, 1), shape="SQUARE", size_y=None):
    l_ = bpy.data.lights.new(name, "AREA"); l_.energy = energy; l_.size = size; l_.color = color; l_.shape = shape
    if size_y is not None:
        l_.size_y = size_y
    o = link(bpy.data.objects.new(name, l_)); o.location = loc; o.rotation_euler = rot
    return o


# ---------------------------------------------------------------- Render + Farbe
def render_setup(res, prozent, samples, transparent, exposure=0.15):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    cy = sc.cycles
    cy.device = "CPU"; cy.samples = samples; cy.use_adaptive_sampling = True; cy.adaptive_threshold = 0.03
    cy.use_denoising = True
    try:
        cy.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        pass
    cy.max_bounces = 5; cy.diffuse_bounces = 3; cy.glossy_bounces = 2; cy.transmission_bounces = 2; cy.volume_bounces = 0
    cy.transparent_max_bounces = 4
    cy.caustics_reflective = False; cy.caustics_refractive = False
    cy.sample_clamp_indirect = 8.0
    sc.render.use_persistent_data = True
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.resolution_percentage = prozent
    sc.render.film_transparent = transparent
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA" if transparent else "RGB"
    sc.render.image_settings.color_depth = "8"
    sc.render.image_settings.compression = 15
    vs = sc.view_settings
    try:
        vs.view_transform = "AgX"; vs.look = "AgX - Punchy"
    except Exception as e:
        warn(f"AgX: {e}")
    vs.exposure = exposure
    sc.view_layers[0].use_pass_mist = not transparent


def compositor(mit_nebel):
    """Farbkorrektur wie Look-Dev; Nebel nach Tiefe nur für Hintergründe. Vignette kommt erst im Schnitt."""
    sc = bpy.context.scene
    sc.use_nodes = True
    T = sc.node_tree
    for n in list(T.nodes):
        T.nodes.remove(n)
    rl = T.nodes.new("CompositorNodeRLayers")
    comp = T.nodes.new("CompositorNodeComposite")
    comp.use_alpha = True
    src = rl.outputs["Image"]
    if mit_nebel:
        mist_mix = T.nodes.new("CompositorNodeMixRGB"); mist_mix.blend_type = "MIX"
        mist_mix.inputs[2].default_value = (0.75, 0.87, 1.0, 1)
        mm = T.nodes.new("CompositorNodeMath"); mm.operation = "MULTIPLY"; mm.inputs[1].default_value = 0.22
        T.links.new(rl.outputs["Mist"], mm.inputs[0]); T.links.new(mm.outputs[0], mist_mix.inputs[0])
        T.links.new(src, mist_mix.inputs[1])
        gl = T.nodes.new("CompositorNodeGlare"); gl.glare_type = "FOG_GLOW"; gl.quality = "MEDIUM"; gl.threshold = 0.85; gl.size = 8; gl.mix = -0.75
        T.links.new(mist_mix.outputs[0], gl.inputs[0])
        src = gl.outputs[0]
    cb = T.nodes.new("CompositorNodeColorBalance"); cb.correction_method = "LIFT_GAMMA_GAIN"
    cb.lift = (0.985, 1.0, 1.03); cb.gain = (1.05, 1.0, 0.94)
    T.links.new(src, cb.inputs[1])
    hs = T.nodes.new("CompositorNodeHueSat"); hs.inputs["Saturation"].default_value = 1.12
    T.links.new(cb.outputs[0], hs.inputs["Image"])
    if mit_nebel:
        T.links.new(hs.outputs[0], comp.inputs["Image"])
    else:
        sa = T.nodes.new("CompositorNodeSetAlpha"); sa.mode = "REPLACE_ALPHA"
        T.links.new(hs.outputs[0], sa.inputs["Image"]); T.links.new(rl.outputs["Alpha"], sa.inputs["Alpha"])
        T.links.new(sa.outputs[0], comp.inputs["Image"])


def kamera(name, loc, target, lens, fstop, focus_point, overscan=1.0):
    """overscan > 1: breiteres Bild als die Nenn-Einstellung (Reserve für Zoom und Schwenk im Schnitt)."""
    cd = bpy.data.cameras.new(name); cd.lens = lens; cd.sensor_width = 36 * overscan; cd.sensor_fit = "AUTO"
    co = link(bpy.data.objects.new(name, cd)); co.location = loc
    co.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    cd.dof.use_dof = True; cd.dof.aperture_fstop = fstop
    cd.dof.focus_distance = max(0.3, (Vector(focus_point) - Vector(loc)).length)
    cd.clip_start = 0.05; cd.clip_end = 400
    return co
