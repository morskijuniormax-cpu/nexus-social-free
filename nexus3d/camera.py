"""Kamerasystem: plant Einstellungen (Totale, Halbnahe, Nah, Über-die-Schulter, Fahrten)
und prüft rechnerisch, ob die Hauptfiguren im Bild sind (keine abgeschnittenen Köpfe).

Kamera-Konvention wie Blender: Sensorbreite 36 mm, bei 9:16 auf die Höhe angewendet.
"""
from __future__ import annotations

import math

from .rig import head_height, total_height

SENSOR = 36.0
ASPECT = 9 / 16   # Breite / Höhe


def _sub(a, b):
    return [a[i] - b[i] for i in range(3)]


def _add(a, b):
    return [a[i] + b[i] for i in range(3)]


def _mul(a, k):
    return [x * k for x in a]


def _norm(a):
    l = math.sqrt(sum(x * x for x in a)) or 1.0
    return [x / l for x in a]


def _cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def _dot(a, b):
    return sum(a[i] * b[i] for i in range(3))


def _rot2(v, deg):
    r = math.radians(deg)
    return [v[0] * math.cos(r) - v[1] * math.sin(r), v[0] * math.sin(r) + v[1] * math.cos(r)]


def project(cam_loc, target, lens, point):
    """Projiziert einen Weltpunkt; Rückgabe (u, v) in [-1, 1] wenn sichtbar, sonst None/außerhalb."""
    fwd = _norm(_sub(target, cam_loc))
    right = _norm(_cross(fwd, [0, 0, 1]))
    up = _cross(right, fwd)
    d = _sub(point, cam_loc)
    z = _dot(d, fwd)
    if z <= 0.05:
        return None
    half_h = (SENSOR / 2) / lens          # tan(vertikaler Halbwinkel) – Sensor auf Höhe
    half_w = half_h * ASPECT
    return (_dot(d, right) / z / half_w, _dot(d, up) / z / half_h)


class CameraPlanner:
    def __init__(self, chars: dict, positions, yaws, room: dict):
        """chars: cid -> traits (height); positions(cid, f) -> [x, y]; yaws(cid, f) -> Grad."""
        self.chars = chars
        self.pos = positions
        self.yaw = yaws
        self.room = room

    def head(self, cid, f, extra=0.0):
        p = self.pos(cid, f)
        s = self.chars[cid]["height"]
        z = head_height(s) - self.chars[cid].get("sit_drop", lambda f: 0)(f)
        return [p[0], p[1], z + extra]

    def mid(self, cids, f):
        ps = [self.pos(c, f) for c in cids]
        return [sum(p[0] for p in ps) / len(ps), sum(p[1] for p in ps) / len(ps)]

    def other(self, cid):
        for c in self.chars:
            if c != cid:
                return c
        return cid

    # ------------------------------------------------------------------ Einstellungen
    def shot(self, spec: dict, f0: int, f1: int, cast: list[str]) -> dict:
        kind = spec.get("shot", "medium")
        on = spec.get("on") or (cast[0] if cast else None)
        lens0 = lens1 = 35.0
        if kind in ("establish", "wide"):
            # Totale: fährt seitlich mit der Gruppe mit (Truck), Abstand nach größter Ausdehnung
            def spread(ff):
                xs = [self.pos(c, ff)[0] for c in cast]
                return (max(xs) - min(xs)) if len(xs) > 1 else 0.8
            c0, c1 = self.mid(cast, f0), self.mid(cast, f1)
            # begrenzt, damit die Figuren im Hochformat nicht winzig werden
            dist = min(6.2, max(4.4, 1.2 + max(spread(f0), spread(f1)) * 1.45))
            room_y = self.room.get("front_y", -0.4)
            z = 1.45 if kind == "establish" else 1.3
            loc0 = [c0[0], room_y - dist, z]
            loc1 = [c1[0], room_y - dist, z]
            tgt0 = [c0[0], c0[1] + 0.3, 0.6]
            tgt1 = [c1[0], c1[1] + 0.3, 0.6]
            if kind == "establish":
                loc1 = [loc1[0] + 0.2, loc1[1] + 0.8, z - 0.2]
            ox = self.room["origin"][0]
            half = self.room.get("size", [7, 5])[0] / 2 - 0.7
            for L in (loc0, loc1):
                # zur Raummitte hin versetzt: so verdeckt keine Seitenwand Türen und Abgänge
                L[0] = ox + (L[0] - ox) * 0.45
                L[0] = max(ox - half, min(ox + half, L[0]))
            lens0 = lens1 = 24.0
        elif kind == "two":
            a, b = cast[0], cast[1] if len(cast) > 1 else cast[0]
            pa, pb = self.pos(a, f0), self.pos(b, f0)
            m = [(pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2]
            d = [pb[0] - pa[0], pb[1] - pa[1]]
            perp = _norm([-d[1], d[0], 0])
            if perp[1] > 0:          # Kamera immer von der offenen Raumseite (vorne, -Y)
                perp = _mul(perp, -1)
            dist = max(2.4, math.hypot(*d) * 1.6 + 1.6)
            loc0 = [m[0] + perp[0] * dist, m[1] + perp[1] * dist, 1.05]
            tgt0 = [m[0], m[1], 0.62]
            loc1 = [loc0[0] + perp[0] * -0.25, loc0[1] + perp[1] * -0.25, loc0[2]]
            tgt1 = tgt0
            lens0 = lens1 = 30.0
        elif kind == "ots":
            a, b = spec["from"], spec["to"]
            ha, hb = self.head(a, f0), self.head(b, f0)
            d = _norm([hb[0] - ha[0], hb[1] - ha[1], 0])
            side = [-d[1], d[0], 0]
            if side[1] > 0:
                side = _mul(side, -1)
            loc0 = [ha[0] - d[0] * 0.75 + side[0] * 0.42, ha[1] - d[1] * 0.75 + side[1] * 0.42, ha[2] + 0.12]
            tgt0 = [hb[0], hb[1], hb[2] - 0.12]
            loc1 = _add(loc0, _mul(_norm(_sub(tgt0, loc0)), 0.15))
            tgt1 = tgt0
            lens0 = lens1 = 34.0
        elif kind in ("close", "extreme_close", "medium"):
            # Kamera vor das Gesicht der Figur (ihre Blickrichtung), leicht seitlich versetzt
            fm = (f0 + f1) // 2
            h = self.head(on, fm)
            yaw = math.radians(self.yaw(on, fm)) if self.yaw else 0.0
            fwd = [math.sin(yaw), -math.cos(yaw)]
            dist = {"close": 1.25, "extreme_close": 0.95, "medium": 1.9}[kind]
            base = {"close": 24, "extreme_close": 30, "medium": 26}[kind]
            # Seite: zur offenen Raumseite (vorne, −Y), weg von Möbeln an der Rückwand.
            # Zusätzlich Abstand zu allen anderen Figuren halten (Kamera nie in einem Kopf).
            others = [self.pos(c, fm) for c in self.chars if c != on]
            best = None
            for extra in (0, 15, 30, 45, 60):
                for sgn in (1, -1):
                    d2 = _rot2(fwd, sgn * (base + extra))
                    cam = [h[0] + d2[0] * dist, h[1] + d2[1] * dist]
                    clear = min([math.dist(cam, o) for o in others] or [9])
                    score = (clear >= 0.6, -extra, -cam[1])
                    if best is None or score > best[0]:
                        best = (score, d2)
                if best and best[0][0]:
                    break
            dd = best[1]
            s = self.chars[on]["height"]
            zoff = {"close": 0.0, "extreme_close": -0.03 * s, "medium": -0.2 * s}[kind]
            loc0 = [h[0] + dd[0] * dist, h[1] + dd[1] * dist, h[2] + 0.05]
            tgt0 = [h[0], h[1], h[2] + zoff]
            loc1, tgt1 = list(loc0), list(tgt0)
            lens0 = lens1 = {"close": 42.0, "extreme_close": 40.0, "medium": 34.0}[kind]
        elif kind == "insert_bowl":
            bowl = self.room["props"]["bowl"]
            h = self.head(on, f0)
            # Blick über den Napf hinweg ins Gesicht der Figur
            # seitlich auf Napf und Gesicht (Kamera frei im Raum, nicht in der Arbeitsplatte)
            tgt0 = [(bowl[0] * 0.5 + h[0] * 0.5), (bowl[1] * 0.5 + h[1] * 0.5), 0.42]
            loc0 = [bowl[0] + 1.25, bowl[1] - 0.15, 0.85]
            loc1, tgt1 = _add(loc0, [-0.15, 0.0, -0.05]), tgt0
            lens0 = lens1 = 30.0
        else:
            raise ValueError(f"Unbekannte Einstellung: {kind}")

        move = spec.get("move")
        ease = "linear"
        if move == "push_in":
            loc1 = _add(loc0, _mul(_sub(tgt0, loc0), 0.22))
        elif move == "punch_in":
            # Groß-Einstellungen nur leicht nachziehen, sonst bleibt nur ein Auge im Bild
            lens1 = lens0 * (1.3 if kind == "extreme_close" else 1.55)
            ease = "punch"
        return dict(kind=kind, on=on, f0=f0, f1=f1, loc0=loc0, loc1=loc1, tgt0=tgt0, tgt1=tgt1,
                    lens0=lens0, lens1=lens1, ease=ease)

    # ------------------------------------------------------------------ Prüfung
    def check(self, shot: dict, f: int, cids: list[str]) -> list[str]:
        """Liefert Warnungen, wenn ein Hauptkopf außerhalb des Bildes liegt."""
        u = (f - shot["f0"]) / max(1, shot["f1"] - shot["f0"])
        loc = [shot["loc0"][i] + (shot["loc1"][i] - shot["loc0"][i]) * u for i in range(3)]
        tgt = [shot["tgt0"][i] + (shot["tgt1"][i] - shot["tgt0"][i]) * u for i in range(3)]
        lens = shot["lens0"] + (shot["lens1"] - shot["lens0"]) * min(1, u * 5 if shot["ease"] == "punch" else u)
        warn = []
        for c in cids:
            p = project(loc, tgt, lens, self.head(c, f))
            if p is None or abs(p[0]) > 1.0 or abs(p[1]) > 1.0:
                warn.append(f"{shot['kind']}@{f}: Kopf von {c} außerhalb des Bildes ({p})")
        return warn
