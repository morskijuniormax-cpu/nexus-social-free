"""Body and clothes of the generation-2 figures: neck, inner top (hoodie or sweater), open winter jacket,
sleeves, trousers, shoes, hands with fingers (or gloves), scarf, headphones. All parts are skinned to the
skeleton (skelett.py) so elbows, knees, wrists and fingers bend smoothly.
"""
import math

import numpy as np

from .geo import Teil, rohr, ellipsoid, kette_gewichte, rahmen
from .mathe import norm, glatt

FINGER = ("d", "z", "m", "r", "k")


def _sx(s):
    return -1.0 if s == "R" else 1.0


# torso surface of the inner top (hoodie / sweater) at height z (f = 1): half width, front, back, y centre
_TORSO = np.array([
    [0.800, 0.150, 0.097, 0.100, 0.010],
    [0.860, 0.157, 0.099, 0.103, 0.010],
    [0.950, 0.153, 0.096, 0.099, 0.010],
    [1.050, 0.148, 0.093, 0.095, 0.008],
    [1.150, 0.158, 0.101, 0.099, 0.006],
    [1.240, 0.168, 0.107, 0.101, 0.004],
    [1.320, 0.172, 0.103, 0.097, 0.006],
    [1.380, 0.170, 0.093, 0.089, 0.010],
    [1.420, 0.158, 0.079, 0.079, 0.014],
    [1.450, 0.122, 0.066, 0.067, 0.018],
    [1.470, 0.080, 0.057, 0.058, 0.020],
    [1.490, 0.062, 0.051, 0.053, 0.020],
])


def torso_profil(z, f=1.0, breite=1.0):
    t = _TORSO
    zz = z / f
    W, F, B, y0 = (float(np.interp(zz, t[:, 0], t[:, i])) for i in (1, 2, 3, 4))
    return W * f * breite, F * f, B * f, y0 * f


def _ring_punkt(W, F, B, y0, t, quad=2.6):
    """Superellipse cross-section (a bit boxier than an ellipse, like a torso)."""
    s, c = math.sin(t), math.cos(t)
    e = 2.0 / quad
    x = W * math.copysign(abs(s) ** e, s)
    y = y0 - (F if c > 0 else B) * math.copysign(abs(c) ** e, c)
    return x, y


def mantel(zs, profil_fn, n=56, offen=None, quad=2.6):
    """Torso-like shell from rings at heights zs. offen(z) = half angle of the front opening (rad) or None.
    Angles are measured from the front (-Y). Returns V, F, ring index, angle."""
    V, ring, angs = [], [], []
    for k, z in enumerate(zs):
        W, F, B, y0 = profil_fn(z)
        if offen is None:
            ts = [2 * math.pi * j / n for j in range(n)]
        else:
            a = offen(z)
            ts = [a + (2 * math.pi - 2 * a) * j / (n - 1) for j in range(n)]
        for t in ts:
            x, y = _ring_punkt(W, F, B, y0, t, quad)
            V.append((x, y, z))
            ring.append(k)
            angs.append(t)
    F_ = []
    for k in range(len(zs) - 1):
        for j in range(n if offen is None else n - 1):
            a, b = k * n + j, k * n + (j + 1) % n
            F_.append((a, b, b + n, a + n))
    return np.array(V), F_, np.array(ring), np.array(angs)


def _z_gewichte(V, prop, extra_seiten=True):
    """Torso weights by height (pelvis / lower spine / chest), clavicles and thighs near the hem."""
    I = prop.index
    f = prop.f
    out = []
    for x, y, z in V:
        ws = {}
        zb, zw, zc = 0.98 * f, 1.16 * f, 1.36 * f
        if z < zb - 0.05 * f:
            ws[I["becken"]] = 1.0
        elif z < zb + 0.05 * f:
            w = glatt((z - (zb - 0.05 * f)) / (0.1 * f))
            ws[I["becken"]] = 1 - w; ws[I["wirbel"]] = w
        elif z < zw - 0.06 * f:
            ws[I["wirbel"]] = 1.0
        elif z < zw + 0.06 * f:
            w = glatt((z - (zw - 0.06 * f)) / (0.12 * f))
            ws[I["wirbel"]] = 1 - w; ws[I["brust"]] = w
        else:
            ws[I["brust"]] = 1.0
        if z > zc and abs(x) > 0.05 * f:
            s = "L" if x > 0 else "R"
            w = glatt((z - zc) / (0.06 * f)) * glatt((abs(x) - 0.05 * f) / (0.08 * f)) * 0.55
            ws = {k: v * (1 - w) for k, v in ws.items()}
            ws[I["schulter" + s]] = ws.get(I["schulter" + s], 0) + w
            if abs(x) > 0.15 * f:
                w2 = glatt((abs(x) - 0.15 * f) / (0.04 * f)) * glatt((z - 1.37 * f) / (0.04 * f)) * 0.45
                ws = {k: v * (1 - w2) for k, v in ws.items()}
                ws[I["oberarm" + s]] = ws.get(I["oberarm" + s], 0) + w2
        if extra_seiten and z < 0.93 * f:
            s = "L" if x > 0 else "R"
            w = glatt((0.93 * f - z) / (0.12 * f)) * 0.4 * glatt(abs(x) / (0.06 * f))
            ws = {k: v * (1 - w) for k, v in ws.items()}
            ws[I["oberschenkel" + s]] = ws.get(I["oberschenkel" + s], 0) + w
        out.append(list(ws.items()))
    return out


class Koerper:
    def __init__(self, prop, look, name, extras):
        self.prop = prop
        self.look = look
        self.name = name
        self.extras = set(extras)
        self.teile = []
        f = prop.f
        self.f = f
        self._hals()
        self._oberteil()
        if "jacke" in self.extras:
            self._jacke()
        else:
            self._aermel("oberteil", 0.0)
        self._hose()
        self._schuhe()
        self._haende()
        if "schal" in self.extras:
            self._schal()
        if "kopfhoerer" in self.extras:
            self._kopfhoerer()

    def add(self, t):
        self.teile.append(t)
        return t

    # ------------------------------------------------------------------------------------------- neck
    def _hals(self):
        P, f = self.prop.P, self.f
        kopf = P["kopf"]
        pts = [P["hals"] + np.array([0, -0.004, -0.06 * f]), P["hals"] + np.array([0, -0.002, 0.0]),
               kopf + np.array([0, -0.004, -0.012]), kopf + np.array([0, -0.010, 0.040 * self.prop.kf])]
        V, F, ring, _ = rohr(np.array(pts), np.array([0.050, 0.051, 0.047, 0.040]) * f ** 0.5,
                             np.array([0.053, 0.054, 0.050, 0.045]) * f ** 0.5, n=20, vor=[0, -1.0, 0], kappe=(False, False))
        t = self.add(Teil(f"Hals_{self.name}", V, F, "haut"))
        I = self.prop.index
        ws = []
        for v in V:
            z = v[2]
            if z < P["hals"][2] - 0.02 * f:
                ws.append([(I["brust"], 1.0)])
            elif z < P["kopf"][2]:
                w = glatt((z - (P["hals"][2] - 0.02 * f)) / (P["kopf"][2] - P["hals"][2] + 0.02 * f))
                ws.append([(I["brust"], max(0, 0.5 - w)), (I["hals"], 1 - abs(w - 0.5)), (I["kopf"], max(0, w - 0.5))])
            else:
                ws.append([(I["hals"], 0.25), (I["kopf"], 0.75)])
        t.setze_gewichte(ws)

    # ------------------------------------------------------------------------------------------- tops
    def _oberteil(self):
        f = self.f
        hoodie = "hoodie" in self.extras
        zs = list(np.linspace(0.845 * f, 1.488 * f, 30))
        V, F, ring, ang = mantel(zs, lambda z: torso_profil(z, f), n=56)
        t = self.add(Teil(f"Oberteil_{self.name}", V, F, "oberteil"))
        t.setze_gewichte(_z_gewichte(V, self.prop))
        t.solid = 0.006
        # rib hem and collar
        for z0, name in ((0.845 * f, "Bund"), (1.482 * f, "Kragen")):
            zs2 = [z0 - 0.012 * f, z0 + 0.024 * f] if name == "Bund" else [z0 - 0.006 * f, z0 + 0.016 * f]
            fn = (lambda z: tuple(v * (1.05 if i < 3 else 1.0) for i, v in enumerate(torso_profil(z, f)))) if name == "Bund" else \
                (lambda z: (0.064 * f, 0.054 * f, 0.056 * f, 0.02 * f))
            V2, F2, _, _ = mantel(zs2, fn, n=56)
            t2 = self.add(Teil(f"{name}_{self.name}", V2, F2, "oberteil_bund"))
            t2.setze_gewichte(_z_gewichte(V2, self.prop))
            t2.solid = 0.008
        if hoodie:
            # kangaroo pocket seam and drawstrings
            for sx in (-1, 1):
                pts = np.array([[sx * 0.024 * f, -0.060 * f, 1.47 * f], [sx * 0.026 * f, -0.094 * f, 1.42 * f],
                                [sx * 0.030 * f, -0.106 * f, 1.34 * f], [sx * 0.031 * f, -0.108 * f, 1.285 * f]])
                V2, F2, _, _ = rohr(pts, 0.0032 * f, 0.0032 * f, n=8, kappe=(True, True))
                tk = self.add(Teil(f"Kordel_{self.name}", V2, F2, "kordel"))
                tk.binde(self.prop, "brust")
                V3, F3, _, _ = rohr(np.array([pts[-1], pts[-1] + np.array([0, -0.001, -0.032 * f])]), 0.0042 * f, 0.0042 * f, n=8)
                ta = self.add(Teil(f"Aglet_{self.name}", V3, F3, "metall"))
                ta.binde(self.prop, "brust")
            zs3 = list(np.linspace(0.90 * f, 1.06 * f, 6))
            V4, F4, _, ang4 = mantel(zs3, lambda z: (lambda W, F_, B, y0: (W * 1.012, F_ + 0.004 * f, B, y0))(*torso_profil(z, f)),
                                     n=56, offen=lambda z: 2 * math.pi * 0.42)
            # keep only the front patch (pocket), the "offen" trick builds the back half: rotate by pi
            V4[:, 1] = 2 * torso_profil(1.0 * f, f)[3] - V4[:, 1]
            F4 = [tuple(reversed(q)) for q in F4]
            tp = self.add(Teil(f"Tasche_{self.name}", V4, F4, "oberteil"))
            tp.setze_gewichte(_z_gewichte(V4, self.prop))
            tp.solid = 0.004

    def _jacke(self):
        f = self.f
        zs = list(np.linspace(0.795 * f, 1.505 * f, 34))
        dick = 0.017 * f

        def prof(z):
            W, F, B, y0 = torso_profil(max(z, 0.80 * f), f)
            sauf = glatt((1.0 * f - z) / (0.2 * f)) * 0.010 * f          # slight flare at the hem
            return W + dick + sauf, F + dick + sauf * 0.6, B + dick + sauf * 0.6, y0

        offen = lambda z: 0.30 + 0.28 * glatt((z - 1.22 * f) / (0.26 * f))
        V, F, ring, ang = mantel(zs, prof, n=60, offen=offen)
        t = self.add(Teil(f"Jacke_{self.name}", V, F, "jacke"))
        t.setze_gewichte(_z_gewichte(V, self.prop))
        t.solid = 0.010
        # front zip bands (thicker edge) on both sides of the opening
        for seite in (1, -1):
            pts = []
            for z in zs:
                W, F_, B, y0 = prof(z)
                a = offen(z)
                x, y = _ring_punkt(W, F_, B, y0, a if seite > 0 else 2 * math.pi - a)
                pts.append((x, y, z))
            V2, F2, _, _ = rohr(np.array(pts), 0.0075 * f, 0.0042 * f, n=8, vor=[0, -1.0, 0], kappe=(True, True))
            t2 = self.add(Teil(f"Jackenkante_{self.name}", V2, F2, "jacke_kante"))
            t2.setze_gewichte(_z_gewichte(V2, self.prop))
        # stand-up collar, open at the front
        zs3 = [1.475 * f, 1.505 * f, 1.535 * f]
        V3, F3, _, _ = mantel(zs3, lambda z: (0.078 * f + (z - 1.475 * f) * 0.25, 0.070 * f + (z - 1.475 * f) * 0.35,
                                              0.066 * f, 0.016 * f), n=40, offen=lambda z: 0.55)
        t3 = self.add(Teil(f"Jackenkragen_{self.name}", V3, F3, "jacke"))
        t3.setze_gewichte(_z_gewichte(V3, self.prop))
        t3.solid = 0.009
        self._aermel("jacke", 0.0)

    def _aermel(self, mat, extra):
        P, f, I = self.prop.P, self.f, self.prop.index
        dick = 1.0 if mat == "jacke" else 0.86
        for s in ("R", "L"):
            sx = _sx(s)
            sch, ob, ub, hd = P["schulter" + s], P["oberarm" + s], P["unterarm" + s], P["hand" + s]
            pts = [sch + np.array([sx * 0.06 * f, 0.004, -0.008 * f]), ob + np.array([sx * -0.02 * f, 0, 0.004 * f]),
                   ob + np.array([0, 0, -0.012 * f]),
                   ob + (ub - ob) * 0.5, ub + np.array([0, 0.002, 0.012 * f]), ub + np.array([0, 0.0, -0.012 * f]),
                   ub + (hd - ub) * 0.55, hd + np.array([0, 0, 0.032 * f]), hd + np.array([0, 0, 0.012 * f])]
            ra = np.array([0.048, 0.060, 0.062, 0.057, 0.053, 0.052, 0.050, 0.047, 0.045]) * f * dick
            V, F, ring, _ = rohr(np.array(pts), ra, ra * 0.96, n=20, vor=[0, -1.0, 0], kappe=(True, False))
            t = self.add(Teil(f"Aermel{s}_{self.name}", V, F, mat))
            t.setze_gewichte(kette_gewichte(V, ["schulter" + s, "oberarm" + s, "unterarm" + s, "hand" + s],
                                            P, I, breite=0.035 * f, start_gewicht=("brust", 0.03 * f)))
            t.solid = 0.007
            # cuff (rib)
            c0 = hd + np.array([0, 0, 0.026 * f])
            V2, F2, _, _ = rohr(np.array([c0, hd + np.array([0, 0, 0.004 * f])]), 0.042 * f * dick, 0.040 * f * dick, n=20,
                                kappe=(False, False))
            t2 = self.add(Teil(f"Buendchen{s}_{self.name}", V2, F2, mat + "_bund"))
            t2.setze_gewichte([[(I["unterarm" + s], 0.75), (I["hand" + s], 0.25)]] * len(V2))
            t2.solid = 0.006

    # ------------------------------------------------------------------------------------------- legs
    def _hose(self):
        P, f, I = self.prop.P, self.f, self.prop.index
        V, F, _, _ = ellipsoid((0, 0.006, 0.905 * f), (0.150 * f, 0.097 * f, 0.075 * f), nu=32, nv=14)
        t = self.add(Teil(f"Hosenbund_{self.name}", V, F, "hose"))
        ws = []
        for x, y, z in V:
            s = "L" if x > 0 else "R"
            w = glatt((0.92 * f - z) / (0.07 * f)) * glatt((abs(x) - 0.02 * f) / (0.05 * f)) * 0.6
            ws.append([(I["becken"], 1 - w), (I["oberschenkel" + s], w)])
        t.setze_gewichte(ws)
        for s in ("R", "L"):
            sx = _sx(s)
            h, k, a = P["oberschenkel" + s], P["unterschenkel" + s], P["fuss" + s]
            pts = [h + np.array([sx * -0.01 * f, 0, 0.035 * f]), h, h + (k - h) * 0.35, h + (k - h) * 0.75,
                   k + np.array([0, 0, 0.02 * f]), k + np.array([0, 0.004, -0.03 * f]), k + (a - k) * 0.45,
                   k + (a - k) * 0.82, a + np.array([0, 0.002, -0.012 * f]), a + np.array([0, 0.004, -0.032 * f])]
            ra = np.array([0.074, 0.076, 0.071, 0.061, 0.056, 0.055, 0.054, 0.050, 0.051, 0.054]) * f
            rb = ra * np.array([1.0, 1.02, 1.02, 1.0, 0.98, 0.98, 1.04, 1.0, 1.02, 1.06])
            V, F, ring, _ = rohr(np.array(pts), ra, rb, n=20, vor=[0, -1.0, 0], kappe=(True, False))
            t = self.add(Teil(f"Hosenbein{s}_{self.name}", V, F, "hose"))
            t.setze_gewichte(kette_gewichte(V, ["oberschenkel" + s, "unterschenkel" + s, "fuss" + s, "zehen" + s],
                                            P, I, breite=0.045 * f, start_gewicht=("becken", 0.05 * f)))
            t.solid = 0.006

    def _schuhe(self):
        P, f, I = self.prop.P, self.f, self.prop.index
        for s in ("R", "L"):
            sx = _sx(s)
            a = P["fuss" + s]
            x0 = a[0]
            L = 0.278 * f
            ferse_y = 0.072 * f
            n = 14
            ys = np.linspace(ferse_y, ferse_y - L, n)
            pts, ra, rb = [], [], []
            for i, y in enumerate(ys):
                u = i / (n - 1)
                hoehe = float(np.interp(u, [0, 0.12, 0.35, 0.55, 0.75, 0.9, 1.0], [0.092, 0.098, 0.088, 0.072, 0.058, 0.048, 0.036])) * f
                breite = float(np.interp(u, [0, 0.15, 0.45, 0.7, 0.88, 1.0], [0.036, 0.042, 0.048, 0.052, 0.046, 0.030])) * f
                xo = sx * float(np.interp(u, [0, 0.5, 1.0], [0.0, 0.004, -0.006])) * f
                pts.append((x0 + xo, y, 0.022 * f + hoehe / 2))
                ra.append(hoehe / 2)
                rb.append(breite)
            prof = lambda k, t: 1.0 / ((abs(math.cos(t)) ** 3.2 + abs(math.sin(t)) ** 3.2) ** (1 / 3.2))
            V, F, ring, ang = rohr(np.array(pts), np.array(ra), np.array(rb), n=20, vor=[0, 0, 1.0], profil=prof,
                                   kappe=(True, True), kappe_tiefe=0.45)
            # flatten the bottom onto the sole and open a collar at the ankle
            V[:, 2] = np.maximum(V[:, 2], 0.022 * f)
            t = self.add(Teil(f"Schuh{s}_{self.name}", V, F, "schuh"))
            self._fuss_gewichte(t, V, s)
            # sole
            pts2 = [(p[0], p[1], 0.0125 * f) for p in pts]
            V2, F2, _, _ = rohr(np.array(pts2), np.full(n, 0.0128 * f), np.array(rb) * 1.06 + 0.002, n=20, vor=[0, 0, 1.0],
                                profil=lambda k, t: 1.0 / ((abs(math.cos(t)) ** 5 + abs(math.sin(t)) ** 5) ** 0.2),
                                kappe=(True, True), kappe_tiefe=0.35)
            V2[:, 2] = np.maximum(V2[:, 2], 0.0)
            t2 = self.add(Teil(f"Sohle{s}_{self.name}", V2, F2, "sohle"))
            self._fuss_gewichte(t2, V2, s)
            # laces
            for i in range(4):
                y = ferse_y - L * (0.40 + 0.08 * i)
                u = 0.40 + 0.08 * i
                hoehe = float(np.interp(u, [0, 0.12, 0.35, 0.55, 0.75, 0.9, 1.0], [0.092, 0.098, 0.088, 0.072, 0.058, 0.048, 0.036])) * f
                zt = 0.022 * f + hoehe + 0.002
                V3, F3, _, _ = rohr(np.array([(x0 - 0.020 * f, y, zt - 0.004), (x0, y - 0.004, zt + 0.001), (x0 + 0.020 * f, y, zt - 0.004)]),
                                    0.0028 * f, 0.0018 * f, n=6, kappe=(True, True))
                t3 = self.add(Teil(f"Schnuersenkel{s}_{self.name}", V3, F3, "schnuersenkel"))
                self._fuss_gewichte(t3, V3, s)

    def _fuss_gewichte(self, t, V, s):
        I, P = self.prop.index, self.prop.P
        yb = P["zehen" + s][1]
        ws = []
        for x, y, z in V:
            w = glatt((yb + 0.015 - y) / 0.03)
            ws.append([(I["fuss" + s], 1 - w), (I["zehen" + s], w)])
        t.setze_gewichte(ws)

    # ------------------------------------------------------------------------------------------- hands
    def _haende(self):
        P, f, I = self.prop.P, self.f, self.prop.index
        handschuh = "handschuhe" in self.extras
        mat = "handschuh" if handschuh else "haut"
        dick = 1.12 if handschuh else 1.0
        for s in ("R", "L"):
            sx = _sx(s)
            w = P["hand" + s]
            # palm: from the wrist to the knuckles, wide along Y (knuckle line), thin along X
            pts = [w + np.array([0, 0.0, 0.012 * f]), w + np.array([sx * -0.002, -0.002, -0.025 * f]),
                   w + np.array([sx * -0.004, -0.002, -0.060 * f]), w + np.array([sx * -0.004, 0.0, -0.088 * f])]
            ra = np.array([0.0165, 0.0170, 0.0158, 0.0130]) * f * dick
            rb = np.array([0.0275, 0.0385, 0.0430, 0.0425]) * f * dick
            V, F, ring, _ = rohr(np.array(pts), ra, rb, n=16, vor=[sx * 1.0, 0, 0],
                                 profil=lambda k, t: 1.0 / ((abs(math.cos(t)) ** 2.6 + abs(math.sin(t)) ** 2.6) ** (1 / 2.6)),
                                 kappe=(False, True), kappe_tiefe=0.35)
            th = self.add(Teil(f"Hand{s}_{self.name}", V, F, mat))
            ws = []
            for v in V:
                d = (w[2] - v[2])
                a = glatt((0.012 * f - d) / 0.03)
                ws.append([(I["unterarm" + s], a * 0.5), (I["hand" + s], 1 - a * 0.5)])
            th.setze_gewichte(ws)
            radien = {"d": (0.0118, 0.0100, 0.0090, 0.0080), "z": (0.0090, 0.0082, 0.0074, 0.0064),
                      "m": (0.0093, 0.0085, 0.0076, 0.0066), "r": (0.0088, 0.0080, 0.0072, 0.0063),
                      "k": (0.0077, 0.0070, 0.0063, 0.0056)}
            for fi in FINGER:
                j = [P[f"{fi}{i}{s}"] for i in (1, 2, 3, 4)]
                if fi == "d":
                    start = j[0] + (j[0] - j[1]) * 0.1
                else:
                    start = j[0] + (j[0] - j[1]) * 0.35
                pts = [start, j[0], (j[0] + j[1]) / 2, j[1], (j[1] + j[2]) / 2, j[2], (j[2] + j[3]) / 2, j[3]]
                r = radien[fi]
                ra = np.array([r[0], r[0], (r[0] + r[1]) / 2 * 0.96, r[1], (r[1] + r[2]) / 2 * 0.95, r[2], r[3] * 0.98, r[3]]) * f * dick
                V, F, ring, _ = rohr(np.array(pts), ra * 0.86, ra, n=10, vor=[sx * 1.0, 0, 0], kappe=(False, True), kappe_tiefe=0.9)
                tf = self.add(Teil(f"Finger{fi}{s}_{self.name}", V, F, mat))
                tf.setze_gewichte(kette_gewichte(V, ["hand" + s, f"{fi}1{s}", f"{fi}2{s}", f"{fi}3{s}"],
                                                 {**P, "hand" + s: start}, I, breite=0.006 * f))
                if not handschuh:
                    # nail on the back of the last segment (+X for the left hand)
                    d = norm(j[3] - j[2])
                    back = norm(np.array([sx, 0, 0]) - d * np.dot([sx, 0, 0], d))
                    c = j[3] - d * 0.007 * f + back * r[3] * f * 0.78
                    Vn, Fn, _, _ = ellipsoid((0, 0, 0), (0.0052 * f * (r[3] / 0.0064), 0.0017 * f, 0.0068 * f), nu=10, nv=8)
                    # orient: local z along finger, local y along back normal
                    side = np.cross(d, back)
                    M = np.column_stack([side, back, d])
                    Vn = Vn @ M.T + c
                    tn = self.add(Teil(f"Nagel{fi}{s}_{self.name}", Vn, Fn, "nagel"))
                    tn.binde(self.prop, f"{fi}3{s}")

    # ------------------------------------------------------------------------------------------- accessories
    def _schal(self):
        P, f, I = self.prop.P, self.f, self.prop.index
        zc = 1.468 * f
        pts = []
        for i in range(25):
            a = 2 * math.pi * i / 24
            pts.append((0.084 * f * math.sin(a), 0.016 * f - 0.077 * f * math.cos(a), zc + 0.006 * f * math.cos(a)))
        V, F, _, _ = rohr(np.array(pts[:-1] + [pts[0]]), 0.027 * f, 0.022 * f, n=14, vor=[0, 0, 1.0], kappe=(False, False))
        t = self.add(Teil(f"Schal_{self.name}", V, F, "schal"))
        t.setze_gewichte([[(I["brust"], 0.7), (I["hals"], 0.3)]] * len(V))
        # hanging end at the front left of the figure
        pts = np.array([(0.030 * f, -0.080 * f, zc - 0.004), (0.046 * f, -0.104 * f, zc - 0.07 * f),
                        (0.054 * f, -0.116 * f, zc - 0.16 * f), (0.058 * f, -0.118 * f, zc - 0.25 * f)])
        V, F, _, _ = rohr(pts, 0.010 * f, 0.040 * f, n=12, vor=[0, -1.0, 0], kappe=(True, True), kappe_tiefe=0.3)
        t = self.add(Teil(f"Schalende_{self.name}", V, F, "schal"))
        t.binde(self.prop, "brust")

    def _kopfhoerer(self):
        P, f = self.prop.P, self.f
        zc = 1.50 * f
        pts = [(-0.075 * f, -0.02 * f, zc + 0.01), (-0.06 * f, 0.05 * f, zc + 0.02), (0, 0.085 * f, zc + 0.025),
               (0.06 * f, 0.05 * f, zc + 0.02), (0.075 * f, -0.02 * f, zc + 0.01)]
        V, F, _, _ = rohr(np.array(pts), 0.006 * f, 0.012 * f, n=10, vor=[0, 0, 1.0], kappe=(True, True))
        t = self.add(Teil(f"Kopfhoererbuegel_{self.name}", V, F, "kopfhoerer"))
        t.binde(self.prop, "brust")
        for sx in (-1, 1):
            V, F, _, _ = ellipsoid((sx * 0.082 * f, -0.03 * f, zc - 0.005), (0.016 * f, 0.034 * f, 0.034 * f), nu=20, nv=12)
            t = self.add(Teil(f"Kopfhoerermuschel_{self.name}", V, F, "kopfhoerer"))
            t.binde(self.prop, "brust")
