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


# ---------- feste Hauptfiguren + Generator für Nebenfiguren ----------
HAUPTFIGUREN = {
    "robin": {"name": "Robin", "haut": "#e8b98f", "haar": ("lang", "#7a4a2a"), "shirt": "#2f9e5b", "hose": "#3b4f7a",
              "schuhe": "#5a3a22", "extras": ["guertel"], "augen": "#3a2a1a"},
    "kiki": {"name": "Kiki", "haut": "#9aa3ad", "haar": ("keins", "#000000"), "shirt": "#8a5a32", "hose": "#2c3e8c",
             "schuhe": "#3a2a1a", "extras": ["katzenohren", "fliegerbrille", "schal"], "augen": "#1d2b3a", "schnurrhaare": True},
}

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
AUSDRUECKE = ["normal", "sprechen", "staunen", "lachen", "blinzeln"]


def gesicht(spec, ausdruck, px=128):
    haut = _hex(spec["haut"])
    im = Image.new("RGB", (px, px), haut)
    d = ImageDraw.Draw(im)
    s = px / 128
    def e(box, fill, **k):
        d.ellipse([b * s for b in box], fill=fill, **k)
    # Wangen
    e((18, 74, 36, 84), (240, 140, 150))
    e((92, 74, 110, 84), (240, 140, 150))
    # Augen
    if ausdruck == "blinzeln":
        d.line([28 * s, 56 * s, 52 * s, 56 * s], fill=(30, 30, 30), width=int(4 * s))
        d.line([76 * s, 56 * s, 100 * s, 56 * s], fill=(30, 30, 30), width=int(4 * s))
    elif ausdruck == "lachen":
        d.arc([28 * s, 46 * s, 52 * s, 66 * s], 200, 340, fill=(30, 30, 30), width=int(5 * s))
        d.arc([76 * s, 46 * s, 100 * s, 66 * s], 200, 340, fill=(30, 30, 30), width=int(5 * s))
    else:
        gross = 1.15 if ausdruck == "staunen" else 1.0
        for cx in (40, 88):
            rw, rh = 13 * gross, 15 * gross
            e((cx - rw, 56 - rh, cx + rw, 56 + rh), (255, 255, 255), outline=(30, 30, 30), width=int(2 * s))
            e((cx - 7, 52, cx + 7, 68), _hex(spec.get("augen", "#222222")))
            e((cx - 4, 53, cx + 1, 58), (255, 255, 255))
    # Brauen
    by = 30 if ausdruck == "staunen" else 35
    d.line([28 * s, by * s, 50 * s, (by - 2) * s], fill=(50, 35, 25), width=int(4 * s))
    d.line([78 * s, (by - 2) * s, 100 * s, by * s], fill=(50, 35, 25), width=int(4 * s))
    # Mund
    if ausdruck == "sprechen":
        e((52, 86, 76, 106), (120, 30, 40))
        e((57, 96, 71, 106), (230, 110, 120))
    elif ausdruck == "staunen":
        e((56, 88, 72, 108), (90, 25, 30))
    elif ausdruck == "lachen":
        d.chord([46 * s, 80 * s, 82 * s, 108 * s], 0, 180, fill=(120, 30, 40))
        d.rectangle([50 * s, 94 * s, 78 * s, 97 * s], fill=(255, 255, 255))
    else:
        d.arc([50 * s, 80 * s, 78 * s, 100 * s], 20, 160, fill=(60, 25, 25), width=int(4 * s))
    if spec.get("schnurrhaare"):
        for y in (88, 94):
            d.line([4 * s, y * s, 34 * s, (y - 2) * s], fill=(60, 60, 60), width=int(2 * s))
            d.line([94 * s, (y - 2) * s, 124 * s, y * s], fill=(60, 60, 60), width=int(2 * s))
        e((60, 78, 68, 84), (230, 120, 140))
    return np.asarray(im)


class Figur:
    """Instanz einer Figur in der Welt. Texturen werden in eine gemeinsame Liste eingetragen."""

    def __init__(self, spec, texturen: list, groesse=1.0):
        self.spec = spec
        self.k = groesse
        self.tex = {}
        for a in AUSDRUECKE:
            self.tex[a] = len(texturen)
            texturen.append(gesicht(spec, a))
        c = lambda h: np.array(_hex(h), float)
        self.c = {"haut": c(spec["haut"]), "haar": c(spec["haar"][1]), "shirt": c(spec["shirt"]), "hose": c(spec["hose"]),
                  "schuhe": c(spec["schuhe"]), "hut": c(spec.get("hutfarbe", "#c0392b"))}

    def quads(self, q: Quads, pos, yaw, pose: dict, ausdruck="normal"):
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
        q.box(hc, np.array([0.5, 0.5, 0.5]) * k, C["haut"], H, tex_front=self.tex[ausdruck])
        hw = lambda off: hc + H @ (np.asarray(off, float) * k)
        art = self.spec["haar"][0]
        hut = next((x for x in ex if x in ("cap", "muetze", "zylinder", "helm")), None)
        if art in ("kurz", "lang") and hut not in ("zylinder", "helm"):
            q.box(hw([0, 0.46, -0.02]), np.array([0.54, 0.12, 0.54]) * k, C["haar"], H)
            q.box(hw([0, 0.15, -0.5]), np.array([0.54, 0.36, 0.06]) * k, C["haar"], H)
            q.box(hw([0, 0.36, 0.5]), np.array([0.54, 0.12, 0.05]) * k, C["haar"], H)
            if art == "lang":
                for sx in (-1, 1):
                    q.box(hw([0.52 * sx, 0.05, -0.05]), np.array([0.06, 0.42, 0.5]) * k, C["haar"], H)
                q.box(hw([0, -0.25, -0.52]), np.array([0.5, 0.4, 0.06]) * k, C["haar"], H)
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
        if "brille" in ex:
            for sx in (-1, 1):
                q.box(hw([0.24 * sx, 0.06, 0.52]), np.array([0.17, 0.13, 0.02]) * k, np.array([30, 30, 30.0]), H,
                      faces=[0, 4, 5, 2, 3])


# ---------- Animationen (Posen als Funktion der Zeit) ----------
def pose(art: str, t: float, seed: int = 0) -> dict:
    ph = seed * 1.7
    atm = 0.02 * math.sin(t * 2.2 + ph)
    p = {"hoch": atm, "armL": 0.05 * math.sin(t * 1.5 + ph), "armR": -0.05 * math.sin(t * 1.5 + ph), "armLz": 0.08,
         "armRz": 0.08, "kopf_x": 0.03 * math.sin(t * 1.1 + ph), "kopf_y": 0.08 * math.sin(t * 0.7 + ph)}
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
    return p
