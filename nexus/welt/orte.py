"""Schauplätze aus Blöcken (wiederverwendbar, deterministisch per Seed). Jeder Ort liefert Geometrie, Himmel,
Licht, Bühnenpositionen für die Hauptfiguren und Nebenfiguren (Statisten)."""
from __future__ import annotations

import math
import random

import numpy as np
from PIL import Image, ImageDraw

from .figuren import _hex, zufallsfigur
from .render import Quads, rot_x, rot_y, rot_z

ORTE = ["stadt", "park", "hochhaus", "wohnzimmer", "kueche", "klassenzimmer", "nacht", "schulhof", "jugendzimmer"]
ALIAS = {"küche": "kueche", "strasse": "stadt", "straße": "stadt", "garten": "park", "schule": "schulhof",
         "pausenhof": "schulhof", "labor": "klassenzimmer", "city": "hochhaus", "zimmer": "jugendzimmer",
         "kinderzimmer": "jugendzimmer", "schlafzimmer": "jugendzimmer", "wohnung": "wohnzimmer"}


def norm_ort(o):
    o = str(o or "").lower().replace("ü", "ue").strip()
    o = ALIAS.get(o, o)
    return o if o in ORTE else None


def C(h):
    return np.array(_hex(h), float)


# ---------- Texturen ----------
def tex_fenstergitter(farbe="#dfe9f5", glas="#5aa0e6", nx=6, ny=12):
    im = Image.new("RGB", (nx * 16, ny * 16), _hex(farbe)); d = ImageDraw.Draw(im)
    for i in range(nx):
        for j in range(ny):
            d.rectangle([i * 16 + 3, j * 16 + 3, i * 16 + 12, j * 16 + 12], fill=_hex(glas))
            d.rectangle([i * 16 + 4, j * 16 + 4, i * 16 + 7, j * 16 + 6], fill=(200, 230, 255))
    return np.asarray(im)


def tex_karo(a="#f2f2f2", b="#2d2d2d", n=8):
    im = Image.new("RGB", (n * 8, n * 8), _hex(a)); d = ImageDraw.Draw(im)
    for i in range(n):
        for j in range(n):
            if (i + j) % 2:
                d.rectangle([i * 8, j * 8, i * 8 + 7, j * 8 + 7], fill=_hex(b))
    return np.asarray(im)


def tex_dielen(a="#c99a6a", b="#b5875a"):
    im = Image.new("RGB", (64, 64), _hex(a)); d = ImageDraw.Draw(im)
    for i in range(0, 64, 8):
        d.rectangle([0, i, 63, i + 3], fill=_hex(b))
    return np.asarray(im)


def tex_tafel():
    im = Image.new("RGB", (160, 80), (40, 90, 60)); d = ImageDraw.Draw(im)
    rnd = random.Random(3)
    for y in (14, 30, 46, 62):
        x = 10
        while x < 140:
            w = rnd.randint(8, 22)
            d.line([x, y, x + w, y], fill=(220, 230, 220), width=2)
            x += w + 5
    return np.asarray(im)


def tex_fenster():
    im = Image.new("RGB", (64, 64), (250, 250, 250)); d = ImageDraw.Draw(im)
    d.rectangle([4, 4, 59, 59], fill=(140, 200, 245)); d.line([32, 4, 32, 59], fill=(250, 250, 250), width=4)
    d.line([4, 32, 59, 32], fill=(250, 250, 250), width=4); d.rectangle([8, 8, 20, 14], fill=(210, 240, 255))
    return np.asarray(im)


def tex_buecher():
    im = Image.new("RGB", (64, 64), (120, 80, 50)); d = ImageDraw.Draw(im)
    rnd = random.Random(5)
    for row in (2, 22, 42):
        x = 2
        while x < 60:
            w = rnd.randint(3, 6)
            d.rectangle([x, row + rnd.randint(0, 4), x + w, row + 18], fill=tuple(rnd.randint(60, 240) for _ in range(3)))
            x += w + 1
    return np.asarray(im)


def tex_schild(text, bg="#1f4e9c", fg="#ffffff", w=256, h=64):
    from PIL import ImageFont
    im = Image.new("RGB", (w, h), _hex(bg)); d = ImageDraw.Draw(im)
    try:
        f = ImageFont.truetype("DejaVuSans-Bold.ttf", int(h * 0.62))
    except OSError:
        f = ImageFont.load_default(size=int(h * 0.62))
    tw = d.textlength(text, font=f)
    d.text(((w - tw) / 2, h * 0.14), text, fill=_hex(fg), font=f)
    return np.asarray(im)


def tex_poster(seed):
    rnd = random.Random(seed)
    im = Image.new("RGB", (48, 64), tuple(rnd.randint(40, 230) for _ in range(3))); d = ImageDraw.Draw(im)
    for _ in range(4):
        x, y, r = rnd.randint(4, 44), rnd.randint(4, 60), rnd.randint(4, 14)
        d.ellipse([x - r, y - r, x + r, y + r], fill=tuple(rnd.randint(60, 255) for _ in range(3)))
    d.rectangle([4, 50, 44, 58], fill=(255, 255, 255))
    return np.asarray(im)


def tex_bildschirm():
    im = Image.new("RGB", (64, 40), (30, 40, 70)); d = ImageDraw.Draw(im)
    d.rectangle([3, 3, 60, 10], fill=(90, 160, 250))
    for y in range(14, 36, 6):
        d.rectangle([3, y, 20 + (y * 7) % 35, y + 3], fill=(180, 220, 255))
    return np.asarray(im)


def wolke(seed, w=220):
    rnd = random.Random(seed)
    h = w // 2
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    for _ in range(9):
        r = rnd.randint(h // 5, h // 3)
        x = rnd.randint(r, w - r); y = rnd.randint(h // 2, h - r)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, 255))
    for _ in range(5):
        r = rnd.randint(h // 6, h // 4)
        x = rnd.randint(r, w - r); y = h - r // 2
        d.ellipse([x - r, y - r // 2, x + r, y + r // 2], fill=(222, 232, 245, 255))
    return np.asarray(im).astype(np.float32)


# ---------- Bausteine ----------
def baum(q, x, z, rnd, s=1.0):
    q.box([x, 1.2 * s, z], np.array([0.25, 1.2, 0.25]) * s, C("#7a4a2a"))
    g = [C("#4caf50"), C("#43a047"), C("#66bb6a")]
    q.box([x, 3.2 * s, z], np.array([1.3, 1.0, 1.3]) * s, g[0])
    q.box([x + 0.3 * s, 4.2 * s, z - 0.2 * s], np.array([0.9, 0.7, 0.9]) * s, g[1])
    q.box([x - 0.5 * s, 3.0 * s, z + 0.6 * s], np.array([0.7, 0.6, 0.7]) * s, g[2])


def haus(q, x, z, w, d, h, wand, dach, yaw=0.0, tex_fenster_id=-1):
    R = rot_y(yaw)
    c = np.array([x, h / 2, z])
    q.box(c, [w / 2, h / 2, d / 2], C(wand), R)
    # Satteldach: um 45° gedrehter Quader
    rd = w / 2 / math.sqrt(2) * 1.08
    q.box(np.array([x, h, z]), [rd, rd, d / 2 + 0.25], C(dach), R @ rot_z(math.pi / 4))
    # Tür und Fenster (Vorderseite +z)
    fr = lambda lx, ly, lz: np.array([x, 0, z]) + R @ np.array([lx, ly, lz])
    q.box(fr(0, 0.9, d / 2 + 0.02), [0.45, 0.9, 0.03], C("#e84393"), R)
    for lx in (-w / 3, w / 3):
        q.box(fr(lx, h * 0.62, d / 2 + 0.02), [0.45, 0.45, 0.03], C("#ffffff"), R, tex_front=tex_fenster_id)


def auto(q, x, z, farbe, yaw=0.0):
    R = rot_y(yaw)
    P = lambda a, b, c: np.array([x, 0, z]) + R @ np.array([a, b, c])
    q.box(P(0, 0.7, 0), [1.0, 0.35, 2.0], C(farbe), R)
    q.box(P(0, 1.3, -0.2), [0.9, 0.3, 1.1], C("#bfe6ff"), R)
    for a in (-0.95, 0.95):
        for b in (-1.3, 1.3):
            q.box(P(a, 0.35, b), [0.12, 0.35, 0.35], C("#222222"), R)


def boden(q, farbe, groesse=60, y=0.0, tex=-1):
    q.quad([-groesse, y, groesse], [2 * groesse, 0, 0], [0, 0, -2 * groesse], C(farbe), tex)


def innenraum(q, breite, tiefe, hoehe, wand, boden_tex, wand2=None):
    """Raum ohne Vorderwand und Decke; Flächen zeigen nach innen."""
    q.quad([-breite, 0, tiefe], [2 * breite, 0, 0], [0, 0, -2 * tiefe - 4], C("#ffffff"), boden_tex)
    q.quad([-breite, 0, -tiefe], [2 * breite, 0, 0], [0, hoehe, 0], C(wand))
    q.quad([breite, 0, -tiefe], [0, 0, 2 * tiefe + 4], [0, hoehe, 0], C(wand2 or wand))
    q.quad([-breite, 0, tiefe + 4], [0, 0, -2 * tiefe - 4], [0, hoehe, 0], C(wand2 or wand))
    q.box([0, 0.12, -tiefe + 0.05], [breite, 0.12, 0.06], C("#ffffff"))
    # Decke (zeigt nach unten; von oben gesehen unsichtbar, stört also die Vogelperspektive nicht)
    q.quad([-breite, hoehe, -tiefe], [2 * breite, 0, 0], [0, 0, 2 * tiefe + 4], C(wand2 or wand) * 0.92)


# ---------- Bühne (2 oder 3 Hauptfiguren) ----------
def plaetze(n: int, z0: float = 0.0) -> list[tuple]:
    """Standplätze (x, y, z, Blickrichtung) für n Hauptfiguren, einander zugewandt, zur Kamera geöffnet."""
    if n <= 1:
        return [(0.0, 0.0, z0, 0.0)]
    if n == 2:
        return [(-1.0, 0.0, z0, 0.45), (1.0, 0.0, z0, -0.45)]
    if n == 3:
        return [(-1.8, 0.0, z0 + 0.4, 0.6), (0.0, 0.0, z0 - 0.6, 0.0), (1.8, 0.0, z0 + 0.4, -0.6)]
    # 4+ Figuren: Halbkreis, zur Kamera geöffnet, jeder blickt zur Mitte
    out = []
    for i in range(n):
        u = i / (n - 1) * 2 - 1                      # -1 .. 1
        x = 2.5 * u
        z = z0 + 0.7 * abs(u) - 0.5
        out.append((x, 0.0, z, -0.7 * u))
    return out


# ---------- Atmosphäre je Stimmung der Geschichte ----------
def atmosphaere(d: dict, stimmung: str | None) -> dict:
    """lustig = hell und bunt, drama = Abendsonne, emotional = bedeckt und weich, spannung = Dämmerung/Nacht."""
    st = (stimmung or "").lower()
    L = d["licht"]
    if d["ort"] == "nacht" or not st or st == "lustig":
        if st == "lustig":
            L["amb"] = L.get("amb", 0.5) + 0.04
        return d
    if d["aussen"]:
        if st == "drama":
            d["himmel"] = ((70, 95, 175), (255, 172, 112))
            L.update(L=(0.85, 0.32, 0.4), amb=0.46, sonne=0.62, tint=(1.1, 0.95, 0.84), nebel=(30, 120, (250, 190, 150)))
        elif st == "emotional":
            d["himmel"] = ((150, 166, 188), (210, 216, 226))
            L.update(amb=0.6, sonne=0.22, himmel=0.16, tint=(0.94, 0.97, 1.04), nebel=(25, 100, (200, 208, 220)))
        elif st == "spannung":
            d["himmel"] = ((40, 40, 95), (190, 110, 120))
            L.update(L=(-0.5, 0.4, 0.5), amb=0.36, sonne=0.42, tint=(0.88, 0.86, 1.08), nebel=(25, 100, (110, 90, 130)))
            d["wolken"] = False
    else:
        if st == "drama":
            L.update(tint=(1.08, 0.97, 0.88), amb=L["amb"] - 0.04)
        elif st == "emotional":
            L.update(tint=(0.95, 0.98, 1.05), sonne=L["sonne"] * 0.7, amb=L["amb"] + 0.03)
        elif st == "spannung":
            L.update(tint=(0.82, 0.86, 1.08), amb=L["amb"] - 0.16, sonne=L["sonne"] * 0.8)
            d["himmel"] = tuple(tuple(int(c * 0.55) for c in h) for h in d["himmel"])
    d["stimmung"] = st
    return d


# ---------- Orte ----------
def baue(ort: str, seed: int, texturen: list) -> dict:
    rnd = random.Random(seed)
    q = Quads()
    T = {}
    def tex(name, arr):
        if name not in T:
            T[name] = len(texturen); texturen.append(arr)
        return T[name]
    licht = {"L": (0.45, 0.8, 0.55), "amb": 0.52, "himmel": 0.12, "sonne": 0.5, "nebel": (35, 120, (205, 225, 245))}
    himmel = ((90, 165, 245), (200, 228, 255))
    statisten, wolken, aussen = [], True, True
    buehne = {"robin": (-1.0, 0.0, 0.0, 0.45), "kiki": (1.0, 0.0, 0.0, -0.45)}  # x, y, z, Blickrichtung (yaw)
    if ort in ("stadt", "nacht"):
        fid = tex("fenster", tex_fenster())
        boden(q, "#6dc24a")
        q.box([0, 0.02, -7], [60, 0.02, 3.2], C("#4a4f57"))
        for x in range(-58, 60, 6):
            q.box([x, 0.05, -7], [1.4, 0.02, 0.12], C("#f5f5f5"))
        q.box([0, 0.1, -2.6], [60, 0.1, 1.3], C("#c9ccd1"))
        q.box([0, 0.1, -11.4], [60, 0.1, 1.3], C("#c9ccd1"))
        farben = ["#f6e7c1", "#bfe3ff", "#ffd1dc", "#d9f2c2", "#fff2a8", "#e8d5ff"]
        daecher = ["#c0392b", "#2c3e50", "#8e44ad", "#d35400", "#16a085"]
        for x in range(-30, 31, 9):
            haus(q, x + rnd.uniform(-1, 1), -17, rnd.uniform(5, 7), 5, rnd.uniform(4, 6), rnd.choice(farben), rnd.choice(daecher),
                 tex_fenster_id=fid)
        for x in (-16, -8, 8, 16):
            haus(q, x, 9, rnd.uniform(5, 7), 5, rnd.uniform(4, 5.5), rnd.choice(farben), rnd.choice(daecher), yaw=math.pi,
                 tex_fenster_id=fid)
        for x in range(-28, 29, 7):
            baum(q, x + 3.5, -13.4, rnd, 0.9)
        for x in range(-24, 25, 6):
            q.box([x, 2.2, -1.6], [0.08, 2.2, 0.08], C("#555555")); q.box([x, 4.4, -1.6], [0.3, 0.12, 0.3], C("#fff6c2"))
        for x in range(-20, 21, 1):
            q.box([x * 0.6 + 6, 0.45, 2.2], [0.06, 0.45, 0.04], C("#ffffff"))
        q.box([6, 0.7, 2.2], [12, 0.05, 0.03], C("#ffffff"))
        auto(q, -6, -6, "#e74c3c", math.pi / 2); auto(q, 9, -8.2, "#3498db", -math.pi / 2)
        for i in range(8):
            statisten.append({"weg": ((-25 + i * 6, -2.6), (25 + i * 6, -2.6)) if i % 2 else ((25 - i * 6, -11.4), (-25 - i * 6, -11.4)),
                              "art": "gehen", "speed": rnd.uniform(1.0, 1.6)})
        for x in (-6, 6.5):
            statisten.append({"spot": (x, 0, -4.2), "art": "nicken", "yaw": 0.0})
        if ort == "nacht":
            himmel = ((25, 20, 70), (120, 70, 150))
            licht.update(amb=0.32, himmel=0.1, sonne=0.35, L=(-0.3, 0.7, 0.6), tint=(0.85, 0.8, 1.1), nebel=(30, 110, (60, 50, 110)))
            for x in range(-24, 25, 3):
                q.box([x, 4.0, -4.0], [0.12, 0.12, 0.12], C(rnd.choice(["#ffeb3b", "#ff4081", "#40c4ff", "#69f0ae"])) * 1.6)
            wolken = False
    elif ort == "park":
        boden(q, "#79c94f")
        q.box([0, 0.02, -3], [40, 0.02, 1.1], C("#d8c39a"))
        for _ in range(26):
            x, z = rnd.uniform(-30, 30), rnd.uniform(-30, -6)
            baum(q, x, z, rnd, rnd.uniform(0.8, 1.3))
        for x in (-12, 12, -20):
            baum(q, x, rnd.uniform(5, 9), rnd, 1.0)
        # Spielplatz: Rutsche
        sx, sz = 7, -8
        for a in (-0.8, 0.8):
            for b in (-0.8, 0.8):
                q.box([sx + a, 1.5, sz + b], [0.1, 1.5, 0.1], C("#2980b9"))
        q.box([sx, 3.0, sz], [0.9, 0.1, 0.9], C("#e74c3c"))
        q.box([sx + 2.6, 1.6, sz], [2.2, 0.08, 0.5], C("#f1c40f"), rot_z(-0.6))
        # Teich, Bänke, Blumen
        q.box([-9, 0.03, -10], [4, 0.03, 2.5], C("#4fc3f7"))
        for x in (-4, 4):
            q.box([x, 0.5, -4.6], [1.2, 0.08, 0.35], C("#8d5a37")); q.box([x, 0.9, -4.9], [1.2, 0.3, 0.06], C("#8d5a37"))
        for _ in range(40):
            q.box([rnd.uniform(-15, 15), 0.12, rnd.uniform(-14, -5)], [0.12, 0.12, 0.12], C(rnd.choice(["#ff6b81", "#ffd32a", "#ffffff", "#a29bfe"])))
        for i in range(6):
            statisten.append({"weg": ((-20 + i * 5, -3), (20 + i * 5, -3)), "art": "gehen" if i % 3 else "rennen", "speed": rnd.uniform(1, 2.2)})
    elif ort == "hochhaus":
        gid = tex("gitter", tex_fenstergitter())
        boden(q, "#7fd35a")
        q.box([0, 0.06, -4], [16, 0.06, 6], C("#e9ecef"))
        q.box([0, 0.08, -4], [3, 0.08, 3], C("#ffffff"))
        for _ in range(14):
            x = rnd.uniform(-40, 40); z = rnd.uniform(-60, -18)
            h = rnd.uniform(18, 55); w = rnd.uniform(4, 8)
            q.box([x, h / 2, z], [w / 2, h / 2, w / 2], C("#ffffff"), tex_all=gid)
            q.box([x, h + 0.3, z], [w / 2 + 0.2, 0.3, w / 2 + 0.2], C("#c9a227"))
        for x in (-10, 10):
            q.box([x, 1.0, -9], [0.2, 1.0, 0.2], C("#7a4a2a")); q.box([x, 2.3, -9], [1.1, 0.5, 1.1], C("#3cb371"))
        q.box([0, 0.5, -10], [2.2, 0.5, 2.2], C("#b0bec5")); q.box([0, 0.55, -10], [1.9, 0.45, 1.9], C("#4fc3f7"))
        for i in range(8):
            statisten.append({"weg": ((-14, -8 + i * 0.7), (14, -8 + i * 0.7)), "art": "gehen", "speed": rnd.uniform(0.8, 1.5)})
        licht["nebel"] = (40, 160, (205, 225, 245))
    elif ort == "schulhof":
        gid = tex("gitter", tex_fenstergitter("#f4e3c3", "#5aa0e6", 10, 4))
        boden(q, "#7fc95a")
        q.box([0, 0.03, -3], [18, 0.03, 9], C("#b9bcc2"))                      # Asphalt
        for x in range(-12, 13, 4):
            q.box([x, 0.07, -3], [0.9, 0.02, 0.06], C("#f5f5f5"))              # Linien
        q.box([0, 4.5, -16], [16, 4.5, 3], C("#ffffff"), tex_all=gid)          # Schulgebäude
        q.box([0, 9.2, -16], [16.6, 0.3, 3.4], C("#c0392b"))
        q.box([0, 1.4, -12.9], [1.6, 1.4, 0.05], C("#5d4037"))                 # Eingang
        q.quad([-2.4, 3.2, -12.94], [4.8, 0, 0], [0, 1.2, 0], C("#ffffff"), tex("schild", tex_schild("SCHULE")))
        q.box([9, 1.8, -8], [0.12, 1.8, 0.12], C("#555555"))                   # Basketballkorb
        q.box([9, 3.7, -7.8], [0.9, 0.6, 0.06], C("#ffffff")); q.box([9, 3.3, -7.4], [0.35, 0.03, 0.35], C("#e67e22"))
        for x in (-8, -4):
            q.box([x, 0.5, -6.5], [1.2, 0.08, 0.35], C("#2e86de")); q.box([x, 0.9, -6.8], [1.2, 0.3, 0.06], C("#2e86de"))
        for x in (-14, 14, -16, 16):
            baum(q, x, rnd.uniform(-11, -7), rnd, 1.0)
        for i in range(5):
            statisten.append({"weg": ((-14, -9 + i * 0.9), (14, -9 + i * 0.9)), "art": "gehen" if i % 2 else "rennen",
                              "speed": rnd.uniform(0.9, 1.8)})
        for x, z in ((-6, -9.5), (-5, -9.8), (5.5, -10), (6.5, -9.6)):
            statisten.append({"spot": (x, 0, z), "art": rnd.choice(["nicken", "lachen", "stehen"]), "yaw": rnd.uniform(-1, 1)})
    else:  # Innenräume
        aussen = False
        wolken = False
        himmel = ((250, 240, 225), (250, 240, 225))
        licht = {"L": (0.3, 0.85, 0.6), "amb": 0.62, "himmel": 0.12, "sonne": 0.38}
        fid = tex("fenster", tex_fenster())
        if ort == "wohnzimmer":
            innenraum(q, 7, 4, 4.2, "#f3dcc4", tex("dielen", tex_dielen()), "#e8cfb4")
            q.quad([-2.5, 1.4, -3.98], [2.4, 0, 0], [0, 1.6, 0], C("#ffffff"), fid)
            q.quad([0.6, 1.4, -3.98], [2.4, 0, 0], [0, 1.6, 0], C("#ffffff"), fid)
            q.box([0, 0.45, -2.8], [2.2, 0.45, 0.6], C("#f4b942")); q.box([0, 1.15, -3.3], [2.2, 0.4, 0.2], C("#e0a53a"))
            for sx in (-1, 1):
                q.box([2.3 * sx, 0.75, -2.8], [0.2, 0.75, 0.6], C("#e0a53a"))
            q.box([0, 0.03, 0.4], [2.8, 0.03, 1.8], C("#4fa3d1"))
            q.box([-5.2, 1.6, -3.4], [1.2, 1.6, 0.5], C("#ffffff"), tex_front=tex("buecher", tex_buecher()))
            q.box([5.0, 0.6, -3.3], [1.0, 0.6, 0.5], C("#6d4c41")); q.box([5.0, 1.9, -3.4], [1.1, 0.7, 0.08], C("#1b1b1b"))
            q.box([5.0, 1.9, -3.3], [1.0, 0.6, 0.02], C("#3d7bd9"))
            q.box([-3.2, 0.5, -3.2], [0.3, 0.5, 0.3], C("#8d6e63")); q.box([-3.2, 1.3, -3.2], [0.5, 0.5, 0.5], C("#4caf50"))
        elif ort == "kueche":
            innenraum(q, 7, 4, 4.2, "#d7f0e6", tex("karo", tex_karo()), "#c4e6d8")
            q.box([0, 0.5, -3.4], [5, 0.5, 0.6], C("#ffffff")); q.box([0, 1.03, -3.4], [5.05, 0.04, 0.65], C("#7d8b96"))
            q.box([0, 2.8, -3.65], [5, 0.6, 0.35], C("#ffffff"))
            for x in (-4, -2, 0, 2, 4):
                q.box([x, 0.55, -2.79], [0.05, 0.05, 0.02], C("#e67e22"))
            q.box([6, 1.4, -3.2], [0.8, 1.4, 0.7], C("#eceff1"))
            q.box([-1.5, 1.2, -3.2], [0.6, 0.06, 0.4], C("#333333"))
            q.box([0, 0.8, -0.8], [1.4, 0.06, 0.8], C("#e67e22"))
            for x in (-1.1, 1.1):
                for z in (-1.4, -0.2):
                    q.box([x, 0.4, z], [0.06, 0.4, 0.06], C("#a0522d"))
            q.box([2.0, 1.9, -3.2], [0.3, 0.12, 0.3], C("#c0392b"))
            q.quad([-6.5, 1.6, -3.98], [2.2, 0, 0], [0, 1.6, 0], C("#ffffff"), fid)
        elif ort == "jugendzimmer":
            innenraum(q, 6, 4, 4.0, "#c7d7f5", tex("dielen", tex_dielen("#b98d63", "#a87d55")), "#b4c6ec")
            q.quad([-1.4, 1.5, -3.98], [2.8, 0, 0], [0, 1.6, 0], C("#ffffff"), fid)
            q.box([-4.2, 0.35, -2.2], [1.3, 0.35, 1.8], C("#8d6e63"))                    # Bett
            q.box([-4.2, 0.78, -2.2], [1.25, 0.1, 1.75], C("#e84393"))
            q.box([-4.2, 0.95, -3.6], [0.9, 0.12, 0.3], C("#ffffff"))
            q.box([4.4, 0.8, -3.2], [1.4, 0.05, 0.7], C("#f5f5f5"))                      # Schreibtisch + PC
            for x in (3.2, 5.6):
                q.box([x, 0.4, -3.2], [0.06, 0.4, 0.6], C("#f5f5f5"))
            q.box([4.4, 1.45, -3.6], [0.8, 0.5, 0.05], C("#111111"))
            q.box([4.4, 1.45, -3.54], [0.74, 0.44, 0.01], C("#ffffff"), tex_front=tex("schirm", tex_bildschirm()))
            q.box([4.4, 0.6, -1.9], [0.4, 0.06, 0.4], C("#d63031"))                     # Gaming-Stuhl
            q.box([4.4, 1.2, -2.25], [0.4, 0.6, 0.06], C("#d63031"))
            for i, x in enumerate((-2.8, 2.4)):
                q.quad([x, 2.0, -3.97], [1.2, 0, 0], [0, 1.6, 0], C("#ffffff"), tex(f"poster{i}", tex_poster(seed + i)))
            q.box([0, 3.9, -3.95], [6, 0.04, 0.03], C("#c56cf0") * 1.4)                 # LED-Leiste
            q.box([0, 0.03, 0.2], [2.4, 0.03, 1.6], C("#6c5ce7"))                        # Teppich
        else:  # klassenzimmer
            innenraum(q, 8, 5, 4.4, "#fdf1d6", tex("dielen", tex_dielen("#d8b384", "#c9a06e")), "#f3e3bf")
            q.quad([-3.5, 1.2, -4.98], [7, 0, 0], [0, 2.2, 0], C("#ffffff"), tex("tafel", tex_tafel()))
            for x in (-6, 6):
                q.quad([x - 0.9, 1.6, -4.98], [1.8, 0, 0], [0, 1.6, 0], C("#ffffff"), fid)
            for x in (-4.5, -1.5, 1.5, 4.5):
                for z in (2.5, 4.2):
                    q.box([x, 0.75, z], [0.9, 0.05, 0.5], C("#e0a96d"))
                    q.box([x, 0.38, z], [0.8, 0.38, 0.05], C("#a1887f"))
            q.box([-5.5, 0.9, -3.6], [1.2, 0.06, 0.6], C("#8d6e63"))
            q.box([6.5, 1.8, -4.5], [0.8, 0.8, 0.3], C("#f5f5f5")); q.box([6.5, 1.8, -4.18], [0.04, 0.6, 0.02], C("#333333"))
        buehne = {"robin": (-1.0, 0.0, 0.6, 0.45), "kiki": (1.0, 0.0, 0.6, -0.45)}
    # Statisten-Figuren
    rnd2 = random.Random(seed + 99)
    for s in statisten:
        s["spec"] = zufallsfigur(rnd2)
    return {"ort": ort, "q": q.arrays(), "himmel": himmel, "licht": licht, "wolken": wolken, "aussen": aussen,
            "buehne": buehne, "z0": buehne["robin"][2], "statisten": statisten}
