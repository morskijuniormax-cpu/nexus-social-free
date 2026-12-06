"""NEXUS Universe: Maple Street in Nexton – a connected, reusable set with four seasonal layers.

Layout (meters, street along X):
  south houses  y = -16 .. -24  | south sidewalk y = -6 .. -3.2 | road y = -3 .. 3.8 (curbs)
  north sidewalk y = 4 .. 7      | front yards y = 7 .. 13       | north houses y = 13 .. 22
  west end  x = -34 .. -14: shopping corner (bakery, toy store) with decorated windows
  middle    x = -10 .. 10 : Nex's house (x=-4) and the neighbours (x=8)
  east end  x = 16 .. 40  : Maple Park (lawn, path, trees, benches, big snowman, Christmas tree)
The shared geometry is always the same; saison() switches ground cover, vegetation, decorations, light and weather.
Winter (with Christmas decorations) is implemented in full; spring/summer/autumn change the same objects.
"""
import bpy, math, random
import numpy as np
from mathutils import Vector
from hy_basis import (mat, mat_random_color, hexrgb, link, empty, rbox, box, sphere, ico, cyl, tube, plane, text,
                      himmel, sonne, flaechenlicht, warn)

SAISONS = ("winter", "spring", "summer", "autumn")
_M = {}


def _m(key, *a, **k):
    if key not in _M:
        _M[key] = mat(key, *a, **k)
    return _M[key]


def _schnee():
    """Procedural snow: bright, slightly blue in shadow, fine bump, faint sparkle."""
    if "Schnee" in _M:
        return _M["Schnee"]
    m = bpy.data.materials.new("Schnee"); m.use_nodes = True
    nt = m.node_tree; b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = hexrgb("#f3f7fc")
    b.inputs["Roughness"].default_value = 0.55
    try:
        b.inputs["Coat Weight"].default_value = 0.05      # no subsurface: on large ground areas it costs a lot of render time
    except KeyError:
        pass
    nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 3.5; nz.inputs["Detail"].default_value = 6
    bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.18
    nt.links.new(nz.outputs["Fac"], bp.inputs["Height"]); nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    _M["Schnee"] = m
    return m


def _lichterkette(name, pts, n, farben, staerke=6.0, r=0.045, parent=None):
    """Emissive bulbs along a polyline (string lights)."""
    mats = [_m(f"Birne_{c}", c, rough=0.3, emit=c, emit_str=staerke) for c in farben]
    seg = [(Vector(a), Vector(b)) for a, b in zip(pts, pts[1:])]
    laenge = sum((b - a).length for a, b in seg)
    kabel = tube(name + "_Kabel", pts, 0.01, _m("Kabel", "#1b1d1f", rough=0.6), parent=parent)
    for i in range(n):
        d = laenge * (i + 0.5) / n
        for a, b in seg:
            l_ = (b - a).length
            if d <= l_:
                p = a + (b - a) * (d / l_)
                sphere(f"{name}_B{i}", r, tuple(p - Vector((0, 0, 0.05))), mats[i % len(mats)], parent=parent, seg=8)
                break
            d -= l_
    return kabel


def _haus(x, y, breite, tiefe, hoehe, farbe, dach_farbe, tuer_farbe, rnd, nord=True, name="Haus", schnee=True, deko=True):
    """Two-storey house with pitched roof, windows, porch, door; front faces the street."""
    s = -1 if nord else 1           # front direction (-Y for north row)
    h = empty(name, (x, y, 0))
    if not nord:
        h.rotation_euler = (0, 0, math.pi)
    M_W = _m(f"Fassade_{farbe}", farbe, rough=0.8, slot="putz", scale=0.5, tint=0.85, nstr=0.5)
    M_TR = _m("Zierholz", "#f1ede4", rough=0.5)
    M_D = _m(f"Dach_{dach_farbe}", dach_farbe, rough=0.7, slot="dach", scale=0.6, tint=0.9, nstr=0.8)
    M_G = _m("Fensterglas_dunkel", "#24364d", rough=0.08, coat=1.0)
    M_WARM = _m("Fenster_warm", "#ffd9a0", rough=0.3, emit="#ffc77a", emit_str=3.0)
    M_TUER = _m(f"Tuer_{tuer_farbe}", tuer_farbe, rough=0.4, coat=0.3)
    M_GOLD = _m("Messing", "#c9a24a", rough=0.25, metal=1.0)
    M_HOLZ = _m("Holz_Veranda", "#9a7a5c", rough=0.7, slot="holz", scale=0.8, tint=0.7, nstr=0.6)
    box("Korpus", (breite, tiefe, hoehe), (0, tiefe / 2, hoehe / 2), M_W, parent=h)
    box("Sockel", (breite + 0.1, tiefe + 0.1, 0.5), (0, tiefe / 2, 0.25), _m("Sockel", "#8b857b", rough=0.75), parent=h)
    # roof: two slabs, ridge along X
    neig = math.radians(36)
    lang = (tiefe / 2) / math.cos(neig) + 0.6
    for sy in (-1, 1):
        d = rbox("Dachflaeche", (breite + 0.9, lang, 0.22), (0, tiefe / 2 + sy * (lang / 2 - 0.6) * math.cos(neig) * 0.98,
                 hoehe + (lang / 2 - 0.3) * math.sin(neig)), M_D, bevel=0.03, parent=h, rot=(sy * neig, 0, 0), subsurf=0)
        d["saison_dach"] = True
        if schnee:
            sn = rbox("Dachschnee", (breite + 0.95, lang - 0.15, 0.22), (0, tiefe / 2 + sy * (lang / 2 - 0.6) * math.cos(neig) * 0.98,
                      hoehe + (lang / 2 - 0.3) * math.sin(neig) + 0.17), _schnee(), bevel=0.09, seg=3, parent=h, rot=(sy * neig, 0, 0), subsurf=1)
            sn["saison"] = "winter"
    giebel_h = (tiefe / 2) * math.tan(neig)
    for gx in (-breite / 2, breite / 2):   # gable triangles
        me = bpy.data.meshes.new("Giebel")
        me.from_pydata([(gx, 0, hoehe), (gx, tiefe, hoehe), (gx, tiefe / 2, hoehe + giebel_h)], [], [(0, 1, 2)])
        ob = link(bpy.data.objects.new("Giebel", me), h); me.materials.append(M_W)
    box("Schornstein", (0.8, 0.8, 2.4), (breite * 0.28, tiefe * 0.62, hoehe + giebel_h * 0.6 + 0.8), _m("Ziegel", "#8a4b3a", rough=0.8), parent=h)
    # windows: two rows on the front
    fy = -0.02
    for zi, z in enumerate((1.6, 4.1)):
        for xi, wx in enumerate((-breite * 0.32, breite * 0.32) if zi == 0 else (-breite * 0.32, 0.0, breite * 0.32)):
            if zi == 0 and abs(wx) < 1.2:
                continue
            warm = rnd.random() < 0.75
            box("Fensterrahmen", (1.5, 0.16, 1.6), (wx, fy, z), M_TR, parent=h)
            box("Fenster", (1.3, 0.16, 1.4), (wx, fy - 0.02, z), M_WARM if warm else M_G, parent=h)
            box("Sprosse_v", (0.06, 0.18, 1.4), (wx, fy - 0.04, z), M_TR, parent=h)
            box("Sprosse_h", (1.3, 0.18, 0.06), (wx, fy - 0.04, z), M_TR, parent=h)
            box("Fensterbank", (1.7, 0.32, 0.1), (wx, fy - 0.14, z - 0.82), M_TR, parent=h)
            if schnee:
                sn = rbox("Fensterbank_Schnee", (1.66, 0.3, 0.08), (wx, fy - 0.14, z - 0.74), _schnee(), bevel=0.03, parent=h)
                sn["saison"] = "winter"
            for lx in (-1.0, 1.0):
                box("Laden", (0.5, 0.08, 1.6), (wx + lx * 1.05, fy - 0.03, z), _m(f"Laden_{tuer_farbe}", tuer_farbe, rough=0.55), parent=h)
    # door + porch
    box("Tuerrahmen", (1.6, 0.18, 2.6), (0, fy, 1.6), M_TR, parent=h)
    box("Tuer", (1.25, 0.18, 2.35), (0, fy - 0.03, 1.48), M_TUER, parent=h)
    sphere("Tuerknauf", 0.06, (0.45, fy - 0.16, 1.45), M_GOLD, parent=h)
    box("Veranda", (4.2, 2.2, 0.35), (0, -1.1, 0.18), M_HOLZ, parent=h)
    for i in range(2):
        box("Stufe", (2.0, 0.45, 0.17), (0, -2.4 - i * 0.45, 0.26 - i * 0.17 * 0.5 - 0.08), M_HOLZ, parent=h)
    box("Vordach", (4.4, 2.3, 0.18), (0, -1.1, 3.25), M_TR, parent=h)
    for px in (-1.9, 1.9):
        cyl("Saeule", 0.1, 0.1, 3.0, (px, -2.05, 1.75), M_TR, parent=h, seg=12)
    if schnee:
        sn = rbox("Vordach_Schnee", (4.45, 2.35, 0.16), (0, -1.1, 3.4), _schnee(), bevel=0.06, parent=h)
        sn["saison"] = "winter"
    if deko:
        kranz = empty("Kranz", (0, fy - 0.2, 2.15), h); kranz["saison"] = "winter_weihnachten"
        for k in range(14):
            a = k / 14 * math.tau
            ico("Kranzzweig", 0.12, (0.3 * math.cos(a), 0, 0.3 * math.sin(a)), _m("Tanne", "#1f4d2b", rough=0.7), parent=kranz, sub=1)
        sphere("Schleife", 0.08, (0, -0.05, -0.3), _m("Schleife_rot", "#c8202c", rough=0.4), parent=kranz)
        # string lights along the eaves and porch roof
        lk = empty("Dachlichter", (0, 0, 0), h); lk["saison"] = "winter_weihnachten"
        _lichterkette("Traufe", [(-breite / 2 - 0.3, -0.35, hoehe + 0.05), (breite / 2 + 0.3, -0.35, hoehe + 0.05)], 26,
                      ["#ffd27a", "#ff5a4e", "#5ad1ff", "#7dff8a"], parent=lk)
        _lichterkette("Veranda", [(-2.2, -2.3, 3.15), (2.2, -2.3, 3.15)], 12, ["#ffd27a"], parent=lk)
    return h


def _baum_kahl(loc, h, rnd, schnee=True):
    t = empty("Baum_kahl", loc)
    M_B = _m("Rinde", "#4e3a2b", rough=0.85, slot="rinde", scale=0.8, tint=1.0, nstr=1.0)
    cyl("Stamm", 0.22, 0.13, h, (0, 0, h / 2), M_B, parent=t, seg=12)
    for k in range(7):
        a = k / 7 * math.tau + rnd.uniform(-0.3, 0.3)
        z = h * rnd.uniform(0.45, 0.85)
        l_ = rnd.uniform(1.4, 2.4)
        p0 = (0, 0, z); p1 = (math.cos(a) * l_ * 0.6, math.sin(a) * l_ * 0.6, z + l_ * 0.55); p2 = (math.cos(a) * l_, math.sin(a) * l_, z + l_ * 0.9)
        tube("Ast", [p0, p1, p2], 0.06, M_B, parent=t)
        if schnee:
            s_ = tube("Ast_Schnee", [(p1[0], p1[1], p1[2] + 0.06), (p2[0], p2[1], p2[2] + 0.06)], 0.035, _schnee(), parent=t)
            s_["saison"] = "winter"
    krone = []
    for k in range(6):   # foliage for spring/summer/autumn (hidden in winter)
        a = rnd.uniform(0, math.tau); d = rnd.uniform(0, 1.0)
        b = ico("Krone", 1.0, (d * math.cos(a), d * math.sin(a), h + rnd.uniform(-0.2, 1.0)), _m("Laub_sommer", "#4c9a2f", rough=0.6),
                parent=t, scale=(1.5, 1.5, 1.25), sub=2)
        b["saison_laub"] = True
        krone.append(b)
    return t


def _tanne(loc, h, lichter=True, schnee=True):
    t = empty("Tanne", loc)
    cyl("Stamm", 0.15, 0.12, 0.8, (0, 0, 0.4), _m("Rinde_dunkel", "#3b2a1f", rough=0.9), parent=t, seg=10)
    M_T = _m("Tanne_gruen", "#1e5232", rough=0.75)
    for i in range(4):
        z = 0.7 + i * h * 0.22
        r = h * (0.38 - i * 0.075)
        cyl("Tannenstufe", r, r * 0.2, h * 0.34, (0, 0, z + h * 0.17), M_T, parent=t, seg=14)
        if schnee:
            s_ = cyl("Tannenschnee", r * 0.92, r * 0.25, h * 0.08, (0, 0, z + h * 0.28), _schnee(), parent=t, seg=14)
            s_["saison"] = "winter"
    if lichter:
        lk = empty("Baumlichter", (0, 0, 0), t); lk["saison"] = "winter_weihnachten"
        pts = []
        for k in range(46):
            f = k / 46
            z = 0.9 + f * h * 0.82
            r = h * 0.36 * (1 - f) + 0.15
            a = f * math.tau * 4.5
            pts.append((r * math.cos(a), r * math.sin(a), z))
        _lichterkette("Spirale", pts, 60, ["#ffd27a", "#ff5a4e", "#ffd27a", "#5ad1ff"], staerke=8.0, r=0.05, parent=lk)
    return t


def _fussspuren(weg, schritt=0.95, spur=0.17):
    """Big footprints in the snow along a polyline (story beat: 'Footprints! Big ones. Leading into the park.')."""
    # soft impressions (Quality Phase 1): shaded hollow in a cool snow tone, slightly raised packed rim
    M = _m("Fussspur", "#aebcd0", rough=0.95, sss=0.2)
    M2 = _m("Fussspur_Rand", "#f3f6fa", rough=0.85, sss=0.2)
    n = 0
    for (x0, y0), (x1, y1) in zip(weg, weg[1:]):
        L = math.hypot(x1 - x0, y1 - y0)
        a = math.atan2(y1 - y0, x1 - x0)
        nx, ny = -math.sin(a), math.cos(a)
        d = 0.3
        while d < L:
            seite = 1 if n % 2 == 0 else -1
            x = x0 + (x1 - x0) * d / L + nx * spur * seite
            y = y0 + (y1 - y0) * d / L + ny * spur * seite
            rbox(f"Spur_{n}", (0.46, 0.22, 0.01), (x, y, 0.186), M, bevel=0.004, seg=3, subsurf=2, rot=(0, 0, a))
            rbox(f"Spurrand_{n}", (0.58, 0.32, 0.03), (x, y, 0.174), M2, bevel=0.012, seg=3, subsurf=2, rot=(0, 0, a))
            d += schritt
            n += 1


def _laterne(loc, licht=True):
    l_ = empty("Laterne", loc)
    M = _m("Laternenmetall", "#1b2a24", rough=0.35, metal=0.8)
    cyl("Mast", 0.08, 0.06, 4.2, (0, 0, 2.1), M, parent=l_, seg=12)
    cyl("Kopf", 0.32, 0.22, 0.5, (0, 0, 4.45), M, parent=l_, seg=12)
    sphere("Leuchte", 0.2, (0, 0, 4.15), _m("Lampe_warm", "#ffe2b0", rough=0.2, emit="#ffd08a", emit_str=12.0), parent=l_)
    if licht:
        p = bpy.data.lights.new("Laternenlicht", "POINT"); p.energy = 260; p.color = (1.0, 0.78, 0.5); p.shadow_soft_size = 0.3
        o = link(bpy.data.objects.new("Laternenlicht", p), l_); o.location = (0, 0, 4.0)
    return l_


def _auto(loc, rotz, farbe, schnee=True):
    a = empty("Auto", loc); a.rotation_euler = (0, 0, rotz)
    M = _m(f"Lack_{farbe}", farbe, rough=0.25, coat=1.0, metal=0.3)
    rbox("Karosserie", (4.2, 1.8, 0.8), (0, 0, 0.75), M, bevel=0.2, seg=4, parent=a)
    rbox("Kabine", (2.4, 1.65, 0.7), (-0.2, 0, 1.45), M, bevel=0.22, seg=4, parent=a)
    rbox("Scheiben", (2.3, 1.68, 0.5), (-0.2, 0, 1.47), _m("Autoglas", "#1c2633", rough=0.05, coat=1.0), bevel=0.15, parent=a)
    for wx in (-1.35, 1.35):
        for wy in (-0.85, 0.85):
            cyl("Rad", 0.38, 0.38, 0.28, (wx, wy, 0.38), _m("Reifen", "#141414", rough=0.8), parent=a, rot=(math.radians(90), 0, 0), seg=20)
    for sx in (-1, 1):
        sphere("Scheinwerfer", 0.12, (2.08, sx * 0.62, 0.85), _m("Scheinwerfer", "#fff6e0", rough=0.1, emit="#fff1d0", emit_str=1.5), parent=a)
    if schnee:
        for (sx_, sy_, sz_, z) in ((2.3, 1.6, 0.16, 1.88), (1.1, 1.6, 0.14, 1.2)):
            s_ = rbox("Autoschnee", (sx_, sy_, sz_), (-0.2 if z > 1.5 else 1.55, 0, z), _schnee(), bevel=0.07, parent=a)
            s_["saison"] = "winter"
    return a


def _zaun(x0, x1, y, schnee=True):
    M = _m("Zaunholz", "#f2efe8", rough=0.6)
    n = int((x1 - x0) / 0.35)
    for i in range(n):
        box("Latte", (0.12, 0.05, 0.95), (x0 + i * 0.35, y, 0.48), M)
    box("Querlatte", (x1 - x0, 0.05, 0.08), ((x0 + x1) / 2, y + 0.04, 0.75), M)
    box("Querlatte", (x1 - x0, 0.05, 0.08), ((x0 + x1) / 2, y + 0.04, 0.3), M)
    if schnee:
        s_ = rbox("Zaunschnee", (x1 - x0, 0.14, 0.07), ((x0 + x1) / 2, y, 0.98), _schnee(), bevel=0.03)
        s_["saison"] = "winter"


def _laden(x, y, breite, farbe, name_schild, schaufenster, rnd):
    """Shop with flat roof, big display window, awning, sign and a decorated window."""
    h = empty("Laden_" + name_schild, (x, y, 0))
    M_W = _m(f"Ladenfassade_{farbe}", farbe, rough=0.75, slot="putz", scale=0.5, tint=0.85, nstr=0.5)
    box("Korpus", (breite, 9.0, 7.0), (0, 4.5, 3.5), M_W, parent=h)
    box("Gesims", (breite + 0.3, 9.3, 0.5), (0, 4.5, 7.2), _m("Gesims", "#e8e1d4", rough=0.6), parent=h)
    s_ = rbox("Flachdach_Schnee", (breite + 0.2, 9.2, 0.3), (0, 4.5, 7.55), _schnee(), bevel=0.1, parent=h); s_["saison"] = "winter"
    box("Schaufensterrahmen", (breite * 0.62, 0.2, 2.6), (-breite * 0.12, -0.02, 1.9), _m("Ladenrahmen", "#2b2b2f", rough=0.4), parent=h)
    box("Schaufenster", (breite * 0.58, 0.2, 2.35), (-breite * 0.12, -0.05, 1.9), _m("Schaufenster_hell", "#fff0d6", rough=0.2, emit="#ffe2b0", emit_str=2.2), parent=h)
    box("Ladentuer", (1.3, 0.2, 2.5), (breite * 0.33, -0.04, 1.3), _m("Ladentuer_glas", "#ffe8c0", rough=0.1, emit="#ffd9a0", emit_str=1.5), parent=h)
    box("Schildtafel", (breite * 0.7, 0.15, 0.9), (0, -0.12, 4.0), _m("Schild_dunkel", "#1d2a3a", rough=0.5), parent=h)
    text("Schild", name_schild, (0, -0.22, 4.0), 0.55, _m("Schildschrift", "#ffe9b8", rough=0.3, emit="#ffd98a", emit_str=4.0), parent=h)
    # awning stripes
    for i in range(int(breite / 0.6)):
        c = "#c8202c" if i % 2 == 0 else "#f4f1ea"
        box("Markise", (0.6, 1.4, 0.06), (-breite / 2 + 0.3 + i * 0.6, -0.7, 3.25), _m(f"Markise_{c}", c, rough=0.7), parent=h,
            rot=(math.radians(-18), 0, 0))
    # decorated window: displays inside
    deko = empty("Schaufensterdeko", (0, 0, 0), h); deko["saison"] = "winter_weihnachten"
    for i, (dx, dz, c) in enumerate(schaufenster):
        box("Geschenk", (0.45, 0.4, 0.45), (-breite * 0.12 + dx, 0.3, dz), _m(f"Geschenk_{c}", c, rough=0.4), parent=deko)
        box("Band", (0.08, 0.42, 0.47), (-breite * 0.12 + dx, 0.3, dz), _m("Band_gold", "#e3b341", rough=0.3, metal=0.6), parent=deko)
    _lichterkette("Schaufensterlicht", [(-breite * 0.42, -0.16, 3.15), (breite * 0.18, -0.16, 3.15)], 18, ["#ffd27a", "#ff5a4e"], parent=deko)
    t = _tanne((-breite * 0.12 + 0.9, 0.45, 0.6), 1.6, lichter=True, schnee=False); t.parent = deko
    return h


def schneemann(loc, mit_schal=True):
    s = empty("Schneemann", loc)
    for z, r in ((0.55, 0.62), (1.42, 0.46), (2.08, 0.33)):
        sphere("Kugel", r, (0, 0, z), _schnee(), parent=s, seg=24)
    M_K = _m("Kohle", "#141414", rough=0.7)
    for ex in (-0.11, 0.11):
        sphere("Auge", 0.045, (ex, -0.3, 2.16), M_K, parent=s, seg=10)
    cyl("Karotte", 0.06, 0.0, 0.32, (0, -0.45, 2.06), _m("Karotte", "#f07a1a", rough=0.6), parent=s, rot=(math.radians(90), 0, 0), seg=10)
    for i in range(3):
        sphere("Knopf", 0.05, (0, -0.45, 1.25 + i * 0.18), M_K, parent=s, seg=10)
    rbox("Hut", (0.44, 0.44, 0.38), (0, 0, 2.52), _m("Hut_schwarz", "#151515", rough=0.5), bevel=0.04, parent=s)
    cyl("Krempe", 0.36, 0.36, 0.05, (0, 0, 2.34), _m("Hut_schwarz", "#151515", rough=0.5), parent=s, seg=20)
    schal = empty("Schneemann_Schal", (0, 0, 0), s)
    rbox("Schal", (0.78, 0.78, 0.18), (0, 0, 1.8), _m("Schal_rot", "#c8202c", rough=0.9, sheen=0.4), bevel=0.08, parent=schal)
    rbox("Schalende", (0.18, 0.08, 0.6), (0.2, -0.38, 1.5), _m("Schal_rot", "#c8202c", rough=0.9, sheen=0.4), bevel=0.03, parent=schal)
    for ax in (-1, 1):
        tube("Arm", [(ax * 0.4, 0, 1.45), (ax * 0.8, 0, 1.7), (ax * 1.0, -0.05, 1.95)], 0.025, _m("Zweig", "#4a3426", rough=0.8), parent=s)
    return s, schal


def geschenk(loc):
    g = empty("Geschenk_Mia", loc)
    rbox("Box", (0.5, 0.5, 0.42), (0, 0, 0.21), _m("Geschenk_blau", "#2f6fd6", rough=0.35, coat=0.4), bevel=0.02, parent=g)
    for rot in (0, math.pi / 2):
        box("Band", (0.52, 0.08, 0.44), (0, 0, 0.21), _m("Band_gold", "#e3b341", rough=0.3, metal=0.6), parent=g, rot=(0, 0, rot))
    sphere("Schleife", 0.11, (0, 0, 0.46), _m("Band_gold", "#e3b341", rough=0.3, metal=0.6), parent=g, scale=(1.4, 0.6, 0.7))
    return g


class Schneefall:
    """Deterministic snowfall: many small flakes in one mesh, positions computed per frame (no simulation),
    so every render job can start at any frame and the result is identical."""

    def __init__(self, zentrum=(5.0, 2.0), groesse=(70.0, 46.0, 14.0), n=7000, seed=3):
        rng = np.random.default_rng(seed)
        self.n = n
        self.p0 = np.c_[rng.uniform(-groesse[0] / 2, groesse[0] / 2, n) + zentrum[0],
                        rng.uniform(-groesse[1] / 2, groesse[1] / 2, n) + zentrum[1], rng.uniform(0, groesse[2], n)]
        self.h = groesse[2]
        self.v = rng.uniform(0.55, 0.95, n)          # fall speed m/s
        self.w = rng.uniform(0.3, 0.9, n)            # sway frequency
        self.ph = rng.uniform(0, math.tau, n)
        self.s = rng.uniform(0.012, 0.03, n)         # flake radius
        tet = np.array([(1, 1, 1), (-1, -1, 1), (-1, 1, -1), (1, -1, -1)], dtype=np.float32) / math.sqrt(3)
        self.tet = tet
        verts = np.zeros((n * 4, 3), dtype=np.float32)
        faces = [(i * 4 + a, i * 4 + b, i * 4 + c) for i in range(n) for a, b, c in ((0, 1, 2), (0, 3, 1), (0, 2, 3), (1, 3, 2))]
        me = bpy.data.meshes.new("Schneefall")
        me.from_pydata(verts.tolist(), [], faces)
        me.materials.append(_m("Flocke", "#ffffff", rough=0.4, emit="#ffffff", emit_str=0.6))
        self.ob = link(bpy.data.objects.new("Schneefall", me))
        self.ob.visible_shadow = False
        self.me = me

    def setze(self, t, kamera=None):
        z = (self.p0[:, 2] - self.v * t) % self.h
        x = self.p0[:, 0] + 0.25 * np.sin(self.w * t + self.ph)
        y = self.p0[:, 1] + 0.2 * np.cos(self.w * 0.8 * t + self.ph)
        if kamera is not None:   # run 10 QC: flakes right in front of the lens rendered as huge white blurred wedges
            nah = (x - kamera[0]) ** 2 + (y - kamera[1]) ** 2 + (z - kamera[2]) ** 2 < 2.5 ** 2
            z = np.where(nah, -50.0, z)
        c = np.c_[x, y, z].astype(np.float32)
        v = (c[:, None, :] + self.tet[None, :, :] * self.s[:, None, None]).reshape(-1, 3)
        self.me.vertices.foreach_set("co", v.ravel())
        self.me.update()


def baue_strasse(saison="winter", weihnachten=True, rnd_seed=11, schneefall=True):
    """Builds Maple Street with all shared objects and applies the seasonal layer. Returns a dict with marks."""
    rnd = random.Random(rnd_seed)
    winter = saison == "winter"
    S = {"saison": saison}
    # ---- ground
    M_ASPH = _m("Asphalt_nass" if winter else "Asphalt", "#2b2d30" if winter else "#4a4c50", rough=0.32 if winter else 0.8,
                slot="weg", scale=0.25, tint=0.25, nstr=0.6)
    plane("Strasse", 200, 6.8, (0, 0.4, 0.0), M_ASPH)
    for x in range(-60, 61, 6):
        box("Mittellinie", (3.0, 0.14, 0.01), (x, 0.4, 0.006), _m("Markierung", "#e9e2c9", rough=0.6))
    M_BORD = _m("Bordstein", "#9a958c", rough=0.7)
    for y in (3.9, -3.1):
        box("Bordstein", (200, 0.3, 0.18), (0, y, 0.09), M_BORD)
    M_GEH = _schnee() if winter else _m("Gehweg", "#b9b2a6", rough=0.8, slot="weg", scale=0.4, tint=0.8, nstr=0.8)
    plane("Gehweg_nord", 200, 3.0, (0, 5.5, 0.17), M_GEH, sub=8)
    plane("Gehweg_sued", 200, 3.0, (0, -4.6, 0.17), M_GEH, sub=8)
    if winter:   # slush strips at the curbs, footprints toward the park
        for y in (3.55, -2.75):
            rbox("Matsch", (200, 0.5, 0.06), (0, y, 0.02), _m("Matsch", "#c9ced4", rough=0.5), bevel=0.02, subsurf=0)
        _fussspuren([(-3.2, 7.4), (-2.6, 5.4), (15.5, 5.2), (21.0, 7.0), (27.4, 8.7)])
    gras = _schnee() if winter else _m(f"Rasen_{saison}", {"spring": "#7cc84f", "summer": "#4f9a32", "autumn": "#8a8a3a"}[saison],
                                       rough=0.9, slot="boden", scale=0.5, tint=0.9, nstr=0.6)
    plane("Vorgaerten", 200, 7.0, (0, 10.5, 0.15), gras, sub=8)
    plane("Hinterland_nord", 260, 120, (0, 74, 0.1), gras)
    plane("Vorgaerten_sued", 200, 10.0, (0, -11.2, 0.15), gras, sub=8)
    plane("Hinterland_sued", 260, 120, (0, -76, 0.1), gras)
    # ---- north row: shops, Nex's house, neighbour
    _laden(-28, 13.0, 9.0, "#d9c3a3", "NEXTON BAKERY", [(-1.2, 0.9, "#c8202c"), (-0.4, 0.9, "#2f9e5b"), (0.4, 1.4, "#e3b341")], rnd)
    _laden(-17.6, 13.0, 9.0, "#9fb7c9", "TOY CORNER", [(-1.4, 0.9, "#2f6fd6"), (-0.6, 1.3, "#c8202c"), (0.3, 0.9, "#8e44ad")], rnd)
    nex_haus = _haus(-4.0, 13.0, 9.0, 9.0, 6.2, "#b9c6d3", "#5a4a42", "#2f4f6f", rnd, name="Haus_Nex", schnee=winter, deko=winter and weihnachten)
    _haus(8.0, 13.5, 9.5, 9.0, 6.0, "#efe1c4", "#6b3b33", "#8a2b2b", rnd, name="Haus_Nachbar", schnee=winter, deko=winter and weihnachten)
    # ---- south row (background for reverse shots)
    for i, (x, f, d, t_) in enumerate([(-22, "#d6c9b8", "#4f4440", "#3d5a40"), (-8, "#c9d6c4", "#5b3d36", "#5a3d6b"),
                                       (6, "#e6cfc0", "#3f4650", "#2f4f6f"), (20, "#cfd8e3", "#5a4a42", "#8a2b2b")]):
        _haus(x, -16.5, 9.0, 8.5, 6.0, f, d, t_, rnd, nord=False, name=f"Haus_sued{i}", schnee=winter, deko=winter and weihnachten)
    # ---- fences, mailboxes, yard trees
    _zaun(-9.0, -5.6, 7.3, winter); _zaun(-2.4, 1.2, 7.3, winter)
    _zaun(3.4, 6.8, 7.4, winter); _zaun(9.2, 12.8, 7.4, winter)
    mb = empty("Briefkasten", (-6.2, 7.0, 0))
    cyl("Pfosten", 0.05, 0.05, 1.1, (0, 0, 0.55), _m("Holz_dunkel", "#5a4030", rough=0.7), parent=mb, seg=8)
    rbox("Kasten", (0.3, 0.5, 0.32), (0, 0, 1.2), _m("Briefkasten_rot", "#b8282d", rough=0.4, coat=0.5), bevel=0.06, parent=mb)
    _tanne((-8.2, 10.5, 0.15), 4.2, lichter=winter and weihnachten, schnee=winter)
    _baum_kahl((10.5, 10.2, 0.15), 5.5, rnd, schnee=winter)
    _baum_kahl((-12.5, 9.8, 0.15), 5.0, rnd, schnee=winter)
    for x in (-24, -10, 4, 18):
        _laterne((x, 4.35, 0.17))
        _laterne((x + 7, -3.6, 0.17), licht=x in (-10, 4))
    if winter and weihnachten:   # garland across the street
        for gx in (-10.0, 4.0):
            pts = [(gx + 7.0 * f, 4.35 - 7.95 * f, 4.6 - 0.9 * math.sin(math.pi * f)) for f in (0, 0.2, 0.4, 0.6, 0.8, 1.0)]
            _lichterkette(f"Girlande{gx}", pts, 34, ["#ffd27a", "#ff5a4e", "#5ad1ff"], staerke=7.0, r=0.055)
    _auto((-14.0, 2.8, 0.0), 0.0, "#c0392b", schnee=winter)
    _auto((14.5, -1.9, 0.0), math.pi, "#2c3e50", schnee=winter)
    # ---- Maple Park (east end)
    M_WEG = _m("Parkweg_winter" if winter else "Parkweg", "#dfe5ec" if winter else "#c8b89a", rough=0.7)
    plane("Parkweg", 3.0, 14.0, (22.0, 13.0, 0.18), M_WEG, rot=(0, 0, math.radians(-12)))
    plane("Parkweg2", 22.0, 2.6, (30.0, 10.5, 0.18), M_WEG)
    sm, sm_schal = schneemann((28.4, 9.6, 0.15))
    if not winter:
        sm.hide_render = True
        for c in sm.children_recursive:
            c.hide_render = True
    S["schneemann"], S["schneemann_schal"] = sm, sm_schal
    g = geschenk((28.3, 9.15, 0.15)); S["geschenk"] = g
    _tanne((34.0, 13.5, 0.15), 7.0, lichter=winter and weihnachten, schnee=winter)
    if winter and weihnachten:
        sphere("Stern", 0.32, (34.0, 13.5, 7.85), _m("Stern_gold", "#ffd76a", rough=0.2, emit="#ffcf5a", emit_str=10.0), scale=(1, 0.4, 1))
    for (x, y, h) in [(19.0, 15.0, 5.5), (24.5, 17.5, 6.2), (31.0, 17.0, 5.8), (37.5, 9.5, 6.0), (21.5, 9.5, 4.8)]:
        _baum_kahl((x, y, 0.15), h, rnd, schnee=winter)
    for (x, y) in [(17.5, 12.0), (38.0, 15.0), (26.0, 19.0)]:
        _tanne((x, y, 0.15), rnd.uniform(3.4, 4.8), lichter=False, schnee=winter)
    for (x, y, r) in [(24.0, 12.6, 0.2), (32.0, 8.0, math.pi)]:
        bk = empty("Parkbank", (x, y, 0.15)); bk.rotation_euler = (0, 0, r)
        for i in range(4):
            rbox("Latte", (1.9, 0.12, 0.05), (0, -0.2 + i * 0.14, 0.48), _m("Bankholz", "#8a5a34", rough=0.6, slot="holz", scale=0.9), bevel=0.015, parent=bk, subsurf=0)
        for sx in (-0.8, 0.8):
            rbox("Fuss", (0.07, 0.6, 0.48), (sx, 0.05, 0.24), _m("Metall_gruen", "#1d3b2c", rough=0.35, metal=0.8), bevel=0.02, parent=bk, subsurf=0)
        if winter:
            s_ = rbox("Bankschnee", (1.9, 0.5, 0.08), (0, 0.0, 0.55), _schnee(), bevel=0.03, parent=bk); s_["saison"] = "winter"
    # ---- seasonal layer on shared objects
    for ob in list(bpy.data.objects):
        if ob.get("saison_laub"):
            if winter:
                ob.hide_render = True
            else:
                c = {"spring": "#9fd36b", "summer": "#3f8f2a", "autumn": "#d9731f"}[saison]
                ob.data.materials.clear(); ob.data.materials.append(_m(f"Laub_{saison}", c, rough=0.65))
    # ---- light: winter late afternoon, low warm sun + cool sky; lights on
    if winter:
        # reference look: bright, sunny, saturated (not a grey evening)
        himmel(sonne_elev=34, sonne_rot=-48, staerke=0.30)
        sonne(energy=3.6, elev=34, rot=-48, color=(1.0, 0.93, 0.82), angle=2.5)
        flaechenlicht("Himmelsfuell", 320, 30, (5, -18, 22), (math.radians(40), 0, 0), color=(0.80, 0.88, 1.0))
    else:
        el = {"spring": 38, "summer": 55, "autumn": 18}[saison]
        himmel(sonne_elev=el, sonne_rot=-40, staerke=0.3)
        sonne(energy=4.6 if saison != "autumn" else 3.2, elev=el, rot=-40)
    if winter and schneefall:
        S["schneefall"] = Schneefall()
    S["marks"] = {"A": (-4.0, 5.6), "B": (26.0, 7.0)}
    S["exposure"] = 0.05 if winter else 0.15
    return S
