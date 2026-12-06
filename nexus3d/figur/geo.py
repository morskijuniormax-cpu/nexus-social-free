"""Mesh building blocks (numpy): parts with skin weights, tubes with variable cross-sections, ellipsoids.

A part (Teil) carries its rest vertices in figure space, faces (quads/triangles), a material key, skin weights
(joint indices + weights, up to 4) and optional extra per-vertex attributes / UVs. Subdivision happens in Blender.
"""
import math

import numpy as np

from .mathe import norm


class Teil:
    def __init__(self, name, V, F, mat, subsurf=1, glatt=True):
        self.name = name
        self.V = np.asarray(V, dtype=float)
        self.F = [tuple(int(i) for i in f) for f in F]
        self.mat = mat
        self.subsurf = subsurf
        self.glatt = glatt
        self.idx = np.zeros((len(self.V), 4), dtype=int)
        self.gew = np.zeros((len(self.V), 4))
        self.gew[:, 0] = 1.0
        self.attr = {}            # name -> (n,) or (n,3) float arrays (per vertex)
        self.uv = None            # (n,2) per-vertex UV (written per loop in Blender)
        self.solid = 0.0          # solidify thickness (m), 0 = none
        self.dynamisch = None     # optional callable(V_deformed, ctx) -> V, applied after skinning (face)
        self.rest_attr = None     # coordinates for procedural textures (default: V)

    def binde(self, prop, gelenk):
        self.idx[:] = 0
        self.gew[:] = 0
        self.idx[:, 0] = prop.index[gelenk]
        self.gew[:, 0] = 1.0
        return self

    def setze_gewichte(self, liste):
        """liste: per vertex list of (joint index, weight); normalised, top 4 kept."""
        for i, ws in enumerate(liste):
            ws = sorted([w for w in ws if w[1] > 1e-4], key=lambda w: -w[1])[:4]
            s = sum(w for _, w in ws) or 1.0
            self.idx[i] = 0
            self.gew[i] = 0
            for k, (j, w) in enumerate(ws):
                self.idx[i, k] = j
                self.gew[i, k] = w / s


def rahmen(mitte, vor=None):
    """Parallel-transport frames along a polyline: tangents T, normals N, binormals B."""
    P = np.asarray(mitte, float)
    K = len(P)
    T = np.zeros((K, 3))
    for k in range(K):
        a = P[max(0, k - 1)]
        b = P[min(K - 1, k + 1)]
        T[k] = norm(b - a)
    N = np.zeros((K, 3))
    n0 = np.array(vor if vor is not None else [0.0, -1.0, 0.0], float)
    n0 = n0 - T[0] * np.dot(n0, T[0])
    if np.linalg.norm(n0) < 1e-6:
        n0 = np.cross(T[0], [1.0, 0, 0])
    N[0] = norm(n0)
    for k in range(1, K):
        n = N[k - 1] - T[k] * np.dot(N[k - 1], T[k])
        N[k] = norm(n) if np.linalg.norm(n) > 1e-9 else N[k - 1]
    B = np.cross(T, N)
    return T, N, B


def rohr(mitte, ra, rb=None, n=16, vor=None, profil=None, kappe=(True, True), kappe_tiefe=1.0, theta0=0.0):
    """Tube along a centre line. ra/rb: radius along normal / binormal per ring (arrays or scalars).
    profil(k, theta) -> radial factor (optional). Returns V, F, ring index per vertex, angle per vertex."""
    P = np.asarray(mitte, float)
    K = len(P)
    ra = np.broadcast_to(np.asarray(ra, float), (K,)).copy()
    rb = ra.copy() if rb is None else np.broadcast_to(np.asarray(rb, float), (K,)).copy()
    T, N, B = rahmen(P, vor)
    th = theta0 + 2 * math.pi * np.arange(n) / n
    V, ring, ang = [], [], []
    for k in range(K):
        for j in range(n):
            f = profil(k, th[j]) if profil else 1.0
            V.append(P[k] + f * (ra[k] * math.cos(th[j]) * N[k] + rb[k] * math.sin(th[j]) * B[k]))
            ring.append(k)
            ang.append(th[j])
    F = []
    for k in range(K - 1):
        for j in range(n):
            a, b = k * n + j, k * n + (j + 1) % n
            F.append((a, b, b + n, a + n))
    V = list(V)

    def kappe_an(k_end, richtung):
        # rounded end: two shrinking rings and a pole
        base = k_end * n
        prev = list(range(base, base + n))
        r_mittel = 0.5 * (ra[k_end] + rb[k_end])
        tiefe = r_mittel * kappe_tiefe
        for f_r, f_t in ((0.78, 0.42), (0.42, 0.82)):
            ring_idx = []
            for j in range(n):
                f = profil(k_end, th[j]) if profil else 1.0
                p = P[k_end] + richtung * T[k_end] * tiefe * f_t + f * f_r * (
                    ra[k_end] * math.cos(th[j]) * N[k_end] + rb[k_end] * math.sin(th[j]) * B[k_end])
                ring_idx.append(len(V))
                V.append(p)
                ring.append(k_end)
                ang.append(th[j])
            for j in range(n):
                a, b = prev[j], prev[(j + 1) % n]
                c, d = ring_idx[(j + 1) % n], ring_idx[j]
                F.append((a, b, c, d) if richtung > 0 else (b, a, d, c))
            prev = ring_idx
        pol = len(V)
        V.append(P[k_end] + richtung * T[k_end] * tiefe)
        ring.append(k_end)
        ang.append(0.0)
        for j in range(n):
            a, b = prev[j], prev[(j + 1) % n]
            F.append((a, b, pol) if richtung > 0 else (b, a, pol))

    if kappe[0]:
        kappe_an(0, -1.0)
    if kappe[1]:
        kappe_an(K - 1, 1.0)
    return np.array(V), F, np.array(ring), np.array(ang)


def ellipsoid(c, r, nu=24, nv=16, profil=None):
    """Ellipsoid as a tube along Z (poles closed)."""
    c = np.asarray(c, float)
    phis = np.linspace(0.12, math.pi - 0.12, nv)
    mitte = [c + np.array([0, 0, r[2] * math.cos(p)]) for p in phis][::-1]
    ra = [r[0] * math.sin(p) for p in phis][::-1]
    rb = [r[1] * math.sin(p) for p in phis][::-1]
    return rohr(mitte, ra, rb, n=nu, vor=[1.0, 0, 0], profil=profil, kappe=(True, True), kappe_tiefe=0.55)


def kette_gewichte(V, kette, P, index, breite=0.04, start_gewicht=None):
    """Weights along a joint chain [j0, j1, ...]: a vertex belongs to the bone segment it projects onto and
    blends into the next bone within +-breite around each joint. start_gewicht: (joint, width) blend at chain start."""
    pts = [np.asarray(P[j], float) for j in kette]
    out = []
    for v in V:
        best = None
        for i in range(len(pts) - 1):
            a, b = pts[i], pts[i + 1]
            ab = b - a
            L = np.linalg.norm(ab)
            u = np.dot(v - a, ab) / (L * L)
            uc = min(1.0, max(0.0, u))
            d = np.linalg.norm(v - (a + ab * uc))
            if best is None or d < best[0] - 1e-9:
                best = (d, i, u * L, L)
        _, i, s, L = best
        ws = {}
        j_here = kette[i]
        # blend into the next joint around the end of the segment
        if i + 1 < len(kette) - 1 and s > L - breite:
            w = min(1.0, (s - (L - breite)) / (2 * breite))
            w = w * w * (3 - 2 * w)
            ws[index[kette[i + 1]]] = w
            ws[index[j_here]] = 1 - w
        elif i > 0 and s < breite:
            w = min(1.0, (breite - s) / (2 * breite))
            w = w * w * (3 - 2 * w)
            ws[index[kette[i - 1]]] = w
            ws[index[j_here]] = 1 - w
        else:
            ws[index[j_here]] = 1.0
        if start_gewicht and i == 0:
            j0, b0 = start_gewicht
            if s < b0:
                w = (b0 - s) / b0
                w = w * w * (3 - 2 * w)
                for k in list(ws):
                    ws[k] *= (1 - w)
                ws[index[j0]] = ws.get(index[j0], 0.0) + w
        out.append(list(ws.items()))
    return out


def zusammen(teile_liste):
    """Merge (V, F) lists into one."""
    Vs, Fs, off = [], [], 0
    for V, F in teile_liste:
        Vs.append(np.asarray(V))
        Fs += [tuple(i + off for i in f) for f in F]
        off += len(V)
    return np.concatenate(Vs), Fs
