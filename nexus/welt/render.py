"""Rasterizer für Quader-Welten (numpy). Jede Fläche ist ein Rechteck (Ursprung o, Kanten u, v):
Strahl-Ebenen-Schnitt pro Pixel → exakte Tiefe und Texturkoordinaten, perspektivisch korrekt.
Beleuchtung: Umgebungslicht + Sonne + Schattenkarte (statischer Teil einmal pro Schauplatz)."""
from __future__ import annotations

import numpy as np

# Flächen eines Quaders: (Ursprung, u, v) in Einheiten der Halbachsen; u×v zeigt nach außen. Index 0 = Vorderseite (+z)
_FACES = [
    ((-1, -1, 1), (2, 0, 0), (0, 2, 0)),
    ((1, -1, -1), (-2, 0, 0), (0, 2, 0)),
    ((1, -1, 1), (0, 0, -2), (0, 2, 0)),
    ((-1, -1, -1), (0, 0, 2), (0, 2, 0)),
    ((-1, 1, 1), (2, 0, 0), (0, 0, -2)),
    ((-1, -1, -1), (2, 0, 0), (0, 0, 2)),
]
_FO = np.array([f[0] for f in _FACES], float)
_FU = np.array([f[1] for f in _FACES], float)
_FV = np.array([f[2] for f in _FACES], float)


def rot_y(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def rot_x(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def rot_z(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


class Quads:
    """Sammelt Flächen als Arrays."""

    def __init__(self):
        self.o, self.u, self.v, self.col, self.tex = [], [], [], [], []

    def box(self, center, half, color, R=None, tex_front=-1, faces=range(6), tex_all=-1):
        c = np.asarray(center, float)
        h = np.asarray(half, float)
        R = np.eye(3) if R is None else R
        o = (_FO * h) @ R.T + c
        u = (_FU * h) @ R.T
        v = (_FV * h) @ R.T
        col = np.asarray(color, float)
        for i in faces:
            self.o.append(o[i]); self.u.append(u[i]); self.v.append(v[i]); self.col.append(col)
            self.tex.append(tex_front if i == 0 and tex_front >= 0 else tex_all)

    def quad(self, o, u, v, color, tex=-1):
        self.o.append(np.asarray(o, float)); self.u.append(np.asarray(u, float)); self.v.append(np.asarray(v, float))
        self.col.append(np.asarray(color, float)); self.tex.append(tex)

    def arrays(self):
        if not self.o:
            z = np.zeros((0, 3))
            return {"o": z, "u": z, "v": z, "col": z, "tex": np.zeros(0, int)}
        return {"o": np.array(self.o), "u": np.array(self.u), "v": np.array(self.v), "col": np.array(self.col),
                "tex": np.array(self.tex, int)}


def merge(*qs):
    return {k: np.concatenate([q[k] for q in qs]) for k in ("o", "u", "v", "col", "tex")}


class Kamera:
    def __init__(self, pos, ziel, fov_deg, W, H):
        self.c = np.asarray(pos, float)
        f = np.asarray(ziel, float) - self.c
        self.f = f / np.linalg.norm(f)
        r = np.cross(self.f, [0, 1, 0])
        if np.linalg.norm(r) < 1e-6:
            r = np.array([1.0, 0, 0])
        self.r = r / np.linalg.norm(r)
        self.up = np.cross(self.r, self.f)
        self.W, self.H = W, H
        self.ty = np.tan(np.radians(fov_deg) / 2)
        self.tx = self.ty * W / H
        xs = ((np.arange(W) + 0.5) / W * 2 - 1) * self.tx
        ys = (1 - (np.arange(H) + 0.5) / H * 2) * self.ty
        self.D = (self.f[None, None, :] + xs[None, :, None] * self.r[None, None, :] + ys[:, None, None] * self.up[None, None, :])

    def projiziere(self, P):
        rel = P - self.c
        z = rel @ self.f
        x = (rel @ self.r) / np.maximum(z, 1e-6) / self.tx
        y = (rel @ self.up) / np.maximum(z, 1e-6) / self.ty
        return (x + 1) / 2 * self.W, (1 - y) / 2 * self.H, z


def _raster(D, c, q, near=0.05, zbuf=None, kam=None, W=None, H=None):
    """Rastert alle Flächen. D: Strahlrichtungen (H,W,3), c: Strahlursprung (3,). Rückgabe zbuf, qid, s, r."""
    Hh, Ww = D.shape[:2]
    z = np.full((Hh, Ww), np.inf, np.float32) if zbuf is None else zbuf
    qid = np.full((Hh, Ww), -1, np.int32)
    S = np.zeros((Hh, Ww), np.float32)
    Rr = np.zeros((Hh, Ww), np.float32)
    o, u, v = q["o"], q["u"], q["v"]
    n = np.cross(u, v)
    num = np.einsum("ij,ij->i", n, o - c)
    # Rückseiten verwerfen
    sichtbar = np.where(num < 0)[0]
    uu = u / np.einsum("ij,ij->i", u, u)[:, None]
    vv = v / np.einsum("ij,ij->i", v, v)[:, None]
    a0 = np.einsum("ij,ij->i", c - o, uu)
    b0 = np.einsum("ij,ij->i", c - o, vv)
    corners = np.stack([o, o + u, o + v, o + u + v], 1)
    if kam is not None:
        px, py, pz = kam.projiziere(corners.reshape(-1, 3))
        px, py, pz = px.reshape(-1, 4), py.reshape(-1, 4), pz.reshape(-1, 4)
    for i in sichtbar:
        if kam is not None:
            zz = pz[i]
            if (zz <= near).all():
                continue
            if (zz <= near).any():
                x0, x1, y0, y1 = 0, Ww, 0, Hh
            else:
                x0 = max(0, int(np.floor(px[i].min()))); x1 = min(Ww, int(np.ceil(px[i].max())) + 1)
                y0 = max(0, int(np.floor(py[i].min()))); y1 = min(Hh, int(np.ceil(py[i].max())) + 1)
                if x0 >= x1 or y0 >= y1:
                    continue
        else:
            x0, x1, y0, y1 = 0, Ww, 0, Hh
        sub = D[y0:y1, x0:x1]
        den = sub @ n[i]
        with np.errstate(divide="ignore", invalid="ignore"):
            t = num[i] / den
        s = a0[i] + t * (sub @ uu[i])
        r = b0[i] + t * (sub @ vv[i])
        zs = z[y0:y1, x0:x1]
        m = (t > near) & (s >= 0) & (s <= 1) & (r >= 0) & (r <= 1) & (t < zs)
        if not m.any():
            continue
        zs[m] = t[m]
        qid[y0:y1, x0:x1][m] = i
        S[y0:y1, x0:x1][m] = s[m]
        Rr[y0:y1, x0:x1][m] = r[m]
    return z, qid, S, Rr


class Schattenkarte:
    """Orthografische Tiefenkarte aus Sonnenrichtung."""

    def __init__(self, L, zentrum, groesse, aufl=768):
        self.L = np.asarray(L, float) / np.linalg.norm(L)
        a = np.cross(self.L, [0, 0, 1.0])
        if np.linalg.norm(a) < 1e-6:
            a = np.cross(self.L, [1.0, 0, 0])
        self.ax = a / np.linalg.norm(a)
        self.ay = np.cross(self.L, self.ax)
        self.z0 = np.asarray(zentrum, float)
        self.g, self.n = groesse, aufl
        self.far = 200.0
        k = (np.arange(aufl) + 0.5) / aufl * 2 - 1
        self.A, self.B = np.meshgrid(k * groesse, k * groesse)

    def tiefe(self, q):
        """Tiefen entlang -L: Ebenen-Ursprung pro Texel, gleiche Richtung → schnelle Variante."""
        n = self.n
        z = np.full((n, n), np.inf, np.float32)
        if len(q["o"]) == 0:
            return z
        d = -self.L
        o, u, v = q["o"], q["u"], q["v"]
        nn = np.cross(u, v)
        den = nn @ d
        uu = u / np.einsum("ij,ij->i", u, u)[:, None]
        vv = v / np.einsum("ij,ij->i", v, v)[:, None]
        corners = np.stack([o, o + u, o + v, o + u + v], 1)
        rel = corners - self.z0
        ca = rel @ self.ax
        cb = rel @ self.ay
        base = self.z0 + self.far * self.L
        for i in range(len(o)):
            if abs(den[i]) < 1e-9:
                continue
            x0 = max(0, int((ca[i].min() / self.g + 1) / 2 * n)); x1 = min(n, int((ca[i].max() / self.g + 1) / 2 * n) + 2)
            y0 = max(0, int((cb[i].min() / self.g + 1) / 2 * n)); y1 = min(n, int((cb[i].max() / self.g + 1) / 2 * n) + 2)
            if x0 >= x1 or y0 >= y1:
                continue
            G = base[None, None, :] + self.A[y0:y1, x0:x1, None] * self.ax + self.B[y0:y1, x0:x1, None] * self.ay
            t = ((o[i] - G) @ nn[i]) / den[i]
            P = G + t[..., None] * d - o[i]
            s = P @ uu[i]
            r = P @ vv[i]
            zs = z[y0:y1, x0:x1]
            m = (s >= 0) & (s <= 1) & (r >= 0) & (r <= 1) & (t < zs)
            zs[m] = t[m]
        return z

    def im_schatten(self, P, karte, bias=0.08):
        """Anteil im Schatten (0..1), 4-fach gefiltert gegen harte Treppenkanten."""
        rel = P - self.z0
        a0 = ((rel @ self.ax) / self.g + 1) / 2 * self.n
        b0 = ((rel @ self.ay) / self.g + 1) / 2 * self.n
        tp = self.far - rel @ self.L
        inside = (a0 >= 0) & (a0 < self.n) & (b0 >= 0) & (b0 < self.n)
        acc = np.zeros(len(P), np.float32)
        for da, db in ((-0.5, -0.5), (0.5, -0.5), (-0.5, 0.5), (0.5, 0.5)):
            ai = np.clip((a0 + da).astype(int), 0, self.n - 1)
            bi = np.clip((b0 + db).astype(int), 0, self.n - 1)
            acc += (tp > karte[bi, ai] + bias)
        return np.where(inside, acc / 4, 0.0)

    def _im_schatten_hart(self, P, karte, bias=0.08):
        rel = P - self.z0
        a = ((rel @ self.ax) / self.g + 1) / 2 * self.n
        b = ((rel @ self.ay) / self.g + 1) / 2 * self.n
        tp = self.far - rel @ self.L
        ai = np.clip(a.astype(int), 0, self.n - 1)
        bi = np.clip(b.astype(int), 0, self.n - 1)
        inside = (a >= 0) & (a < self.n) & (b >= 0) & (b < self.n)
        return inside & (tp > karte[bi, ai] + bias)


def bild(kam: Kamera, q, texturen, hintergrund, licht, schatten=None, karte=None):
    """Ein Bild rendern. licht: dict(L=Richtung zur Sonne, amb, sonne). Rückgabe uint8 (H,W,3)."""
    z, qid, S, Rr = _raster(kam.D, kam.c, q, kam=kam)
    out = hintergrund.astype(np.float32).copy()
    m = qid >= 0
    if not m.any():
        return out.astype(np.uint8)
    ids = qid[m]
    n = np.cross(q["u"], q["v"])
    n = n / np.linalg.norm(n, axis=1, keepdims=True)
    L = np.asarray(licht["L"], float); L = L / np.linalg.norm(L)
    diff = np.clip(n @ L, 0, 1)
    himmel = 0.5 + 0.5 * n[:, 1]
    farbe = q["col"][ids].astype(np.float32)
    tx = q["tex"][ids]
    if (tx >= 0).any():
        s, r = S[m], Rr[m]
        for k in np.unique(tx[tx >= 0]):
            sel = tx == k
            T = texturen[k]
            th, tw = T.shape[:2]
            xi = np.clip((s[sel] * tw).astype(int), 0, tw - 1)
            yi = np.clip(((1 - r[sel]) * th).astype(int), 0, th - 1)
            farbe[sel] = T[yi, xi, :3]
    d = diff[ids]
    if schatten is not None and karte is not None:
        P = kam.c + z[m][:, None] * kam.D[m]
        nm = n[ids]
        # Normal-Offset gegen Schatten-Akne (Texelgröße ~ groesse/aufl)
        tex = 2 * schatten.g / schatten.n
        P = P + nm * (tex * 1.5) + L * (tex * 0.5)
        lit = d > 0.02
        sh = np.zeros(len(d), np.float32)
        sh[lit] = schatten.im_schatten(P[lit], karte)
        d = d * (1 - sh)
    hell = licht["amb"] + licht.get("himmel", 0.15) * himmel[ids] + licht["sonne"] * d
    emis = q.get("emis")
    farbe = farbe * hell[:, None] * np.asarray(licht.get("tint", (1, 1, 1)), np.float32)
    # Nebel/Luftperspektive für Tiefe
    nebel = licht.get("nebel")
    if nebel:
        dist = z[m] * np.linalg.norm(kam.D[m], axis=1)
        f = np.clip((dist - nebel[0]) / (nebel[1] - nebel[0]), 0, 0.85)[:, None]
        farbe = farbe * (1 - f) + np.asarray(nebel[2], np.float32) * f
    out[m] = farbe
    return np.clip(out, 0, 255).astype(np.uint8)
