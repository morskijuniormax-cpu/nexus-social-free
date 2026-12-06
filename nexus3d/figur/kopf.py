"""Head of the generation-2 figures: one continuous skin mesh (ring grid) with real eye openings and a real mouth
opening, procedural eyelids that wrap over the eyeballs, lips with a jaw, blend shapes for speech and emotion,
teeth, tongue, mouth cavity, ears, eyelashes and eyebrows.

Head-local units are metres for head factor 1 (Nex). Origin = head centre, front = -Y, left of the figure = +X.
"""
import math

import numpy as np

from .geo import Teil, rohr, ellipsoid
from .mathe import norm, glatt

# ------------------------------------------------------------------------------------------------ constants
Z_TOP, Z_BOT = 0.131, -0.1175
EYE_X, EYE_Y, EYE_Z = 0.0315, -0.0725, 0.0055
R_EYE = 0.0139
R_LID = R_EYE + 0.0009
Z_MUND = -0.0655
X_ECKE = 0.0245
KIEFER_PIVOT = np.array([0.0, 0.006, -0.088])
OFFSET = np.array([0.0, -0.018, 0.100])           # head centre relative to the head joint (x head factor)


def _cr(xs, ys, x):
    return float(np.interp(x, xs, ys))


_TAB = np.array([
    # z,      W,      F,      B,      y0
    [0.020, 0.0800, 0.0990, 0.1070, 0.002],
    [0.000, 0.0795, 0.0975, 0.1050, 0.000],
    [-0.020, 0.0780, 0.0958, 0.0990, -0.002],
    [-0.040, 0.0742, 0.0943, 0.0900, -0.004],
    [-0.055, 0.0702, 0.0936, 0.0790, -0.006],
    [-0.069, 0.0655, 0.0922, 0.0640, -0.010],
    [-0.082, 0.0598, 0.0886, 0.0470, -0.015],
    [-0.094, 0.0520, 0.0818, 0.0300, -0.022],
    [-0.1035, 0.0412, 0.0708, 0.0170, -0.030],
    [-0.1110, 0.0280, 0.0550, 0.0070, -0.037],
    [-0.1155, 0.0125, 0.0345, 0.0012, -0.042],
])


def profil(z, fp=None):
    """Half width W, front depth F, back depth B and centre offset y0 of the base head at height z.
    fp: face parameters (kiefer = width of the lower face)."""
    if fp and z < 0.0:
        W, F, B, y0 = profil(z)
        k = 1 + (fp.get("kiefer", 1.0) - 1) * glatt(-z / 0.07)
        return W * k, F, B, y0
    if z >= 0.020:
        u = min(1.0, (z - 0.020) / (Z_TOP - 0.020))
        s = math.sqrt(max(0.0, 1 - u * u))
        return 0.0800 * s, 0.0990 * s ** 0.92, 0.1070 * s ** 1.05, 0.002 + 0.005 * u
    t = _TAB[::-1]
    return tuple(_cr(t[:, 0], t[:, i], z) for i in (1, 2, 3, 4))


def g2(x, z, x0, z0, sx, sz):
    return math.exp(-((x - x0) / sx) ** 2 - ((z - z0) / sz) ** 2)


def lippe_oben(x, fp=None):
    """Height of the upper lip (vermilion border above the meeting line), with cupid's bow."""
    if fp:
        return lippe_oben(x) * fp.get("lippen", 1.0)
    a = abs(x) / X_ECKE
    if a >= 1:
        return 0.0
    h = 0.0068 * (1 - a * a) ** 0.6
    h += 0.0011 * math.exp(-((abs(x) - 0.0062) / 0.0036) ** 2) - 0.0008 * math.exp(-(x / 0.0024) ** 2)
    return max(0.0, h)


def lippe_unten(x, fp=None):
    if fp:
        return lippe_unten(x) * fp.get("lippen", 1.0) ** 1.2
    a = abs(x) / X_ECKE
    if a >= 1:
        return 0.0
    return 0.0094 * (1 - a * a) ** 0.72


def relief(x, z, front, fp=None):
    """Facial relief (m, outward) on top of the base head; front = cos(theta) > 0 on the face.
    fp: face parameters per figure (nase, nase_breite, kinn, wangen, lippen, brauenbogen)."""
    if front <= 0:
        return 0.0
    fp = fp or {}
    na, nb, ki, wa, li = (fp.get(k, 1.0) for k in ("nase", "nase_breite", "kinn", "wangen", "lippen"))
    ax = abs(x)
    d = 0.0
    d += 0.0036 * fp.get("stirnwulst", 1.0) * g2(ax, z, 0.030, 0.0165, 0.034, 0.0075)           # brow ridge
    d += 0.0016 * g2(x, z, 0.0, 0.013, 0.012, 0.008)                # glabella
    d -= 0.0058 * g2(ax, z, EYE_X, EYE_Z - 0.001, 0.0175, 0.0125)   # eye sockets
    # nose: bridge to tip, width grows toward the tip
    if -0.050 < z < 0.016:
        nz = np.interp(z, [-0.050, -0.045, -0.040, -0.034, -0.024, -0.012, 0.0, 0.010, 0.016],
                       [0.0, 0.011, 0.0205, 0.0236, 0.0186, 0.0124, 0.0072, 0.0032, 0.0])
        sx = np.interp(z, [-0.05, -0.034, -0.012, 0.0, 0.016], [0.0085, 0.0098, 0.0078, 0.0068, 0.0075])
        d += float(nz) * na * math.exp(-(x / (float(sx) * nb)) ** 2)
    d += 0.0068 * nb * g2(ax, z, 0.0133 * nb, -0.0405, 0.0064 * nb, 0.0056)        # alar wings
    d -= 0.0026 * g2(ax, z, 0.0068 * nb, -0.0448, 0.0030, 0.0021)        # nostrils (pushed in)
    d += 0.0042 * wa * g2(ax, z, 0.041, -0.030, 0.019, 0.019) * min(1.0, ax / 0.02)   # cheeks
    d += 0.0058 * g2(x, z, 0.0, -0.066, 0.028, 0.019)                # muzzle
    d -= 0.0009 * g2(x, z, 0.0, -0.053, 0.0024, 0.0055)              # philtrum groove
    d += 0.0005 * g2(ax, z, 0.0034, -0.053, 0.0014, 0.0055)          # philtrum ridges
    d -= 0.0020 * g2(x, z, 0.0, -0.0835, 0.020, 0.0042)              # mentolabial fold
    d += 0.0046 * ki * g2(x, z, 0.0, -0.0995, 0.0175 / ki ** 0.5, 0.0100)             # chin
    d -= 0.0012 * g2(ax, z, 0.030, -0.052, 0.004, 0.012)             # nasolabial hint
    # lips: volume forward, the lips meet in a slightly recessed line
    if ax < X_ECKE:
        hu, hl = lippe_oben(x, fp), lippe_unten(x, fp)
        breite = (1 - (ax / X_ECKE) ** 2) ** 0.5
        if Z_MUND <= z < Z_MUND + hu + 0.0012 and hu > 0:
            q = min(1.0, (z - Z_MUND) / hu)
            d += 0.0036 * li * math.sin(math.pi * min(1.0, q * 0.92 + 0.04)) ** 0.7
        if Z_MUND - hl - 0.0012 < z < Z_MUND and hl > 0:
            q = min(1.0, (Z_MUND - z) / hl)
            d += 0.0046 * li * breite * math.sin(math.pi * min(1.0, q * 0.9 + 0.06)) ** 0.8
    return d


def lippen_maske(x, z, fp=None):
    ax = abs(x)
    if ax >= X_ECKE + 0.001:
        return 0.0
    hu, hl = lippe_oben(x, fp), lippe_unten(x, fp)
    e = 0.0006
    if z >= Z_MUND:
        m = glatt((Z_MUND + hu + e - z) / (2 * e))
    else:
        m = glatt((z - (Z_MUND - hl - e)) / (2 * e))
    return m * glatt((X_ECKE + 0.0008 - ax) / 0.0016)


# ------------------------------------------------------------------------------------------------ the grid
def _z_stufen():
    """Ring heights from the crown down to the chin, dense at eyes and mouth, with ring pairs around the slits."""
    zs = []
    z = Z_TOP - 0.0045

    def schritt(z):
        if z > 0.06:
            return 0.0052
        if z > 0.036:
            return 0.0032
        if z > -0.018:
            return 0.0019
        if z > -0.048:
            return 0.0026
        if z > -0.088:
            return 0.0016
        return 0.003

    while z > Z_BOT + 0.0035:
        zs.append(z)
        z -= schritt(z)
    zs = np.array(zs)
    # snap the slit ring pairs exactly around the eye and mouth lines
    for zl, halb in ((EYE_Z, 0.00095), (Z_MUND, 0.0008)):
        i = int(np.argmin(np.abs(zs - zl)))
        if zs[i] < zl:
            i -= 1
        zs[i], zs[i + 1] = zl + halb, zl - halb
    return zs


def _thetas(n=144, a=0.68):
    t = -1 + 2 * (np.arange(n) + 0.5) / n
    return math.pi * t * (a + (1 - a) * t * t)


class Kopf:
    """Builds the head mesh once; deform(params) returns head-local vertices for a frame."""

    def __init__(self, look, kf=1.0, augen_offen=1.0):
        self.kf = kf
        self.look = look
        self.fp = dict(look.get("gesicht", {}))
        fp = self.fp
        zs = _z_stufen()
        th = _thetas()
        self.zs, self.th = zs, th
        K, N = len(zs), len(th)
        self.K, self.N = K, N
        V = np.zeros((K * N, 3))
        base = np.zeros((K * N, 3))
        self.xz = np.zeros((K * N, 2))
        front = np.zeros(K * N)
        for k, z in enumerate(zs):
            W, F, B, y0 = profil(z, fp)
            for j, t in enumerate(th):
                s, c = math.sin(t), math.cos(t)
                x = W * s
                y = y0 - F * c if c > 0 else y0 - B * c
                p = np.array([x, y, z])
                # outward normal of the ring ellipse
                n = norm(np.array([x / max(W, 1e-6) ** 2, (y - y0) / ((F if c > 0 else B) ** 2), 0.0]) + np.array([0, 0, 1e-9]))
                d = relief(x, z, c, fp)
                base[k * N + j] = p
                V[k * N + j] = p + n * d
                self.xz[k * N + j] = (x, z)
                front[k * N + j] = c
        self.front = front
        # poles
        top = len(V)
        V = np.vstack([V, [[0.0, profil(Z_TOP - 1e-4)[3], Z_TOP]]])
        bot = len(V)
        W, F, B, y0 = profil(Z_BOT + 0.0012)
        V = np.vstack([V, [[0.0, y0 - F * 0.85, Z_BOT]]])
        self.n_grid = K * N
        # ---- slits: eyes (rows e, e+1) and mouth (rows m, m+1)
        self.e = int(np.argmin(np.abs(zs - (EYE_Z + 0.00095))))
        self.m = int(np.argmin(np.abs(zs - (Z_MUND + 0.0008))))
        self.auge_spalten = {}
        for s, sx in (("L", 1.0), ("R", -1.0)):
            xs = V[self.e * N:(self.e + 1) * N, 0]
            cols = [j for j in range(N) if front[self.e * N + j] > 0 and 0.0150 <= sx * xs[j] <= 0.0480]
            self.auge_spalten[s] = (min(cols), max(cols))
        xs = V[self.m * N:(self.m + 1) * N, 0]
        cols = [j for j in range(N) if front[self.m * N + j] > 0 and abs(xs[j]) <= X_ECKE + 1e-4]
        self.mund_spalten = (min(cols), max(cols))
        F_ = []
        loch = set()
        for s in ("L", "R"):
            a, b = self.auge_spalten[s]
            loch |= {(self.e, j) for j in range(a, b)}
        a, b = self.mund_spalten
        loch |= {(self.m, j) for j in range(a, b)}
        for k in range(K - 1):
            for j in range(N):
                if (k, j) in loch:
                    continue
                j2 = (j + 1) % N
                F_.append((k * N + j, k * N + j2, (k + 1) * N + j2, (k + 1) * N + j))
        for j in range(N):
            F_.append((j, top, (j + 1) % N))
            F_.append(((K - 1) * N + (j + 1) % N, bot, (K - 1) * N + j))
        # ---- inner lip tunnel at the mouth: two extra rows behind the lip edges
        a, b = self.mund_spalten
        self.tunnel_oben, self.tunnel_unten = [], []
        extra = []
        for j in range(a, b + 1):
            for oben in (True, False):
                k = self.m if oben else self.m + 1
                p = V[k * N + j].copy()
                extra.append(p)
        base_idx = len(V)
        V = np.vstack([V, np.array(extra)])
        for i, j in enumerate(range(a, b + 1)):
            self.tunnel_oben.append(base_idx + 2 * i)
            self.tunnel_unten.append(base_idx + 2 * i + 1)
        for i in range(b - a):
            j = a + i
            uo, uo2 = self.m * N + j, self.m * N + j + 1
            lo, lo2 = (self.m + 1) * N + j, (self.m + 1) * N + j + 1
            F_.append((uo2, uo, self.tunnel_oben[i], self.tunnel_oben[i + 1]))
            F_.append((lo, lo2, self.tunnel_unten[i + 1], self.tunnel_unten[i]))
        self.V0 = V
        self.F = F_
        self.top, self.bot = top, bot
        n = len(V)
        self.oben = np.zeros(n, dtype=bool)
        self.unten = np.zeros(n, dtype=bool)
        for k in range(K):
            if k <= self.m:
                self.oben[k * N:(k + 1) * N] = True
            else:
                self.unten[k * N:(k + 1) * N] = True
        self.oben[top] = True
        self.unten[bot] = True
        self.oben[self.tunnel_oben] = True
        self.unten[self.tunnel_unten] = True
        self.xz_all = np.vstack([self.xz, [[0, Z_TOP], [0, Z_BOT]], np.array([[V[i, 0], Z_MUND] for i in range(base_idx, n)])])
        self._mund_ruhe()
        self._lid_vorbereiten()
        self.rest = self.deform(self.neutral(augen_offen))
        self._formen()
        self._uv_maske()

    # -------------------------------------------------------------------------------- mouth at rest
    def _mund_ruhe(self):
        N = self.N
        a, b = self.mund_spalten
        V = self.V0
        for j in range(a - 3, b + 4):
            x = V[self.m * N + j, 0]
            w = 1.0 if a <= j <= b else glatt(1 - (min(abs(j - a), abs(j - b))) / 4.0)
            for k in (self.m, self.m + 1):
                i = k * N + j
                V[i, 2] += (Z_MUND - V[i, 2]) * w
                # the meeting line sits a little behind the lip volume
                V[i, 1] += 0.0016 * w * (1 - (abs(x) / X_ECKE) ** 2 if abs(x) < X_ECKE else 0.0)
        for i, j in enumerate(range(a, b + 1)):
            x = V[self.m * N + j, 0]
            tief = 0.0055 * (1 - 0.6 * (abs(x) / X_ECKE) ** 2)
            V[self.tunnel_oben[i]] = V[self.m * N + j] + np.array([0, tief, 0.0016])
            V[self.tunnel_unten[i]] = V[(self.m + 1) * N + j] + np.array([0, tief, -0.0016])

    # -------------------------------------------------------------------------------- eyelids
    def _lid_vorbereiten(self):
        """Index sets and parameters of the procedural lids (upper: rows e-nu..e, lower: e+1..e+1+nl)."""
        N = self.N
        self.nu, self.nl, self.mc = 7, 6, 3
        self.lid = {}
        for s, sx in (("L", 1.0), ("R", -1.0)):
            a, b = self.auge_spalten[s]
            eintraege = []
            x_in, x_out = 0.0150, 0.0480
            for j in range(a - self.mc, b + self.mc + 1):
                if a <= j <= b:
                    x = sx * self.xz[self.e * N + j, 0]
                    h = max(-1.0, min(1.0, (x - x_in) / (x_out - x_in) * 2 - 1))
                    wc = 1.0
                else:
                    h = -1.0 if (j < a) == (sx > 0) else 1.0
                    wc = glatt(1 - (min(abs(j - a), abs(j - b))) / (self.mc + 1.0))
                for r in range(self.nu + 1):
                    eintraege.append((self.e - r, j, h, r / self.nu, True, wc))
                for r in range(self.nl + 1):
                    eintraege.append((self.e + 1 + r, j, h, r / self.nl, False, wc))
            self.lid[s] = eintraege
        self.lid_base = self.V0.copy()

    def _lid_punkt(self, s, h, q, oben, offen_o, offen_u, pitch, yaw):
        sx = 1.0 if s == "L" else -1.0
        E = np.array([sx * EYE_X, EYE_Y, EYE_Z])
        # azimuth across the eye (inner corner less deep than the outer one)
        amax = math.radians(68.0) if h < 0 else math.radians(84.0)
        alpha = h * amax + 0.12 * yaw
        tilt = 0.045 * h                                 # outer corner slightly higher
        form_o = (1 - h * h) ** 0.62 * (1 + 0.12 * h)
        form_u = (1 - h * h) ** 0.85 * (1 - 0.1 * h)
        B_o, B_u = 0.57 * self.fp.get("augen", 1.0), 0.40 * self.fp.get("augen", 1.0) ** 0.5
        beta_l = tilt - B_u * form_u * (0.3 + 0.7 * offen_u) + 0.30 * pitch * form_u
        beta_auf = tilt - 0.3 * B_u * form_u + B_o * form_o + 0.75 * pitch * form_o
        if oben:
            beta_m = beta_l + max(0.0, offen_o) * (beta_auf - beta_l) + 0.004
            beta_c = max(beta_m + 0.08, 0.95)
            beta = beta_m + (beta_c - beta_m) * q
            r = R_LID + 0.0014 * q ** 1.4 + 0.0002
        else:
            beta_m = beta_l
            beta_c = min(beta_m - 0.08, -0.98)
            beta = beta_m + (beta_c - beta_m) * q
            r = R_LID + 0.0005 + 0.0020 * q ** 1.3
        a = alpha * (1 + 0.16 * q)
        extra = 0.0014 * abs(h) ** 4
        p = E + (r + extra) * np.array([sx * math.cos(beta) * math.sin(a), -math.cos(beta) * math.cos(a), math.sin(beta)])
        return p

    def lider(self, V, s, offen_o, offen_u, pitch=0.0, yaw=0.0):
        N = self.N
        for (k, j, h, q, oben, wc) in self.lid[s]:
            i = k * N + j
            p = self._lid_punkt(s, h, q, oben, offen_o, offen_u, pitch, yaw)
            wq = glatt((q - 0.45) / 0.55) if oben else glatt((q - 0.35) / 0.65)
            ziel = p + (self.lid_base[i] - p) * wq
            V[i] = self.lid_base[i] + (ziel - self.lid_base[i]) * wc
        return V

    def lidrand(self, V, s, oben=True):
        N = self.N
        a, b = self.auge_spalten[s]
        k = self.e if oben else self.e + 1
        return np.array([V[k * N + j] for j in range(a, b + 1)])

    # -------------------------------------------------------------------------------- blend shapes
    def _formen(self):
        R = self.rest
        n = len(R)
        x, y, z = R[:, 0], R[:, 1], R[:, 2]
        ax = np.abs(x)
        sgn = np.sign(x)
        wm = np.exp(-(x / 0.036) ** 4 - ((z - Z_MUND) / 0.024) ** 4) * (self.front_all() > 0)
        an_mund = np.exp(-(x / 0.030) ** 4 - ((z - Z_MUND) / 0.014) ** 4) * (self.front_all() > 0)
        ob, un = self.oben.astype(float), self.unten.astype(float)
        ecke = np.clip(ax / X_ECKE, 0, 1.4)
        mitte = np.clip(1 - (ax / X_ECKE) ** 2, 0, 1)
        D = {}
        # jaw: rotate the lower face around the jaw pivot
        wj = un * np.clip(1 - (ax - 0.035) / 0.03, 0, 1) * np.clip((Z_MUND + 0.004 - z) / 0.006, 0, 1) * (self.front_all() > -0.35)
        wj = np.where(un > 0, np.maximum(wj, an_mund * un), 0.0)
        a = math.radians(14.0)
        rel = R - KIEFER_PIVOT
        rot = np.stack([rel[:, 0], rel[:, 1] * math.cos(a) - rel[:, 2] * math.sin(a), rel[:, 1] * math.sin(a) + rel[:, 2] * math.cos(a)], 1)
        dk = (rot + KIEFER_PIVOT - R) * wj[:, None]
        dk[:, 2] += 0.0012 * ob * an_mund * mitte                       # upper lip lifts a little
        dk[:, 0] += -0.0025 * sgn * an_mund * np.clip(ecke, 0, 1) ** 2  # corners come in when the jaw drops
        D["kiefer"] = dk
        d = np.zeros((n, 3))
        d[:, 0] = 0.0045 * sgn * np.clip(ecke, 0, 1) ** 1.5 * wm
        d[:, 1] = 0.0022 * np.clip(ecke, 0, 1) ** 2 * wm
        d[:, 2] += 0.0006 * wm * (ob - un) * mitte
        D["breit"] = d
        d = np.zeros((n, 3))
        d[:, 0] = -0.0058 * sgn * np.clip(ecke, 0, 1) ** 1.2 * wm
        d[:, 1] = -0.0036 * an_mund * mitte ** 0.7
        d[:, 2] = 0.0016 * an_mund * (ob - un) * mitte
        D["rund"] = d
        d = np.zeros((n, 3))
        d[:, 0] = -0.0095 * sgn * np.clip(ecke, 0, 1) ** 1.1 * wm
        d[:, 1] = -0.0068 * an_mund * mitte ** 0.6
        d[:, 2] = 0.0011 * an_mund * (ob - un) * mitte
        D["spitz"] = d
        d = np.zeros((n, 3))
        d[:, 1] = 0.0018 * an_mund * mitte
        d[:, 2] = 0.0006 * an_mund * (un - ob) * mitte
        D["press"] = d
        d = np.zeros((n, 3))
        d[:, 1] = 0.0042 * un * an_mund * mitte
        d[:, 2] = 0.0032 * un * an_mund * mitte + 0.0010 * ob * an_mund * mitte
        D["fv"] = d
        d = np.zeros((n, 3))
        wl = np.exp(-((ax - X_ECKE) / 0.016) ** 2 - ((z - Z_MUND) / 0.016) ** 2) * (self.front_all() > 0)
        wc = np.exp(-((ax - 0.040) / 0.017) ** 2 - ((z + 0.030) / 0.016) ** 2) * (self.front_all() > 0)
        d[:, 0] = 0.0032 * sgn * wl
        d[:, 1] = 0.0026 * wl - 0.0018 * wc
        d[:, 2] = 0.0050 * wl + 0.0030 * wc
        D["laecheln"] = d
        d = np.zeros((n, 3))
        d[:, 2] = -0.0042 * wl + 0.0020 * un * np.exp(-(x / 0.016) ** 2 - ((z + 0.100) / 0.012) ** 2)
        d[:, 1] = -0.0010 * un * np.exp(-(x / 0.016) ** 2 - ((z + 0.100) / 0.012) ** 2)
        D["traurig"] = d
        d = np.zeros((n, 3))
        d[:, 2] = 0.0024 * ob * an_mund * mitte ** 0.5
        d[:, 1] = -0.0006 * ob * an_mund * mitte
        D["oberlippe"] = d
        d = np.zeros((n, 3))
        d[:, 2] = 0.0012 * ob * an_mund * mitte - 0.0016 * un * an_mund * mitte
        D["offen"] = d
        self.D = D

    def front_all(self):
        n = len(self.V0)
        f = np.ones(n)
        f[:self.n_grid] = self.front
        return f

    def neutral(self, augen_offen=1.0):
        return {"formen": {}, "auge_o": {"L": augen_offen, "R": augen_offen}, "auge_u": {"L": 1.0, "R": 1.0},
                "pitch": {"L": 0.0, "R": 0.0}, "yaw": {"L": 0.0, "R": 0.0}}

    def deform(self, p):
        V = self.V0.copy()
        for name, w in p.get("formen", {}).items():
            if abs(w) > 1e-4 and hasattr(self, "D") and name in self.D:
                V += self.D[name] * w
        if hasattr(self, "D"):
            # lids are procedural (not blend shapes): they wrap the eyeball; base = rest + blend shapes
            self.lid_base = self.V0 + sum((self.D[n] * w for n, w in p.get("formen", {}).items() if n in self.D),
                                          np.zeros_like(self.V0))
        for s in ("L", "R"):
            self.lider(V, s, p["auge_o"][s], p["auge_u"][s], p["pitch"][s], p["yaw"][s])
        return V

    # -------------------------------------------------------------------------------- UVs, masks
    def _uv_maske(self):
        n = len(self.V0)
        uv = np.zeros((n, 2))
        lippe = np.zeros(n)
        for i in range(n):
            if i < self.n_grid:
                k, j = divmod(i, self.N)
                t = self.th[j]
                z = self.zs[k]
            elif i == self.top:
                t, z = 0.0, Z_TOP
            elif i == self.bot:
                t, z = 0.0, Z_BOT
            else:
                t, z = 0.0, Z_MUND
                x = self.V0[i, 0]
                t = math.asin(max(-1, min(1, x / profil(Z_MUND)[0])))
            uv[i] = (0.5 + t / (2 * math.pi), (z - Z_BOT) / (Z_TOP - Z_BOT))
            if i < self.n_grid:
                x = self.xz[i, 0]
                zz = self.zs[i // self.N]
                if self.front[i] > 0:
                    lippe[i] = lippen_maske(x, zz, self.fp)
            elif i not in (self.top, self.bot):
                lippe[i] = 1.0
        self.uv = uv
        self.lippe = lippe

    def oberflaeche(self, x, z, ab=0.0):
        """Point on the (rest) face surface at (x, z), pushed out by ab along the surface normal."""
        W, F, B, y0 = profil(z, self.fp)
        t = math.asin(max(-1.0, min(1.0, x / W)))
        c = math.cos(t)
        y = y0 - F * c
        n = norm(np.array([x / W ** 2, (y - y0) / F ** 2, 0.0]))
        d = relief(x, z, c, self.fp) + ab
        return np.array([x, y, z]) + n * d


# ------------------------------------------------------------------------------------------------ parts
def _skaliere(V, kf, kopf_p):
    return np.asarray(V) * kf + kopf_p + OFFSET * kf


class Gesicht:
    """All head parts of one figure plus the per-frame face update."""

    def __init__(self, prop, look, name):
        self.prop = prop
        self.kf = prop.kf
        self.kp = prop.P["kopf"]
        self.look = look
        self.name = name
        self.kopf = Kopf(look, self.kf)
        self.teile = []
        self.zustand = self.kopf.neutral()
        self.Vk = self.kopf.rest
        self._bauen()

    def fig(self, V):
        return _skaliere(V, self.kf, self.kp)

    def _bauen(self):
        k = self.kopf
        prop = self.prop
        t = Teil(f"Kopf_{self.name}", self.fig(k.rest), k.F, "haut_gesicht", subsurf=1)
        t.binde(prop, "kopf")
        t.uv = k.uv
        t.attr["lippe"] = k.lippe
        t.dynamisch = self._dyn_kopf
        self.t_kopf = t
        self.teile.append(t)
        # eyeballs
        for s, sx in (("L", 1.0), ("R", -1.0)):
            V, F, _, _ = ellipsoid((sx * EYE_X, EYE_Y, EYE_Z), (R_EYE, R_EYE, R_EYE), nu=28, nv=20)
            # rotate the ellipsoid so its pole axis looks forward (-Y): pole = iris centre (nicer iris topology)
            c = np.array([sx * EYE_X, EYE_Y, EYE_Z])
            rel = V - c
            V = c + np.stack([rel[:, 0], rel[:, 2], -rel[:, 1]], 1)
            ta = Teil(f"Auge{s}_{self.name}", self.fig(V), F, "auge", subsurf=1)
            ta.binde(prop, "auge" + s)
            ta.rest_attr = (V - c) / R_EYE           # unit eye coordinates for the iris shader
            self.teile.append(ta)
        # eyelashes and the lower lid line (procedural tubes along the lid margins)
        for s in ("L", "R"):
            for oben in (True, False):
                V, F = self._wimpern(k.rest, s, oben)
                tw = Teil(f"Wimpern{s}{'O' if oben else 'U'}_{self.name}", self.fig(V), F, "wimpern" if oben else "lidrand", subsurf=1)
                tw.binde(prop, "kopf")
                tw.dynamisch = (lambda s_, o_: (lambda ctx: self.fig(self._wimpern(self.Vk, s_, o_)[0])))(s, oben)
                self.teile.append(tw)
        # eyebrows
        for s in ("L", "R"):
            V, F = self._braue(s, {})
            tb = Teil(f"Braue{s}_{self.name}", self.fig(V), F, "brauen", subsurf=1)
            tb.binde(prop, "kopf")
            tb.dynamisch = (lambda s_: (lambda ctx: self.fig(self._braue(s_, self.zustand.get("brauen", {}))[0])))(s)
            self.teile.append(tb)
        # mouth cavity, teeth, tongue
        V, F, _, _ = ellipsoid((0, -0.057, Z_MUND - 0.010), (0.0255, 0.0225, 0.0245), nu=24, nv=16)
        tm = Teil(f"Mundhoehle_{self.name}", self.fig(V), F, "mundhoehle", subsurf=1)
        ik, ij = prop.index["kopf"], prop.index["kiefer"]
        tm.setze_gewichte([[(ik, 1 - w), (ij, w)] for w in np.clip((Z_MUND - 0.004 - V[:, 2]) / 0.012, 0, 1)])
        self.teile.append(tm)
        for oben in (True, False):
            V, F = self._zaehne(oben)
            tz = Teil(f"Zaehne{'O' if oben else 'U'}_{self.name}", self.fig(V), F, "zaehne", subsurf=1)
            tz.binde(prop, "kopf" if oben else "kiefer")
            tz.attr["zahn_u"] = self._zahn_u
            self.teile.append(tz)
        V, F, _, _ = ellipsoid((0, -0.066, Z_MUND - 0.0105), (0.0155, 0.017, 0.0045), nu=20, nv=10)
        tzu = Teil(f"Zunge_{self.name}", self.fig(V), F, "zunge", subsurf=1)
        tzu.binde(prop, "kiefer")
        self.teile.append(tzu)
        # ears
        for s, sx in (("L", 1.0), ("R", -1.0)):
            V, F = self._ohr(sx)
            to = Teil(f"Ohr{s}_{self.name}", self.fig(V), F, "haut", subsurf=1)
            to.binde(prop, "kopf")
            self.teile.append(to)

    # ---------------------------------------------------------------------------------------------- sub-parts
    def _wimpern(self, Vk, s, oben):
        rand = self.kopf.lidrand(Vk, s, oben)
        sx = 1.0 if s == "L" else -1.0
        E = np.array([sx * EYE_X, EYE_Y, EYE_Z])
        pts = []
        for i, p in enumerate(rand):
            out = norm(p - E)
            pts.append(p + out * (0.0006 if oben else 0.0003) + np.array([0, 0, 0.0003 if oben else -0.0002]))
        pts = np.array(pts)
        m = len(pts)
        u = np.linspace(0, 1, m)
        dick = 0.00075 if oben else 0.00032
        wimper = float(self.look.get("wimpern", 1.0))
        ra = dick * (0.55 + 0.45 * np.sin(np.pi * u) ** 0.5) * (1.0 + (0.5 * wimper - 0.5) * u * (sx > 0 or True))
        rb = ra * (1.6 if oben else 1.2)
        V, F, _, _ = rohr(pts, ra, rb, n=6, vor=[0, -1.0, 0], kappe=(True, True), kappe_tiefe=0.6)
        return V, F

    def _braue(self, s, off):
        sx = 1.0 if s == "L" else -1.0
        k = self.kopf
        brau = self.look.get("brauen", {})
        dz_all = brau.get("hoehe", 0.0)
        pts, ra, rb = [], [], []
        n = 11
        for i in range(n):
            u = i / (n - 1)
            x = 0.0120 + u * 0.0430
            z = 0.0228 + 0.0082 * self.kopf.fp.get("brauenbogen", 1.0) * math.sin(math.pi * min(1.0, u * 1.2)) ** 0.8 - 0.0045 * u * u + dz_all
            # animation offsets: inner, middle, outer (head-local metres), squeeze moves the inner end in/down
            dz = (off.get("innen" + s, 0.0) * (1 - u) ** 1.5 + off.get("mitte" + s, 0.0) * math.sin(math.pi * u)
                  + off.get("aussen" + s, 0.0) * u ** 1.5)
            dx = -off.get("zusammen", 0.0) * (1 - u) ** 2
            p = k.oberflaeche(x + dx, z + dz, ab=0.0011)
            p[0] *= sx
            pts.append(p)
            ra.append(0.0013 * (1.25 - 0.55 * u) * float(brau.get("dicke", 1.0)))
            rb.append(0.0042 * (1.0 - 0.55 * u ** 1.3) * float(brau.get("dicke", 1.0)))
        V, F, _, _ = rohr(np.array(pts), np.array(ra), np.array(rb), n=8, vor=[0, -1.0, 0], kappe=(True, True), kappe_tiefe=0.8)
        return V, F

    def _zaehne(self, oben):
        """One continuous tooth band per jaw (stylised); tooth gaps come from the shader (attribute 'zahn_u')."""
        z_kante = Z_MUND - 0.0012 if oben else Z_MUND - 0.0040
        h = 0.0092 if oben else 0.0074
        r_bogen = 0.0250 if oben else 0.0222
        pts = []
        n = 17
        for i in range(n):
            u = i / (n - 1) * 2 - 1
            ang = u * math.radians(78)
            pts.append((r_bogen * math.sin(ang), -0.0600 - r_bogen * math.cos(ang) + (0.0 if oben else 0.0028),
                        z_kante + (h / 2 if oben else -h / 2) + (0.0010 if oben else -0.0008) * u * u))
        pts = np.array(pts)
        V, F, ring, ang = rohr(pts, 0.0019, h / 2, n=12, vor=[0, -1.0, 0], kappe=(True, True), kappe_tiefe=0.5,
                               profil=lambda k, t: 1.0 - 0.18 * max(0.0, math.cos(t)) ** 2)
        self._zahn_u = ring / (n - 1)
        return V, F

    def _ohr(self, sx):
        # stylised ear: thick shell with a rim and an inner bowl, tilted back
        V, F, _, _ = ellipsoid((0, 0, 0), (0.0062, 0.0175, 0.0285), nu=20, nv=16)
        x, y, z = V[:, 0].copy(), V[:, 1].copy(), V[:, 2].copy()
        # bowl: push the outer face inward in the middle, keep the rim
        r = np.sqrt((y / 0.0175) ** 2 + (z / 0.0285) ** 2)
        schale = np.clip(1 - r / 0.78, 0, 1)
        x = np.where(x > 0, x - 0.0062 * schale ** 0.8, x)
        # lobe narrower at the bottom
        y = y * np.where(z < -0.012, 0.8, 1.0)
        V = np.stack([x, y, z], 1)
        a = math.radians(-14)
        V = np.stack([V[:, 0], V[:, 1] * math.cos(a) - V[:, 2] * math.sin(a), V[:, 1] * math.sin(a) + V[:, 2] * math.cos(a)], 1)
        b = math.radians(16)                                  # turned slightly forward
        V = np.stack([V[:, 0] * math.cos(b) - V[:, 1] * math.sin(b), V[:, 0] * math.sin(b) + V[:, 1] * math.cos(b), V[:, 2]], 1)
        V[:, 0] *= sx
        V += np.array([sx * 0.0790, 0.0115, -0.0075])
        return V, F

    # ---------------------------------------------------------------------------------------------- per frame
    def setze(self, zustand):
        """zustand: formen (blend shape weights), auge_o/auge_u/pitch/yaw per eye, brauen offsets."""
        z = self.kopf.neutral()
        z.update({k: v for k, v in zustand.items() if k in ("formen", "auge_o", "auge_u", "pitch", "yaw", "brauen")})
        self.zustand = z
        self.Vk = self.kopf.deform(z)

    def _dyn_kopf(self, ctx):
        return self.fig(self.Vk)


def kopf_punkt(t, z, ab=0.0, mit_relief=True, fp=None):
    """Point on the rest head surface at ring angle t (0 = front, + = figure left) and height z, plus normal."""
    z = min(Z_TOP - 1e-4, max(Z_BOT + 1e-4, z))
    W, F, B, y0 = profil(z, fp)
    s, c = math.sin(t), math.cos(t)
    D = F if c > 0 else B
    x = W * s
    y = y0 - D * c
    # normal: ellipse gradient in the ring plane plus a vertical part from the change of size with height
    W2, F2, B2, y02 = profil(min(Z_TOP - 1e-4, z + 0.002), fp)
    dx = (W2 * s - x) / 0.002
    dy = ((y02 - (F2 if c > 0 else B2) * c) - y) / 0.002
    tang_z = np.array([dx, dy, 1.0])
    tang_t = np.array([W * c, D * s, 0.0])
    n = norm(np.cross(tang_t, tang_z))
    if np.dot(n, [x, y - y0, 0.0]) < 0:
        n = -n
    d = (relief(x, z, c, fp) if mit_relief else 0.0) + ab
    return np.array([x, y, z]) + n * d, n
