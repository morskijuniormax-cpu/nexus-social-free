"""Regie: Kamera-Einstellungen, Animationen und Himmel pro Bild. Eine Dialogzeile → mehrere schnelle Schnitte."""
from __future__ import annotations

import math
import random
import re

import numpy as np

from . import orte as O
from .figuren import HAUPTFIGUREN, Figur, pose
from .render import Kamera, Quads, Schattenkarte, bild, merge


class Welt:
    """Ein Schauplatz mit Besetzung, Atmosphäre, statischer Schattenkarte und Wolken – einmal aufbauen, beliebig viele Bilder."""

    def __init__(self, ort: str, seed: int, W: int, H: int, besetzung: list[str] | None = None, stimmung: str | None = None):
        self.texturen = []
        self.d = O.atmosphaere(O.baue(ort, seed, self.texturen), stimmung)
        self.W, self.H = W, H
        self.besetzung = [r for r in (besetzung or ["robin", "kiki"]) if r in HAUPTFIGUREN] or ["robin", "kiki"]
        self.d["buehne"] = dict(zip(self.besetzung, O.plaetze(len(self.besetzung), self.d["z0"])))
        self.haupt = {k: Figur(HAUPTFIGUREN[k], self.texturen) for k in self.besetzung}
        self.statisten = [(s, Figur(s["spec"], self.texturen)) for s in self.d["statisten"]]
        L = self.d["licht"]["L"]
        self.sm = Schattenkarte(L, (0, 0, -2), 22 if self.d["aussen"] else 9, 640)
        self.karte_statisch = self.sm.tiefe(self.d["q"])
        rnd = random.Random(seed)
        self.wolken = []
        if self.d["wolken"]:
            for i in range(14):
                self.wolken.append((rnd.uniform(0, 2 * math.pi), rnd.uniform(0.08, 0.35), rnd.uniform(0.25, 0.5), O.wolke(seed + i)))

    def _blick(self, wer, ziel, t):
        """Pupillen-Richtung (-1..1) von Figur `wer` zu Figur/Punkt `ziel`; ohne Ziel: langsames Umherschauen."""
        x, _, z, yaw = self.d["buehne"][wer]
        if ziel is None or ziel == wer or ziel not in self.d["buehne"]:
            ph = hash(wer) % 10
            return (0.6 * math.sin(t * 0.7 + ph) if (t + ph) % 3.1 > 1.2 else 0.0, 0.15 * math.sin(t * 0.5 + ph))
        zx, _, zz, _ = self.d["buehne"][ziel]
        v = np.array([zx - x, zz - z])
        rechts = np.array([math.cos(yaw), -math.sin(yaw)])
        return (float(np.clip(-(v @ rechts) / (np.linalg.norm(v) + 1e-6) * 1.6, -1, 1)), 0.0)

    def figuren_quads(self, t, sprecher, anim, mund_offen, emotion="neutral"):
        q = Quads()
        haupt = sprecher in self.haupt
        partner = None
        if haupt:
            andere = [k for k in self.besetzung if k != sprecher]
            partner = andere[int(t / 2.5) % len(andere)] if andere else None
        reaktion = {"wuetend": ["kopfschuetteln", "haende_hueften", "nervoes"], "traurig": ["traurig", "nicken"],
                    "aufgeregt": ["staunen", "lachen", "nicken"], "nervoes": ["fragen", "nicken"]}.get(emotion, ["nicken", "stehen"])
        for i, name in enumerate(self.besetzung):
            fig = self.haupt[name]
            x, y, z, yaw = self.d["buehne"][name]
            blinz = (t + 0.9 * i) % 3.7 < 0.12
            if name == sprecher:
                art = anim
                emo = emotion
                # meist zum Gegenüber, ab und zu kurz in die Kamera
                blick = (0.0, 0.0) if (t % 4.3) < 0.6 else self._blick(name, partner, t)
                tid = fig.gesicht_id(emo, mund_offen, "zu" if blinz else "offen", blick)
            else:
                art = reaktion[(int(t / 1.8) + i) % len(reaktion)] if haupt else ("winken" if anim == "winken" else "stehen")
                emo = {"wuetend": "nervoes", "aufgeregt": "staunen", "traurig": "traurig"}.get(emotion, "neutral") if haupt else "neutral"
                if art == "lachen":
                    emo = "lachen"
                blick = self._blick(name, sprecher if haupt else None, t)
                tid = fig.gesicht_id(emo, art == "lachen", "zu" if blinz else "offen", blick)
            fig.quads(q, (x, y, z), yaw, pose(art, t, seed=hash(name) % 7), tid)
        for i, (s, fig) in enumerate(self.statisten):
            if "weg" in s:
                (ax, az), (bx, bz) = s["weg"]
                L = math.hypot(bx - ax, bz - az)
                u = ((t * s["speed"] + i * 3.1) % L) / L
                pos = (ax + (bx - ax) * u, 0, az + (bz - az) * u)
                yaw = math.atan2(bx - ax, bz - az)
            else:
                pos, yaw = s["spot"], s.get("yaw", 0.0)
            fig.quads(q, pos, yaw, pose(s["art"], t, seed=i), "normal" if (t + i) % 4.1 > 0.12 else "blinzeln")
        return q.arrays()

    def himmel(self, kam: Kamera):
        top, bot = (np.array(c, np.float32) for c in self.d["himmel"])
        Dn = kam.D / np.linalg.norm(kam.D, axis=2, keepdims=True)
        e = np.clip(Dn[..., 1] * 2.2, 0, 1)[..., None]
        img = bot * (1 - e) + top * e
        for az, el, gr, spr in self.wolken:
            d = np.array([math.cos(el) * math.sin(az), math.sin(el), -math.cos(el) * math.cos(az)])
            px, py, z = kam.projiziere((kam.c + d * 500)[None, :])
            if z[0] <= 0:
                continue
            breite = int(gr / (2 * kam.tx) * kam.W)
            if breite < 8:
                continue
            h = breite // 2
            from PIL import Image
            s = np.asarray(Image.fromarray(spr.astype(np.uint8)).resize((breite, h)), np.float32)
            x0, y0 = int(px[0] - breite / 2), int(py[0] - h / 2)
            xa, ya, xb, yb = max(0, x0), max(0, y0), min(kam.W, x0 + breite), min(kam.H, y0 + h)
            if xa >= xb or ya >= yb:
                continue
            ss = s[ya - y0:yb - y0, xa - x0:xb - x0]
            a = ss[..., 3:4] / 255
            img[ya:yb, xa:xb] = img[ya:yb, xa:xb] * (1 - a) + ss[..., :3] * a
        return img

    def render(self, kam_spec, t, sprecher, anim, mund_offen, emotion="neutral"):
        pos, ziel, fov = kam_spec
        kam = Kamera(pos, ziel, fov, self.W, self.H)
        fq = self.figuren_quads(t, sprecher, anim, mund_offen, emotion)
        q = merge(self.d["q"], fq)
        karte = np.minimum(self.karte_statisch, self.sm.tiefe(fq))
        return bild(kam, q, self.texturen, self.himmel(kam), self.d["licht"], self.sm, karte)


# ---------- Kamera ----------
EINST_SPRECHER = ["nah", "halbnah", "schulter", "unten", "zweier"]
EINST_ERZAEHLER = ["totale", "zweier", "vogel", "fahrt"]


def kamera(welt: Welt, art, sprecher, u, var):
    """u: 0..1 Fortschritt innerhalb der Einstellung (für leichte Kamerafahrt)."""
    b = welt.d["buehne"]
    mitte = np.mean([[p[0], 0, p[2]] for p in b.values()], axis=0)
    innen = not welt.d["aussen"]
    if sprecher in b:
        x, y, z, yaw = b[sprecher]
        kopf = np.array([x, 2.45, z])
        vor = np.array([math.sin(yaw), 0, math.cos(yaw)])
        seit = np.array([vor[2], 0, -vor[0]])
        if art == "nah":
            return kopf + vor * (4.3 - 0.4 * u) + seit * 0.5 + np.array([0, 0.1, 0]), kopf + np.array([0, -0.35, 0]), 40
        if art == "halbnah":
            return kopf + vor * (5.0 - 0.5 * u) + seit * (-0.8 + 0.6 * u), kopf + np.array([0, -0.6, 0]), 40
        if art == "unten":
            return np.array([x, 0.5, z]) + vor * 3.6 + seit * 0.6, kopf + np.array([0, 0.2, 0]), 50
        if art == "schulter":
            anderer = min((k for k in b if k != sprecher), key=lambda k: abs(b[k][0] - x), default=None)
            if anderer is None:
                return kopf + vor * 4.6, kopf + np.array([0, -0.4, 0]), 40
            ax, _, az, _ = b[anderer]
            A, S = np.array([ax, 0, az]), np.array([x, 0, z])
            r = (S - A) / max(1e-6, np.linalg.norm(S - A))
            quer = np.array([-r[2], 0, r[0]])
            if quer[2] < 0:
                quer = -quer          # immer zur Kamera-/Zuschauerseite
            pos = A - r * 1.8 + quer * 1.6 + np.array([0, 2.7, 0]) + quer * 0.2 * u
            if any(np.linalg.norm(pos - np.array([p[0], 2.4, p[2]])) < 1.1 for p in b.values()):   # Kamera im Kopf → halbnah
                return kopf + vor * (5.0 - 0.5 * u) + seit * (-0.8 + 0.6 * u), kopf + np.array([0, -0.6, 0]), 40
            return pos, kopf + np.array([0, -0.3, 0]), 40
    # Zweier / Erzähler-Einstellungen
    if art == "zweier":
        if sprecher in b and len(b) > 2:   # bei drei Figuren: Sprecher + nächste Figur ins Bild
            x = b[sprecher][0]
            nb = min((k for k in b if k != sprecher), key=lambda k: abs(b[k][0] - x))
            mitte = np.array([(x + b[nb][0]) / 2, 0, (b[sprecher][2] + b[nb][2]) / 2])
        return mitte + np.array([0.6 * (u - 0.5) * 2, 2.2, 6.2 - 0.6 * u]), mitte + np.array([0, 1.7, 0]), 44
    if art == "vogel":
        w = var * 2 * math.pi + u * 0.3
        r = 8 if innen else 12
        return mitte + np.array([math.sin(w) * r * 0.5, 7 if innen else 11, r]), mitte + np.array([0, 0.8, -1]), 50
    if art == "fahrt":
        return mitte + np.array([-3 + 6 * u, 1.2, 7.5 if innen else 9]), mitte + np.array([0, 1.8, -2]), 52
    # totale
    w = (var - 0.5) * 0.6 + u * 0.12
    r = 8 if innen else 11
    return mitte + np.array([math.sin(w) * r, 3.2 if innen else 4.5, math.cos(w) * r + (0 if not innen else -2)]), mitte + np.array([0, 1.6, -2]), 55 if not innen else 62


def animation_fuer(text: str, sprecher: str, rnd: random.Random, emotion: str = "neutral"):
    if sprecher not in HAUPTFIGUREN:
        return rnd.choice(["stehen", "winken"]) if rnd.random() < 0.25 else "stehen"
    e = emotion
    if e == "wuetend":
        return rnd.choice(["diskutieren", "diskutieren", "zeigen", "haende_hueften"])
    if e == "traurig":
        return "traurig"
    if e == "nervoes":
        return "nervoes"
    if e == "aufgeregt":
        if re.search(r"haha|hihi|lol|geil|yes|juhu|endlich|wie krass|let'?s go", text, re.I):
            return rnd.choice(["jubeln", "lachen"])
        return rnd.choice(["erklaeren", "staunen", "zeigen", "sprechen"])
    t = text.strip()
    if t.endswith("?"):
        return rnd.choice(["fragen", "sprechen"])
    return rnd.choice(["sprechen", "erklaeren", "sprechen", "zeigen"])


def plane_einstellungen(dauer: float, sprecher: str, rnd: random.Random, laenge=(1.6, 2.8)):
    """Schnelle Schnitte (wie in Kurzvideos): alle ~2 s eine neue Einstellung."""
    pool = EINST_SPRECHER if sprecher in HAUPTFIGUREN else EINST_ERZAEHLER
    out, t, letzte = [], 0.0, None
    while t < dauer - 0.3:
        d = min(rnd.uniform(*laenge), dauer - t)
        if dauer - (t + d) < 0.9:
            d = dauer - t
        art = rnd.choice([p for p in pool if p != letzte])
        out.append((t, t + d, art, rnd.random()))
        letzte, t = art, t + d
    return out
