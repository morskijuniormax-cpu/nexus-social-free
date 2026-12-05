"""Blockartige Figuren (Würfelkopf, Block-Körper) mit eigenen Outfits, Gesichtern und Animationen.

Alle Figuren sind Code + Daten (keine fremden Assets). Gesichter werden als kleine Texturen gezeichnet
(Augen, Brauen, Mund-Varianten für Sprechen/Staunen/Lachen/Blinzeln)."""
from __future__ import annotations

import math
import random

import numpy as np
from PIL import Image, ImageDraw

from .render import Quads, rot_x, rot_y, rot_z


def _hex(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


# ---------- feste Hauptfiguren (aus nexus/studio/figuren.json) + Generator für Nebenfiguren ----------
def _lade_hauptfiguren():
    import json
    from pathlib import Path
    p = Path(__file__).resolve().parents[1] / "studio" / "figuren.json"
    try:
        figs = json.loads(p.read_text())["figuren"]
        return {k: dict(v["look"], name=v["name"], haar=tuple(v["look"]["haar"])) for k, v in figs.items()}
    except Exception:  # noqa: BLE001
        return None


_ALT = {
    "robin": {"name": "Robin", "haut": "#e8b98f", "haar": ("lang", "#7a4a2a"), "shirt": "#2f9e5b", "hose": "#3b4f7a",
              "schuhe": "#5a3a22", "extras": ["guertel"], "augen": "#3a2a1a"},
    "kiki": {"name": "Kiki", "haut": "#9aa3ad", "haar": ("keins", "#000000"), "shirt": "#8a5a32", "hose": "#2c3e8c",
             "schuhe": "#3a2a1a", "extras": ["katzenohren", "fliegerbrille", "schal"], "augen": "#1d2b3a", "schnurrhaare": True},
}
HAUPTFIGUREN = _lade_hauptfiguren() or _ALT

HAUT = ["#f1c9a5", "#e8b98f", "#d39b6a", "#b97a4c", "#8d5a37", "#6b4226"]
HAARFARBEN = ["#2b1d14", "#5a3a22", "#7a4a2a", "#c58b3c", "#e3c16f", "#1a1a1a", "#8b2e1e", "#6a6a6a"]
SHIRTS = ["#e74c3c", "#3498db", "#2ecc71", "#f39c12", "#9b59b6", "#1abc9c", "#e84393", "#fdcb6e", "#ffffff", "#34495e"]
HOSEN = ["#2c3e50", "#3b4f7a", "#5d4037", "#212121", "#455a64", "#1e3a8a"]
HUETE = [None, None, None, "cap", "muetze", "zylinder", "helm", "glatze"]


def zufallsfigur(rnd: random.Random, rolle=None):
    hut = rnd.choice(HUETE) if rolle is None else rolle
    return {"name": "", "haut": rnd.choice(HAUT), "haar": (rnd.choice(["kurz", "kurz", "lang", "keins"]), rnd.choice(HAARFARBEN)),
            "shirt": rnd.choice(SHIRTS), "hose": rnd.choice(HOSEN), "schuhe": rnd.choice(["#222222", "#5a3a22", "#ffffff"]),
            "extras": [x for x in [hut, rnd.choice([None, None, "brille"])] if x], "augen": "#222222",
            "hutfarbe": rnd.choice(SHIRTS)}


# ---------- Gesichter ----------
# Ein Gesicht = Emotion (Brauen/Mundform) × Mund offen/zu × Augenzustand × Blickrichtung. Texturen werden bei Bedarf
# erzeugt und zwischengespeichert (wiederverwendbar über alle Bilder einer Welt).
EMOTIONEN = ("neutral", "aufgeregt", "wuetend", "traurig", "nervoes", "staunen", "lachen")
AUSDRUECKE = ["normal", "sprechen", "staunen", "lachen", "blinzeln"]   # alte Namen bleiben gültig


def gesicht(spec, ausdruck="normal", px=128, emotion=None, mund_offen=None, augen="offen", blick=(0, 0)):
    """ausdruck: alter Kurzname; sonst emotion + mund_offen + augen (offen/zu/lachen) + blick (dx, dy in -1..1)."""
    if emotion is None:   # Rückwärtskompatibel
        emotion = {"staunen": "staunen", "lachen": "lachen"}.get(ausdruck, "neutral")
        mund_offen = ausdruck in ("sprechen", "staunen")
        augen = {"blinzeln": "zu", "lachen": "lachen"}.get(ausdruck, "offen")
    haut = _hex(spec["haut"])
    im = Image.new("RGB", (px, px), haut)
    d = ImageDraw.Draw(im)
    s = px / 128
    def e(box, fill, **k):
        d.ellipse([b * s for b in box], fill=fill, **k)
    def l(pts, fill, w):
        d.line([p * s for p in pts], fill=fill, width=max(1, int(w * s)))
    dunkel = (30, 30, 30)
    if spec.get("bartschatten"):   # kurzer Bart/Bartschatten: Haut + Haarfarbe gemischt, Kinn und Kieferlinie
        hf = _hex(spec["haar"][1])
        bart = tuple(int(0.72 * h + 0.28 * c) for h, c in zip(haut, hf))
        d.chord([6 * s, 34 * s, 122 * s, 134 * s], 12, 168, fill=bart)
        d.rectangle([6 * s, 74 * s, 13 * s, 100 * s], fill=bart); d.rectangle([115 * s, 74 * s, 122 * s, 100 * s], fill=bart)
        e((50, 90, 78, 99), bart)   # Oberlippe
    # Wangen (bei Wut/Aufregung kräftiger)
    wange = (235, 95, 105) if emotion in ("wuetend", "aufgeregt", "lachen") else (240, 140, 150)
    e((18, 74, 36, 84), wange)
    e((92, 74, 110, 84), wange)
    # Augen
    if augen == "zu":
        l([28, 56, 52, 56], dunkel, 4); l([76, 56, 100, 56], dunkel, 4)
    elif augen == "lachen" or emotion == "lachen":
        d.arc([28 * s, 46 * s, 52 * s, 66 * s], 200, 340, fill=dunkel, width=int(5 * s))
        d.arc([76 * s, 46 * s, 100 * s, 66 * s], 200, 340, fill=dunkel, width=int(5 * s))
    else:
        gross = {"staunen": 1.18, "aufgeregt": 1.08, "nervoes": 1.05, "wuetend": 0.92}.get(emotion, 1.0)
        bx, by = blick[0] * 4.5, blick[1] * 3.5
        for cx in (40, 88):
            rw, rh = 13 * gross, 15 * gross * (0.82 if emotion == "wuetend" else 1.0)
            e((cx - rw, 56 - rh, cx + rw, 56 + rh), (255, 255, 255), outline=dunkel, width=int(2 * s))
            pr = 7 if emotion != "nervoes" else 5.5
            e((cx - pr + bx, 60 - pr - 2 + by, cx + pr + bx, 60 + pr + by), _hex(spec.get("augen", "#222222")))
            e((cx - 4 + bx, 53 + by, cx + 1 + bx, 58 + by), (255, 255, 255))
            if emotion == "traurig":      # obere Lidkante hängt
                d.chord([(cx - rw) * s, (56 - rh) * s, (cx + rw) * s, (56 + rh) * s], 200, 340, fill=haut)
                d.arc([(cx - rw) * s, (56 - rh) * s, (cx + rw) * s, (56 + rh) * s], 200, 340, fill=dunkel, width=int(2 * s))
    # Brauen je Emotion
    bc = (50, 35, 25)
    if emotion == "wuetend":
        l([26, 34, 52, 44], bc, 5); l([76, 44, 102, 34], bc, 5)
    elif emotion == "traurig":
        l([28, 40, 50, 32], bc, 4); l([78, 32, 100, 40], bc, 4)
    elif emotion == "nervoes":
        l([28, 36, 50, 31], bc, 4); l([78, 31, 100, 36], bc, 4)
    elif emotion in ("staunen", "aufgeregt"):
        l([28, 29, 50, 26], bc, 4); l([78, 26, 100, 29], bc, 4)
    else:
        l([28, 35, 50, 33], bc, 4); l([78, 33, 100, 35], bc, 4)
    # Mund
    rot, zunge = (120, 30, 40), (230, 110, 120)
    if mund_offen:
        if emotion == "wuetend":
            d.rectangle([50 * s, 88 * s, 78 * s, 104 * s], fill=rot)
            d.rectangle([52 * s, 89 * s, 76 * s, 94 * s], fill=(255, 255, 255))
        elif emotion in ("aufgeregt", "lachen"):
            d.chord([46 * s, 80 * s, 82 * s, 110 * s], 0, 180, fill=rot)
            d.rectangle([50 * s, 94 * s, 78 * s, 97 * s], fill=(255, 255, 255))
            e((58, 100, 70, 108), zunge)
        elif emotion == "staunen":
            e((55, 86, 73, 110), (90, 25, 30))
        else:
            e((52, 86, 76, 106), rot); e((57, 96, 71, 106), zunge)
    else:
        if emotion == "wuetend":
            d.arc([50 * s, 92 * s, 78 * s, 110 * s], 200, 340, fill=(60, 25, 25), width=int(4 * s))
        elif emotion == "traurig":
            d.arc([50 * s, 94 * s, 78 * s, 112 * s], 200, 340, fill=(60, 25, 25), width=int(4 * s))
        elif emotion == "nervoes":
            l([52, 96, 58, 93, 64, 97, 70, 93, 76, 96], (60, 25, 25), 3)
            e((104, 22, 112, 34), (140, 200, 255))  # Schweißtropfen
        elif emotion in ("lachen", "aufgeregt"):
            d.chord([48 * s, 82 * s, 80 * s, 104 * s], 0, 180, fill=rot)
        elif emotion == "staunen":
            e((58, 90, 70, 104), (90, 25, 30))
        else:
            d.arc([50 * s, 80 * s, 78 * s, 100 * s], 20, 160, fill=(60, 25, 25), width=int(4 * s))
    if spec.get("schnurrhaare"):
        for y in (88, 94):
            l([4, y, 34, y - 2], (60, 60, 60), 2); l([94, y - 2, 124, y], (60, 60, 60), 2)
        e((60, 78, 68, 84), (230, 120, 140))
    return np.asarray(im)


class Figur:
    """Instanz einer Figur in der Welt. Texturen werden in eine gemeinsame Liste eingetragen."""

    def __init__(self, spec, texturen: list, groesse=1.0):
        self.spec = spec
        self.k = groesse
        self.tex = {}
        self.texturen = texturen
        for a in AUSDRUECKE:
            self.tex[a] = len(texturen)
            texturen.append(gesicht(spec, a))
        c = lambda h: np.array(_hex(h), float)
        self.c = {"haut": c(spec["haut"]), "haar": c(spec["haar"][1]), "shirt": c(spec["shirt"]), "hose": c(spec["hose"]),
                  "schuhe": c(spec["schuhe"]), "hut": c(spec.get("hutfarbe", "#c0392b"))}

    def gesicht_id(self, emotion="neutral", mund_offen=False, augen="offen", blick=(0, 0)):
        k = (emotion, bool(mund_offen), augen, round(blick[0] * 2) / 2, round(blick[1] * 2) / 2)
        if k not in self.tex:
            self.tex[k] = len(self.texturen)
            self.texturen.append(gesicht(self.spec, emotion=k[0], mund_offen=k[1], augen=k[2], blick=(k[3], k[4])))
        return self.tex[k]

    def quads(self, q: Quads, pos, yaw, pose: dict, ausdruck="normal"):
        """ausdruck: alter Name (str) oder Textur-ID (int) aus gesicht_id()."""
        k = self.k
        B = rot_y(yaw) @ rot_x(pose.get("lehne", 0.0))
        p0 = np.asarray(pos, float) + np.array([0, pose.get("hoch", 0.0), 0])
        W = lambda local: p0 + B @ (np.asarray(local, float) * k)
        C = self.c
        # Beine
        for side, key in ((-1, "beinL"), (1, "beinR")):
            R = B @ rot_x(pose.get(key, 0.0))
            piv = np.array([0.25 * side, 0.95, 0])
            q.box(W(piv) + R @ (np.array([0, -0.33, 0]) * k), np.array([0.24, 0.33, 0.24]) * k, C["hose"], R)
            q.box(W(piv) + R @ (np.array([0, -0.82, 0.03]) * k), np.array([0.25, 0.14, 0.27]) * k, C["schuhe"], R)
        # Rumpf
        q.box(W([0, 1.45, 0]), np.array([0.5, 0.5, 0.27]) * k, C["shirt"], B)
        ex = self.spec.get("extras", [])
        if "guertel" in ex:
            q.box(W([0, 1.0, 0]), np.array([0.51, 0.06, 0.28]) * k, np.array([90, 60, 35.0]), B)
        if "hoodie" in ex:   # Kapuze im Nacken + Bauchtasche
            q.box(W([0, 1.98, -0.3]), np.array([0.42, 0.14, 0.12]) * k, C["shirt"] * 0.82, B)
            q.box(W([0, 1.2, 0.28]), np.array([0.32, 0.12, 0.02]) * k, C["shirt"] * 0.85, B)
            for sx in (-0.12, 0.12):
                q.box(W([sx, 1.72, 0.28]), np.array([0.02, 0.14, 0.01]) * k, np.array([245, 245, 245.0]), B)
        if "kette" in ex:
            q.box(W([0, 1.78, 0.28]), np.array([0.2, 0.03, 0.01]) * k, np.array([235, 200, 60.0]), B)
            q.box(W([0, 1.62, 0.285]), np.array([0.06, 0.06, 0.01]) * k, np.array([235, 200, 60.0]), B)
        if "schal" in ex:
            q.box(W([0, 1.93, 0]), np.array([0.42, 0.08, 0.3]) * k, np.array([210, 40, 40.0]), B)
            q.box(W([0.2, 1.7, 0.3]), np.array([0.1, 0.22, 0.04]) * k, np.array([210, 40, 40.0]), B)
        # Arme (Ärmel + Hand)
        for side, kx, kz in ((-1, "armL", "armLz"), (1, "armR", "armRz")):
            R = B @ rot_z(side * pose.get(kz, 0.0)) @ rot_x(pose.get(kx, 0.0))
            piv = np.array([0.72 * side, 1.9, 0])
            q.box(W(piv) + R @ (np.array([0, -0.3, 0]) * k), np.array([0.22, 0.3, 0.22]) * k, C["shirt"] * 0.92, R)
            q.box(W(piv) + R @ (np.array([0, -0.78, 0]) * k), np.array([0.2, 0.18, 0.2]) * k, C["haut"], R)
        # Kopf
        H = B @ rot_y(pose.get("kopf_y", 0.0)) @ rot_x(pose.get("kopf_x", 0.0))
        hc = W([0, 1.95, 0]) + H @ (np.array([0, 0.5, 0]) * k)
        q.box(hc, np.array([0.5, 0.5, 0.5]) * k, C["haut"], H, tex_front=ausdruck if isinstance(ausdruck, int) else self.tex[ausdruck])
        hw = lambda off: hc + H @ (np.asarray(off, float) * k)
        art = self.spec["haar"][0]
        hut = next((x for x in ex if x in ("cap", "cap_hinten", "muetze", "zylinder", "helm")), None)
        if art in ("kurz", "lang", "zopf") and hut not in ("zylinder", "helm"):
            q.box(hw([0, 0.46, -0.02]), np.array([0.54, 0.12, 0.54]) * k, C["haar"], H)
            q.box(hw([0, 0.15, -0.5]), np.array([0.54, 0.36, 0.06]) * k, C["haar"], H)
            q.box(hw([0, 0.36, 0.5]), np.array([0.54, 0.12, 0.05]) * k, C["haar"], H)
            if art == "lang":
                for sx in (-1, 1):
                    q.box(hw([0.52 * sx, 0.05, -0.05]), np.array([0.06, 0.42, 0.5]) * k, C["haar"], H)
                q.box(hw([0, -0.25, -0.52]), np.array([0.5, 0.4, 0.06]) * k, C["haar"], H)
            if art == "zopf":   # Pferdeschwanz, schwingt leicht mit
                for sx in (-1, 1):
                    q.box(hw([0.52 * sx, 0.2, -0.1]), np.array([0.05, 0.25, 0.42]) * k, C["haar"], H)
                q.box(hw([0, 0.3, -0.62]), np.array([0.12, 0.1, 0.1]) * k, C["haar"] * 0.8, H)
                Z = H @ rot_x(0.35 + 0.12 * math.sin(pose.get("zeit", 0.0) * 5))
                q.box(hc + H @ (np.array([0, 0.3, -0.62]) * k) + Z @ (np.array([0, -0.42, -0.12]) * k),
                      np.array([0.13, 0.42, 0.12]) * k, C["haar"], Z)
        if hut == "cap_hinten":   # Cap verkehrt herum
            q.box(hw([0, 0.6, 0]), np.array([0.53, 0.12, 0.53]) * k, C["hut"], H)
            q.box(hw([0, 0.52, -0.72]), np.array([0.4, 0.03, 0.25]) * k, C["hut"] * 0.85, H)
        if "kopfhoerer" in ex:
            q.box(hw([0, 0.62, 0]), np.array([0.5, 0.05, 0.1]) * k, C["hut"] * 0.6 + 60, H)
            for sx in (-1, 1):
                q.box(hw([0.56 * sx, 0.05, 0]), np.array([0.07, 0.18, 0.18]) * k, np.array([40, 40, 48.0]), H)
        if hut == "cap":
            q.box(hw([0, 0.6, 0]), np.array([0.53, 0.12, 0.53]) * k, C["hut"], H)
            q.box(hw([0, 0.52, 0.72]), np.array([0.4, 0.03, 0.25]) * k, C["hut"] * 0.85, H)
        elif hut == "muetze":
            q.box(hw([0, 0.62, 0]), np.array([0.53, 0.16, 0.53]) * k, C["hut"], H)
            q.box(hw([0, 0.86, 0]), np.array([0.12, 0.1, 0.12]) * k, np.array([250, 250, 250.0]), H)
        elif hut == "zylinder":
            q.box(hw([0, 0.52, 0]), np.array([0.7, 0.04, 0.7]) * k, np.array([25, 25, 30.0]), H)
            q.box(hw([0, 0.9, 0]), np.array([0.45, 0.36, 0.45]) * k, np.array([25, 25, 30.0]), H)
            q.box(hw([0, 0.62, 0]), np.array([0.46, 0.06, 0.46]) * k, np.array([170, 30, 40.0]), H)
        elif hut == "helm":
            q.box(hw([0, 0.6, 0]), np.array([0.56, 0.14, 0.56]) * k, np.array([245, 200, 30.0]), H)
            q.box(hw([0, 0.5, 0.62]), np.array([0.56, 0.03, 0.12]) * k, np.array([245, 200, 30.0]), H)
        if "katzenohren" in ex:
            for sx in (-1, 1):
                q.box(hw([0.32 * sx, 0.66, 0]), np.array([0.13, 0.17, 0.08]) * k, C["haut"], H)
                q.box(hw([0.32 * sx, 0.64, 0.09]), np.array([0.07, 0.1, 0.01]) * k, np.array([235, 150, 165.0]), H)
        if "fliegerbrille" in ex:
            q.box(hw([0, 0.36, 0.02]), np.array([0.53, 0.05, 0.53]) * k, np.array([110, 70, 40.0]), H)
            for sx in (-1, 1):
                q.box(hw([0.22 * sx, 0.38, 0.53]), np.array([0.16, 0.1, 0.05]) * k, np.array([120, 210, 230.0]), H)
        if "brille" in ex:   # nur Rahmen, damit die Augen sichtbar bleiben
            schw = np.array([30, 30, 30.0])
            for sx in (-1, 1):
                cx = 0.24 * sx
                q.box(hw([cx, 0.18, 0.515]), np.array([0.18, 0.02, 0.012]) * k, schw, H)
                q.box(hw([cx, -0.06, 0.515]), np.array([0.18, 0.02, 0.012]) * k, schw, H)
                for ex_ in (-0.17, 0.17):
                    q.box(hw([cx + ex_, 0.06, 0.515]), np.array([0.02, 0.13, 0.012]) * k, schw, H)
            q.box(hw([0, 0.12, 0.515]), np.array([0.07, 0.015, 0.012]) * k, schw, H)


# ---------- Animationen (Posen als Funktion der Zeit) ----------
def pose(art: str, t: float, seed: int = 0) -> dict:
    ph = seed * 1.7
    atm = 0.02 * math.sin(t * 2.2 + ph)
    p = {"hoch": atm, "armL": 0.05 * math.sin(t * 1.5 + ph), "armR": -0.05 * math.sin(t * 1.5 + ph), "armLz": 0.08,
         "armRz": 0.08, "kopf_x": 0.03 * math.sin(t * 1.1 + ph), "kopf_y": 0.08 * math.sin(t * 0.7 + ph), "zeit": t,
         # Gewicht verlagern (lebendiger Stand)
         "lehne": 0.015 * math.sin(t * 0.9 + ph)}
    if art == "gehen":
        w = math.sin(t * 7.5 + ph)
        p.update(beinL=0.6 * w, beinR=-0.6 * w, armL=-0.6 * w, armR=0.6 * w, hoch=0.06 * abs(math.cos(t * 7.5 + ph)))
    elif art == "rennen":
        w = math.sin(t * 12 + ph)
        p.update(beinL=0.9 * w, beinR=-0.9 * w, armL=-1.0 * w, armR=1.0 * w, hoch=0.12 * abs(math.cos(t * 12 + ph)), lehne=0.15)
    elif art == "sprechen":
        g = math.sin(t * 3.1 + ph)
        p.update(armR=-0.5 - 0.35 * max(0, g), armRz=0.25 + 0.15 * g, armL=-0.15 * max(0, -g), kopf_x=0.06 * math.sin(t * 6 + ph),
                 kopf_y=0.12 * math.sin(t * 1.3 + ph))
    elif art == "erklaeren":
        g = math.sin(t * 2.6 + ph)
        p.update(armR=-1.1 - 0.2 * g, armRz=0.1, armL=-0.8 + 0.2 * g, armLz=0.1, kopf_x=0.05 * math.sin(t * 5 + ph))
    elif art == "jubeln":
        b = abs(math.sin(t * 6 + ph))
        p.update(armL=-0.2, armR=-0.2, armLz=2.6 + 0.2 * b, armRz=2.6 + 0.2 * b, hoch=0.25 * b, kopf_x=-0.15)
    elif art == "staunen":
        p.update(armL=-0.4, armR=-0.4, armLz=1.0, armRz=1.0, hoch=0.05 * abs(math.sin(t * 9)), kopf_x=-0.1)
    elif art == "fragen":
        p.update(armL=-0.3, armR=-0.3, armLz=0.7, armRz=0.7, kopf_y=0.25 * math.sin(t * 1.5 + ph), kopf_x=0.12)
    elif art == "winken":
        p.update(armRz=2.4, armR=0.3 * math.sin(t * 9 + ph))
    elif art == "zeigen":
        p.update(armR=-1.5, armRz=0.05)
    elif art == "nicken":
        p.update(kopf_x=0.15 * max(0, math.sin(t * 4 + ph)))
    elif art == "diskutieren":   # wütend: beide Arme hacken nach vorn, Oberkörper nach vorn
        g = math.sin(t * 5.2 + ph)
        p.update(armR=-1.0 - 0.45 * max(0, g), armL=-0.9 - 0.45 * max(0, -g), armRz=0.15, armLz=0.15, lehne=0.12,
                 kopf_x=0.08 * math.sin(t * 7 + ph), kopf_y=0.1 * math.sin(t * 2.3 + ph))
    elif art == "traurig":       # Kopf gesenkt, Schultern hängen
        p.update(kopf_x=0.32 + 0.03 * math.sin(t * 1.2 + ph), armL=0.05, armR=0.05, armLz=0.02, armRz=0.02, lehne=0.06,
                 hoch=atm - 0.03)
    elif art == "nervoes":       # zappelig, Hände vor dem Bauch, Blick wechselt
        z = math.sin(t * 9 + ph)
        p.update(armL=-0.7 + 0.08 * z, armR=-0.7 - 0.08 * z, armLz=-0.25, armRz=-0.25, kopf_y=0.2 * math.sin(t * 2.7 + ph),
                 hoch=atm + 0.02 * abs(z))
    elif art == "lachen":        # schüttelt sich vor Lachen
        b = math.sin(t * 14 + ph)
        p.update(kopf_x=-0.18 + 0.05 * b, hoch=0.03 * abs(b), armL=-0.5, armR=-0.5, armLz=0.4, armRz=0.4, lehne=-0.05 + 0.03 * b)
    elif art == "kopfschuetteln":
        p.update(kopf_y=0.35 * math.sin(t * 7 + ph))
    elif art == "haende_hueften":  # genervt / herausfordernd
        p.update(armL=0.2, armR=0.2, armLz=0.55, armRz=0.55, kopf_x=-0.05)
    return p
