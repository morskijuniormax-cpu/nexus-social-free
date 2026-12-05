"""NEXUS Hybrid: Welten (Schulhof, Klassenzimmer, Park) im Look-Dev-Stil.

Jede Welt liefert Standplätze für die Besetzung, Kameraeinstellungen und den Boden (Schattenfänger im
Figuren-Durchgang). Regel für Hybrid: zwischen Kamera und Figuren steht kein Weltobjekt außer dem Boden,
damit die Figurenebene ohne Verdeckung über den Hintergrund gelegt werden kann.
"""
import bpy, math, random
from mathutils import Vector
from hy_basis import (mat, mat_random_color, mat_flecken, hexrgb, link, empty, rbox, box, sphere, ico, cyl, tube,
                      plane, text, himmel, wolken, sonne, flaechenlicht, warn)


# ---------------------------------------------------------------- Standplätze + Kameras
def standplaetze(cast, mitte, radius=1.7, spanne=(160, 20)):
    """Figuren im Bühnen-Halbkreis HINTER der Mitte (zur Kamera -Y hin offen): Blick halb zur Mitte, halb zur Kamera,
    so sehen sich die Figuren an und bleiben trotzdem von vorn sichtbar."""
    n = len(cast)
    a0, a1 = spanne
    marks = {}
    for i, k in enumerate(cast):
        a = math.radians(a0 + (a1 - a0) * (i / max(1, n - 1)) if n > 1 else 270)
        x, y = mitte[0] + radius * math.cos(a), mitte[1] + radius * math.sin(a)
        zur_mitte = Vector((mitte[0] - x, mitte[1] - y)).normalized()
        d = (zur_mitte * 0.5 + Vector((0, -1)) * 0.5).normalized()
        yaw = math.atan2(d.x, -d.y)
        marks[k] = (x, y, yaw)
    return marks


def blickrichtung(yaw):
    return Vector((math.sin(yaw), -math.cos(yaw)))


def einstellungen(marks, mitte, kopf_z, paare, totale_lens=26, totale_abstand=7.2, innen=False):
    S = {}
    cx, cy = mitte
    S["totale"] = ((cx + 0.9, cy - totale_abstand, 1.75), (cx, cy + 1.2, 1.15), totale_lens, 8.0, (cx, cy, 1.0))
    S["gruppe"] = ((cx - 0.4, cy - 4.4, 1.55), (cx, cy, 1.25), 32, 4.5, (cx, cy - 0.6, 1.2))
    S["untersicht"] = ((cx + 0.35, cy - 3.5, 0.32), (cx, cy + 0.2, 1.95), 18, 8.0, (cx, cy - 0.5, 1.2))
    for k, (x, y, yaw) in marks.items():
        f = blickrichtung(yaw)
        perp = Vector((-f.y, f.x))
        kz = kopf_z.get(k, 1.6)
        side = 1 if x < cx else -1
        cam = Vector((x, y)) + f * 3.0 + perp * 0.2 * side
        S[f"halbnah_{k}"] = ((cam.x, cam.y, kz - 0.05), (x, y, kz - 0.25), 65, 2.8, (x + f.x * 0.25, y + f.y * 0.25, kz))
    for a, b in paare:
        if a not in marks or b not in marks:
            continue
        (xa, ya, wa), (xb, yb, wb) = marks[a], marks[b]
        m = Vector(((xa + xb) / 2, (ya + yb) / 2))
        f = (blickrichtung(wa) + blickrichtung(wb)).normalized()
        cam = m + f * 3.3
        kz = (kopf_z.get(a, 1.6) + kopf_z.get(b, 1.6)) / 2
        S[f"zweier_{a}_{b}"] = ((cam.x, cam.y, kz - 0.15), (m.x, m.y, kz - 0.35), 35, 4.0, (m.x, m.y, kz))
    return S


# ---------------------------------------------------------------- Bausteine
def baum(loc, h, r, seed, M_BARK, M_LEAF):
    rnd = random.Random(seed)
    t = empty("Baum", loc)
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


def bank(loc, rotz, M_WOOD, M_METAL):
    bk = empty("Bank", loc); bk.rotation_euler = (0, 0, rotz)
    for i in range(4):
        rbox("Latte", (1.9, 0.12, 0.05), (0, -0.2 + i * 0.14, 0.48), M_WOOD, bevel=0.015, parent=bk, subsurf=0)
    for i in range(3):
        rbox("Lehne", (1.9, 0.05, 0.11), (0, 0.33, 0.68 + i * 0.15), M_WOOD, bevel=0.015, parent=bk, subsurf=0, rot=(0.18, 0, 0))
    for sx in (-0.8, 0.8):
        rbox("Fuss", (0.07, 0.6, 0.48), (sx, 0.05, 0.24), M_METAL, bevel=0.02, parent=bk, subsurf=0)
    return bk


def busch(loc, s, M_BUSH, tex):
    b = ico("Busch", 1.0, loc, M_BUSH, scale=(0.95 * s, 0.85 * s, 0.7 * s), sub=4)
    dm = b.modifiers.new("buschig", "DISPLACE"); dm.texture = tex; dm.strength = 0.25 * s
    return b


def fensterreihe(parent, x0, x1, z, y, n, w, h, M_FRAME, M_GLASS, M_WARM, rnd, sims=True):
    for i in range(n):
        x = x0 + (i + 0.5) * (x1 - x0) / n
        box("Rahmen", (w + 0.16, 0.14, h + 0.16), (x, y - 0.02, z), M_FRAME, parent=parent, bevel=0.02)
        box("Glas", (w, 0.14, h), (x, y - 0.05, z), M_WARM if rnd.random() < 0.18 else M_GLASS, parent=parent)
        box("Sprosse", (0.06, 0.16, h), (x, y - 0.06, z), M_FRAME, parent=parent)
        if sims:
            box("Sims", (w + 0.35, 0.3, 0.08), (x, y - 0.12, z - h / 2 - 0.1), M_FRAME, parent=parent, bevel=0.02)


# ================================================================== SCHULHOF
def schulhof(cast, kopf_z, rnd_seed=5):
    rnd = random.Random(rnd_seed)
    M_PAVE = mat("Pflaster", "#b6aea2", rough=0.8, slot="weg", scale=0.32, tint=1.0, nstr=1.0)
    M_LINE = mat("Linie", "#f4f1e8", rough=0.6)
    M_PLASTER = mat("Schulputz", "#efd7a3", rough=0.85, slot="putz", scale=0.45)
    M_PLASTER2 = mat("Schulputz2", "#d9e6ef", rough=0.85, slot="putz", scale=0.45)
    M_BASE = mat("Sockel", "#8f8a82", rough=0.7, slot="fels", scale=0.6, nstr=0.6)
    M_FRAME = mat("Rahmen", "#f6f3ec", rough=0.5)
    M_GLASS = mat("Glas", "#26476b", rough=0.06, coat=1.0)
    M_WARM = mat("Fenster_Licht", "#ffe1a8", rough=0.3, emit="#ffd28a", emit_str=1.2)
    M_ROOF = mat("Dachrand", "#6d6a66", rough=0.6)
    M_BARK = mat("Rinde", "#5b3f2a", rough=0.85, slot="rinde", scale=0.8, tint=1.0, nstr=1.0)
    M_LEAF = mat_random_color("Laub", "#3f8f2a", "#8cc63f", rough=0.6)
    M_BUSH = mat_random_color("Busch", "#2f6e22", "#5fa832", rough=0.65)
    M_WOOD = mat("Holz", "#8a5a34", rough=0.6, slot="holz", scale=0.9, tint=1.0, nstr=0.8)
    M_METAL = mat("Metall_gruen", "#1d3b2c", rough=0.35, metal=0.8)
    M_RED = mat("Rot", "#d9482b", rough=0.5)
    M_ORANGE = mat("Orange", "#f2852b", rough=0.45)
    M_SIGN = mat("Schild", "#1f5fa8", rough=0.4)
    M_WHITE = mat("Weiss", "#f6f4ef", rough=0.45)
    M_GRASS = mat_flecken("Rasenbeet", "#3a6b22", "#62a032", "#4b8227")

    boden = plane("Boden", 140, 140, (0, 0, 0), M_PAVE, sub=1)
    # Spielfeldlinien (Basketball) rechts
    for (sx, sy, x, y) in [(0.08, 9, 5.5, 4.5), (0.08, 9, 12.5, 4.5), (7.0, 0.08, 9, 0.0), (7.0, 0.08, 9, 9.0)]:
        box("Linie", (sx, sy, 0.004), (x, y, 0.003), M_LINE)
    korb = empty("Korb", (9, 8.3, 0))
    cyl("Mast", 0.08, 0.08, 3.4, (0, 0.4, 1.7), M_METAL, parent=korb, seg=16)
    box("Brett", (1.8, 0.06, 1.05), (0, 0.0, 3.3), M_WHITE, parent=korb, bevel=0.02)
    box("Brettrand", (0.6, 0.07, 0.45), (0, -0.01, 3.1), M_RED, parent=korb)
    cyl("Ringrohr", 0.24, 0.24, 0.03, (0, -0.3, 3.0), M_ORANGE, parent=korb, seg=24)
    # Schulgebäude (3 Etagen) hinter dem Hof
    sch = empty("Schule", (0, 13.5, 0))
    W, D, H = 36.0, 10.0, 11.0
    box("Fassade", (W, D, H), (0, D / 2, H / 2), M_PLASTER, parent=sch)
    box("Sockel", (W + 0.1, D + 0.1, 0.9), (0, D / 2, 0.45), M_BASE, parent=sch)
    box("Dachrand", (W + 0.4, D + 0.4, 0.5), (0, D / 2, H + 0.25), M_ROOF, parent=sch)
    for fz, z in enumerate([2.4, 5.9, 9.2]):
        fensterreihe(sch, -W / 2 + 0.6, -3.0, z, 0.0, 8, 1.55, 1.8, M_FRAME, M_GLASS, M_WARM, rnd)
        fensterreihe(sch, 3.0, W / 2 - 0.6, z, 0.0, 8, 1.55, 1.8, M_FRAME, M_GLASS, M_WARM, rnd)
        if fz > 0:
            fensterreihe(sch, -2.6, 2.6, z, 0.0, 2, 1.55, 1.8, M_FRAME, M_GLASS, M_WARM, rnd)
    # Eingang mit Vordach, Glastür, Stufen, Schild
    box("Vordach", (6.5, 2.6, 0.25), (0, -1.2, 3.6), M_ROOF, parent=sch, bevel=0.03)
    for sx in (-2.9, 2.9):
        cyl("Stuetze", 0.12, 0.12, 3.5, (sx, -2.3, 1.75), M_METAL, parent=sch, seg=16)
    box("Tuerrahmen", (3.4, 0.2, 2.9), (0, -0.05, 1.45), M_FRAME, parent=sch)
    box("Tuerglas", (3.1, 0.2, 2.65), (0, -0.08, 1.4), M_GLASS, parent=sch)
    box("Tuersprosse", (0.07, 0.22, 2.65), (0, -0.1, 1.4), M_FRAME, parent=sch)
    for i in range(3):
        box("Stufe", (6.0 - i * 0.3, 0.45, 0.16), (0, -0.4 - (2 - i) * 0.45, 0.08 + i * 0.16), M_BASE, parent=sch)
    box("Schildtafel", (6.2, 0.12, 0.8), (0, -0.12, 4.35), M_SIGN, parent=sch, bevel=0.03)
    text("Schriftzug", "GESAMTSCHULE NEXUS", (0, -0.2, 4.35), 0.42, M_WHITE, parent=sch)
    # Seitenflügel links (andere Farbe)
    fl = empty("Fluegel", (-22, 2, 0)); fl.rotation_euler = (0, 0, math.radians(90))
    box("Fluegelfassade", (22, 9, 8.0), (0, 4.5, 4.0), M_PLASTER2, parent=fl)
    box("Fluegeldach", (22.4, 9.4, 0.45), (0, 4.5, 8.2), M_ROOF, parent=fl)
    for z in (2.4, 5.7):
        fensterreihe(fl, -10.5, 10.5, z, 0.0, 9, 1.4, 1.6, M_FRAME, M_GLASS, M_WARM, rnd)
    # Beete, Hecken, Bäume, Bänke, Fahrradständer, Mülleimer
    btex = bpy.data.textures.new("busch", "CLOUDS"); btex.noise_scale = 0.3
    for x0 in (-15, -7, 5, 13):
        box("Beet", (6.0, 1.6, 0.35), (x0 + 1.5, 10.6, 0.175), M_BASE, bevel=0.03)
        plane("Beeterde", 5.7, 1.3, (x0 + 1.5, 10.6, 0.36), M_GRASS)
        for k in range(4):
            busch((x0 + 0.2 + k * 0.9 + rnd.uniform(-0.2, 0.2), 10.6, 0.6), rnd.uniform(0.5, 0.7), M_BUSH, btex)
    for i, (p, h, r) in enumerate([((-8.5, 6.5, 0), 5.4, 2.7), ((8.0, 11.5, 0), 6.0, 3.0), ((-14, -3, 0), 5.8, 2.9),
                                    ((15, 1, 0), 5.2, 2.6), ((-4.5, 18, 0), 6.5, 3.2)]):
        cyl("Baumscheibe", 1.0, 1.0, 0.12, (p[0], p[1], 0.06), M_BASE, seg=24)
        baum(p, h, r, i, M_BARK, M_LEAF)
    bank((-5.2, 4.2, 0), math.radians(12), M_WOOD, M_METAL)
    bank((5.0, 5.4, 0), math.radians(-8), M_WOOD, M_METAL)
    st = empty("Fahrradstaender", (-11.5, 8.0, 0))
    for i in range(6):
        tube("Buegel", [(i * 0.7, 0, 0), (i * 0.7, 0, 0.75), (i * 0.7 + 0.45, 0, 0.75), (i * 0.7 + 0.45, 0, 0)], 0.03, M_METAL, parent=st)
    for i, c in enumerate(("#d63031", "#0984e3", "#00b894")):
        rad = empty("Fahrrad", (i * 1.4 + 0.2, -0.05, 0), st)
        for wx in (-0.5, 0.5):
            cyl("Rad", 0.33, 0.33, 0.04, (wx, 0, 0.33), mat("Reifen", "#1b1b1b", rough=0.7), parent=rad, rot=(math.radians(90), 0, 0), seg=24)
        tube("Rahmen", [(-0.5, 0, 0.33), (0, 0, 0.75), (0.5, 0, 0.33)], 0.03, mat("Rad_" + c, c, rough=0.35, coat=0.5), parent=rad)
    for p in [(-3.0, 7.8), (6.8, 8.6)]:
        cyl("Muelleimer", 0.32, 0.28, 0.85, (p[0], p[1], 0.43), M_SIGN, seg=20, bevel=0.02)
    # Zaun rechts
    for i in range(14):
        cyl("Zaunpfosten", 0.04, 0.04, 1.6, (17.5, -8 + i * 1.6, 0.8), M_METAL, seg=8)
    box("Zaunlatte", (0.04, 22.4, 0.05), (17.5, 2.4, 1.5), M_METAL)
    box("Zaunlatte2", (0.04, 22.4, 0.05), (17.5, 2.4, 0.3), M_METAL)
    himmel(sonne_elev=40, sonne_rot=-38)
    wolken(rnd)
    s = sonne(energy=5.2, elev=40, rot=-38)
    flaechenlicht("Fuell", 220, 6, (-3, -7, 3.5), (math.radians(70), 0, math.radians(-25)), color=(0.75, 0.85, 1.0))
    mitte = (0.3, 1.2)
    marks = standplaetze(cast, mitte)
    paare = list(zip(cast, cast[1:]))
    return {"name": "schulhof", "marks": marks, "mitte": mitte, "boden": boden, "exposure": 0.15,
            "setups": einstellungen(marks, mitte, kopf_z, paare), "sonne": s, "innen": False}


# ================================================================== KLASSENZIMMER
def klassenzimmer(cast, kopf_z, rnd_seed=9):
    rnd = random.Random(rnd_seed)
    M_FLOOR = mat("Parkett", "#a8784c", rough=0.55, slot="holz", scale=0.5, tint=1.0, nstr=0.7)
    M_WALL = mat("Wand", "#f1ead9", rough=0.9, slot="putz", scale=0.5, tint=0.6)
    M_WAINS = mat("Wandsockel", "#8fc0c6", rough=0.7)
    M_CEIL = mat("Decke", "#f6f4ee", rough=0.95)
    M_FRAME = mat("Fensterrahmen", "#f6f3ec", rough=0.5)
    M_BOARD = mat("Tafel", "#24433a", rough=0.85, bump_noise=0.08)
    M_CHALK = mat("Kreide", "#f2f2ea", rough=0.9, emit="#ffffff", emit_str=0.05)
    M_WOOD = mat("Tischholz", "#c89a63", rough=0.5, slot="holz", scale=1.2, tint=0.8, nstr=0.5)
    M_METAL = mat("Stahl", "#3c4248", rough=0.35, metal=0.9)
    M_CHAIR = mat("Stuhlschale", "#2e86de", rough=0.45, coat=0.3)
    M_DOOR = mat("Tuer", "#8a5a34", rough=0.6, slot="holz", scale=0.9)
    M_PANEL = mat("Deckenlicht", "#fffaf0", rough=0.3, emit="#fff6e6", emit_str=4.0)
    M_LEAF = mat_random_color("Laub_innen", "#3f8f2a", "#8cc63f", rough=0.6)
    M_POT = mat("Topf", "#c0623d", rough=0.6)
    poster = [mat("Poster_" + c, c, rough=0.6) for c in ("#ff7675", "#74b9ff", "#ffeaa7", "#55efc4", "#a29bfe")]
    books = [mat("Buch_" + c, c, rough=0.6) for c in ("#d63031", "#0984e3", "#fdcb6e", "#00b894", "#6c5ce7", "#e17055")]

    X0, X1, Y0, Y1, H = -5.0, 5.0, -7.0, 4.5, 3.3
    boden = plane("Boden", X1 - X0, Y1 - Y0, ((X0 + X1) / 2, (Y0 + Y1) / 2, 0), M_FLOOR)
    plane("Decke", X1 - X0, Y1 - Y0, ((X0 + X1) / 2, (Y0 + Y1) / 2, H), M_CEIL, rot=(math.pi, 0, 0))
    box("Rueckwand", (X1 - X0, 0.2, H), (0, Y1 + 0.1, H / 2), M_WALL)
    box("Vorderwand", (X1 - X0, 0.2, H), (0, Y0 - 0.1, H / 2), M_WALL)
    box("Rechte_Wand", (0.2, Y1 - Y0, H), (X1 + 0.1, (Y0 + Y1) / 2, H / 2), M_WALL)
    # Linke Wand mit drei Fensteröffnungen
    fen = [(-4.6, -2.6), (-1.5, 0.5), (1.6, 3.6)]   # y-Bereiche
    zb, zt = 0.95, 2.6
    ys = [Y0] + [v for f in fen for v in f] + [Y1]
    for i in range(0, len(ys), 2):
        a, b2 = ys[i], ys[i + 1]
        if b2 > a:
            box("Wand_links", (0.2, b2 - a, H), (X0 - 0.1, (a + b2) / 2, H / 2), M_WALL)
    for a, b2 in fen:
        box("Bruestung", (0.2, b2 - a, zb), (X0 - 0.1, (a + b2) / 2, zb / 2), M_WALL)
        box("Sturz", (0.2, b2 - a, H - zt), (X0 - 0.1, (a + b2) / 2, (zt + H) / 2), M_WALL)
        box("Fensterbank", (0.38, b2 - a + 0.1, 0.06), (X0 + 0.08, (a + b2) / 2, zb), M_FRAME, bevel=0.01)
        for yy in (a, b2, (a + b2) / 2):
            box("Fensterpfosten", (0.12, 0.08, zt - zb), (X0 - 0.05, yy, (zb + zt) / 2), M_FRAME)
        box("Kaempfer", (0.12, b2 - a, 0.08), (X0 - 0.05, (a + b2) / 2, zb + (zt - zb) * 0.72), M_FRAME)
    # Baumkronen vor den Fenstern (draußen)
    for i, yy in enumerate((-3.5, 2.6)):
        ico("Baum_draussen", 1.0, (X0 - 4.5, yy, 3.0), M_LEAF, scale=(2.4, 2.4, 2.1), sub=4)
    # Wandsockel (zweifarbige Wand)
    box("Sockel_hinten", (X1 - X0, 0.04, 1.0), (0, Y1 - 0.02, 0.5), M_WAINS)
    box("Sockel_rechts", (0.04, Y1 - Y0, 1.0), (X1 - 0.02, (Y0 + Y1) / 2, 0.5), M_WAINS)
    # Tafel mit Kreideschrift
    box("Tafelrahmen", (5.4, 0.08, 1.55), (-0.4, Y1 - 0.06, 1.75), M_WOOD, bevel=0.02)
    box("Tafel", (5.2, 0.1, 1.38), (-0.4, Y1 - 0.08, 1.75), M_BOARD)
    box("Kreideablage", (5.2, 0.16, 0.05), (-0.4, Y1 - 0.14, 1.02), M_WOOD)
    text("Kreide1", "Klausur Mathe: Freitag!", (-0.6, Y1 - 0.14, 2.1), 0.26, M_CHALK, extrude=0.002)
    text("Kreide2", "a² + b² = c²", (-0.9, Y1 - 0.14, 1.55), 0.24, M_CHALK, extrude=0.002)
    cyl("Uhr", 0.25, 0.25, 0.05, (3.4, Y1 - 0.04, 2.55), mat("Uhr", "#f6f4ee", rough=0.3), rot=(math.radians(90), 0, 0), seg=32)
    box("Zeiger1", (0.02, 0.02, 0.16), (3.4, Y1 - 0.08, 2.61), M_METAL)
    box("Zeiger2", (0.12, 0.02, 0.02), (3.46, Y1 - 0.08, 2.55), M_METAL)
    # Schülertische (hinter den Figuren) + Stühle
    for row, yy in enumerate((1.75, 3.05)):
        for xx in (-3.0, -0.3, 2.4):
            t = empty("Tisch", (xx, yy, 0))
            box("Platte", (1.5, 0.65, 0.05), (0, 0, 0.74), M_WOOD, parent=t, bevel=0.01)
            for lx in (-0.68, 0.68):
                for ly in (-0.27, 0.27):
                    cyl("Bein", 0.025, 0.025, 0.72, (lx, ly, 0.36), M_METAL, parent=t, seg=10)
            for k, sx in enumerate((-0.38, 0.38)):
                s = empty("Stuhl", (sx, -0.55 if row == 0 else -0.55, 0), t)
                box("Sitz", (0.42, 0.4, 0.04), (0, 0, 0.45), M_CHAIR, parent=s, bevel=0.015)
                box("Lehne", (0.42, 0.04, 0.32), (0, -0.2, 0.68), M_CHAIR, parent=s, bevel=0.015)
                for lx in (-0.18, 0.18):
                    for ly in (-0.17, 0.17):
                        cyl("Stuhlbein", 0.015, 0.015, 0.45, (lx, ly, 0.22), M_METAL, parent=s, seg=8)
            # Hefte und Federmäppchen
            box("Heft", (0.3, 0.22, 0.012), (-0.35 + rnd.uniform(-0.05, 0.05), 0.05, 0.772), books[rnd.randrange(6)], parent=t)
            box("Etui", (0.2, 0.06, 0.05), (0.35, -0.05, 0.79), books[rnd.randrange(6)], parent=t, bevel=0.015)
    # Lehrertisch, Regal, Tür, Poster, Pflanze
    lt = empty("Lehrertisch", (3.6, 0.9, 0)); lt.rotation_euler = (0, 0, math.radians(-12))
    box("Platte", (1.8, 0.8, 0.06), (0, 0, 0.76), M_WOOD, parent=lt, bevel=0.01)
    box("Korpus", (0.5, 0.75, 0.72), (0.6, 0, 0.37), M_WOOD, parent=lt, bevel=0.01)
    box("Laptop", (0.38, 0.27, 0.02), (-0.3, 0, 0.8), M_METAL, parent=lt)
    rg = empty("Regal", (X1 - 0.25, -2.0, 0))
    box("Regalkorpus", (0.4, 2.2, 1.9), (0, 0, 0.95), M_WOOD, parent=rg, bevel=0.01)
    for zz in (0.45, 0.95, 1.45):
        x = -1.0
        while x < 0.95:
            w = rnd.uniform(0.05, 0.1)
            hgt = rnd.uniform(0.28, 0.4)
            box("Buch", (0.3, w, hgt), (-0.05, x + w / 2, zz + hgt / 2 - 0.2), books[rnd.randrange(6)], parent=rg)
            x += w + 0.01
    box("Tuer", (0.08, 1.0, 2.1), (X1 - 0.05, -5.0, 1.05), M_DOOR, bevel=0.01)
    cyl("Klinke", 0.03, 0.03, 0.15, (X1 - 0.12, -4.6, 1.05), M_METAL, rot=(0, math.radians(90), 0), seg=10)
    for i, (yy, zz, w, h) in enumerate([(-0.5, 1.9, 0.9, 1.2), (1.2, 2.0, 0.8, 0.6), (2.4, 1.85, 0.7, 1.0)]):
        box("Poster", (0.03, w, h), (X1 - 0.02, yy, zz), poster[i], bevel=0.005)
    box("Weltkarte", (2.0, 0.03, 1.1), (3.4, Y1 - 0.03, 1.5), mat("Karte", "#7fb8d8", rough=0.7))
    for k in range(5):
        ico("Kontinent", 0.2, (2.7 + k * 0.35, Y1 - 0.06, 1.4 + rnd.uniform(-0.25, 0.3)), mat("Land", "#8bc34a", rough=0.7),
            scale=(1.2, 0.1, 0.8), sub=2)
    cyl("Topf", 0.22, 0.17, 0.4, (X0 + 0.45, -0.9, 0.2), M_POT, seg=20)
    for k in range(5):
        ico("Blatt", 0.25, (X0 + 0.45 + rnd.uniform(-0.15, 0.15), -0.9 + rnd.uniform(-0.15, 0.15), 0.6 + k * 0.12), M_LEAF,
            scale=(1.0, 1.0, 0.7), sub=3)
    # Deckenleuchten (sichtbar) + Flächenlichter (Licht)
    for xx in (-2.6, 0.0, 2.6):
        for yy in (-2.5, 1.5):
            box("Leuchte", (1.3, 0.3, 0.06), (xx, yy, H - 0.04), M_PANEL)
            flaechenlicht("Deckenlicht", 120, 1.3, (xx, yy, H - 0.1), (0, 0, 0), color=(1.0, 0.96, 0.9), shape="RECTANGLE", size_y=0.3)
    himmel(sonne_elev=34, sonne_rot=-75, staerke=0.45)
    s = sonne(energy=6.0, elev=34, rot=-75)
    flaechenlicht("Fensterfuell", 300, 4, (X0 + 0.6, -0.5, 1.8), (0, math.radians(90), 0), color=(0.8, 0.88, 1.0))
    flaechenlicht("Kamerafuell", 120, 3, (0.5, -5.0, 2.4), (math.radians(65), 0, 0), color=(1.0, 0.95, 0.9))
    mitte = (0.0, -0.9)
    marks = standplaetze(cast, mitte, radius=1.5, spanne=(160, 20))
    paare = list(zip(cast, cast[1:]))
    S = einstellungen(marks, mitte, kopf_z, paare, totale_lens=22, totale_abstand=5.8)
    return {"name": "klassenzimmer", "marks": marks, "mitte": mitte, "boden": boden, "exposure": 0.55,
            "setups": S, "sonne": s, "innen": True}


WELTEN = {"schulhof": schulhof, "klassenzimmer": klassenzimmer}
