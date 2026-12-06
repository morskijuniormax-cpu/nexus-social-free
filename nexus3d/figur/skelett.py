"""Skeleton of the generation-2 figures: proportions, forward kinematics, 2-bone IK for arms and legs, fingers,
eyes and jaw, and the skinning matrices for the meshes.

All rest orientations are the identity (figure axes), so a joint's world transform is (R, p): R rotates the rest
pose into the posed one around the joint, p is the joint's world position. Skinning matrix: v' = R (v - rest) + p.
"""
import math

import numpy as np

from .mathe import achse_winkel, basis, norm, von_nach, rz, ry, rx

FINGER = ("d", "z", "m", "r", "k")          # thumb (Daumen), index (Zeige), middle, ring, little (klein)
SEITEN = ("R", "L")


def _sx(seite):
    return -1.0 if seite == "R" else 1.0


class Proportionen:
    """Rest skeleton for a body height H (m). Reference figure: Nex, 1.78 m, 17 years. Heads vary less than bodies."""

    def __init__(self, H=1.78, kopf=None, schultern=1.0, huefte=1.0):
        f = H / 1.78
        self.H = H
        self.f = f
        self.kf = kopf if kopf is not None else 0.62 + 0.38 * f
        self.schultern = schultern
        self.huefte = huefte
        P = {}
        P["becken"] = (0.0, 0.0, 0.96 * f)
        P["wirbel"] = (0.0, 0.0, 1.06 * f)
        P["brust"] = (0.0, 0.008, 1.26 * f)
        P["hals"] = (0.0, 0.02, 1.452 * f)
        # head pivot (atlas) sits behind the jaw; neck length is not scaled down with the head
        P["kopf"] = (0.0, 0.016, 1.452 * f + 0.092 * self.kf)
        P["kiefer"] = (0.0, 0.004, P["kopf"][2] + 0.012 * self.kf)
        for s in SEITEN:
            sx = _sx(s)
            P["schulter" + s] = (sx * 0.028 * f, 0.004, 1.418 * f)
            P["oberarm" + s] = (sx * 0.186 * f * schultern, 0.014, 1.415 * f)
            P["unterarm" + s] = (sx * 0.218 * f * schultern, 0.036, 1.128 * f)
            P["hand" + s] = (sx * 0.232 * f * schultern, 0.004, 0.874 * f)
            P["oberschenkel" + s] = (sx * 0.091 * f * huefte, 0.0, 0.905 * f)
            P["unterschenkel" + s] = (sx * 0.094 * f * huefte, -0.01, 0.49 * f)
            P["fuss" + s] = (sx * 0.097 * f * huefte, 0.012, 0.085 * f)
            P["zehen" + s] = (sx * 0.101 * f * huefte, -0.118 * f, 0.022 * f)
            # eyes (centre of the eyeball) relative to the head pivot, see kopf.py
            P["auge" + s] = (sx * 0.0315 * self.kf, P["kopf"][1] - 0.0905 * self.kf, P["kopf"][2] + 0.1055 * self.kf)
        self.P = {k: np.array(v, dtype=float) for k, v in P.items()}
        self.hand_lokal = {}
        for s in SEITEN:
            self._hand(s)
        self.gelenke = self._liste()
        self.index = {n: i for i, (n, _) in enumerate(self.gelenke)}
        self.rest = np.array([self.P[n] for n, _ in self.gelenke])
        L = lambda a, b: float(np.linalg.norm(self.P[a] - self.P[b]))
        self.l_ober = L("oberschenkelL", "unterschenkelL")
        self.l_unter = L("unterschenkelL", "fussL")
        self.l_oberarm = L("oberarmL", "unterarmL")
        self.l_unterarm = L("unterarmL", "handL")
        self.knoechel_hoehe = self.P["fussL"][2]

    def _hand(self, s):
        """Finger joints. Rest: arm hangs, palm faces the body (left hand: palm -X), thumb forward (-Y), fingers down."""
        sx = _sx(s)
        h = self.f * 1.0
        w = self.P["hand" + s]
        knoechel = {"z": (-0.027, -0.093), "m": (-0.009, -0.097), "r": (0.009, -0.094), "k": (0.025, -0.086)}
        laengen = {"z": (0.040, 0.024, 0.020), "m": (0.044, 0.027, 0.021), "r": (0.041, 0.026, 0.020),
                   "k": (0.032, 0.019, 0.018), "d": (0.040, 0.032, 0.027)}
        for fi, (y, z) in knoechel.items():
            p = w + np.array([sx * -0.004, y, z]) * h
            spreiz = {"z": -0.06, "m": 0.0, "r": 0.05, "k": 0.11}[fi]
            d = norm(np.array([0.0, math.sin(spreiz), -math.cos(spreiz)]))
            for j, l in enumerate(laengen[fi]):
                self.P[f"{fi}{j + 1}{s}"] = p.copy()
                p = p + d * l * h
            self.P[f"{fi}4{s}"] = p.copy()          # finger tip (not a joint, used for the mesh)
        # thumb: carpometacarpal joint near the wrist, points down, forward and toward the palm
        p = w + np.array([sx * -0.011, -0.018, -0.026]) * h
        d = norm(np.array([sx * -0.30, -0.52, -0.80]))
        for j, l in enumerate(laengen["d"]):
            self.P[f"d{j + 1}{s}"] = p.copy()
            p = p + d * l * h
            d = norm(d + np.array([sx * -0.08, 0.06, -0.10]))
        self.P[f"d4{s}"] = p.copy()

    def _liste(self):
        g = [("becken", None), ("wirbel", "becken"), ("brust", "wirbel"), ("hals", "brust"), ("kopf", "hals"),
             ("kiefer", "kopf")]
        for s in SEITEN:
            g += [("auge" + s, "kopf")]
        for s in SEITEN:
            g += [("schulter" + s, "brust"), ("oberarm" + s, "schulter" + s), ("unterarm" + s, "oberarm" + s),
                  ("hand" + s, "unterarm" + s)]
            for fi in FINGER:
                g += [(f"{fi}1{s}", "hand" + s), (f"{fi}2{s}", f"{fi}1{s}"), (f"{fi}3{s}", f"{fi}2{s}")]
        for s in SEITEN:
            g += [("oberschenkel" + s, "becken"), ("unterschenkel" + s, "oberschenkel" + s), ("fuss" + s, "unterschenkel" + s),
                  ("zehen" + s, "fuss" + s)]
        return g


# --------------------------------------------------------------------------------------------- pose
def neue_pose(prop):
    """Neutral standing pose (world = figure space at the origin, facing -Y)."""
    P = prop.P
    pose = {"becken_p": P["becken"].copy(), "becken_R": np.eye(3), "wirbel": np.eye(3), "brust": np.eye(3),
            "hals": np.eye(3), "kopf": np.eye(3), "kiefer": 0.0, "blick": None}
    for s in SEITEN:
        sx = _sx(s)
        pose["schulter" + s] = np.eye(3)
        # hands hang beside the thighs, elbows slightly bent and pointing back
        pose["arm" + s] = {"ziel": P["hand" + s] - P["brust"] + np.array([sx * 0.004, -0.02, 0.012]),
                           "pole": np.array([sx * 0.35, 1.0, -0.2]), "hand": rz(sx * 0.0) @ rx(math.radians(-6)),
                           "lokal": True}
        pose["finger" + s] = {"d": 0.25, "z": 0.25, "m": 0.32, "r": 0.38, "k": 0.42, "spreiz": 0.15, "daumen_quer": 0.2}
        pose["fuss" + s] = {"p": P["fuss" + s].copy(), "R": np.eye(3), "zehen": 0.0}
    return pose


def _finger_R(fi, j, wert, spreiz, quer, sx):
    """Local rotation of finger joint j (1..3) for curl value 0..1 (fist = 1)."""
    if fi == "d":
        maxw = (25.0, 45.0, 60.0)[j - 1]
        a = math.radians(maxw * wert)
        R = ry(sx * a * 0.6) @ rx(math.radians(18.0) * wert)
        if j == 1:
            R = rz(sx * math.radians(-35.0 * quer)) @ R
        return R
    maxw = (80.0, 100.0, 70.0)[j - 1]
    R = ry(sx * math.radians(maxw * wert))
    if j == 1:
        sp = {"z": -1.0, "m": 0.0, "r": 0.8, "k": 1.6}[fi]
        R = rx(math.radians(-sp * 9.0 * spreiz)) @ R
    return R


def _zwei_knochen(H, A, l1, l2, pole):
    """Analytic 2-bone IK. H root, A target. Returns middle joint position and the clamped target."""
    d_vec = A - H
    d = float(np.linalg.norm(d_vec))
    dmin, dmax = abs(l1 - l2) + 1e-4, (l1 + l2) * 0.9995
    if d < 1e-9:
        d_vec = np.array([0, 0, -1.0]); d = dmin
    u = d_vec / d
    d = min(max(d, dmin), dmax)
    A = H + u * d
    p = np.asarray(pole, float) - u * np.dot(pole, u)
    if np.linalg.norm(p) < 1e-9:
        p = np.cross(u, [1, 0, 0])
    p = norm(p)
    cos_a = (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d)
    a = math.acos(max(-1.0, min(1.0, cos_a)))
    K = H + l1 * (math.cos(a) * u + math.sin(a) * p)
    return K, A


def welt(pose, prop):
    """World rotation and position of every joint."""
    P = prop.P
    W = {}

    def fk(name, parent, Rl):
        Rp, pp = W[parent]
        W[name] = (Rp @ Rl, pp + Rp @ (P[name] - P[parent]))

    W["becken"] = (pose["becken_R"], np.asarray(pose["becken_p"], float))
    fk("wirbel", "becken", pose["wirbel"])
    fk("brust", "wirbel", pose["brust"])
    fk("hals", "brust", pose["hals"])
    fk("kopf", "hals", pose["kopf"])
    Rk, pk = W["kopf"]
    fk("kiefer", "kopf", rx(math.radians(14.0 * pose.get("kiefer", 0.0))))
    for s in SEITEN:
        # eyes: look at a world point (or straight ahead)
        pa = pk + Rk @ (P["auge" + s] - P["kopf"])
        Re = Rk
        ziel = pose.get("blick")
        if ziel is not None:
            d_lok = Rk.T @ (np.asarray(ziel, float) - pa)
            d_lok = norm(d_lok)
            vor = np.array([0, -1.0, 0])
            ang = math.acos(max(-1, min(1, float(np.dot(vor, d_lok)))))
            grenze = math.radians(32.0)
            if ang > grenze:
                d_lok = norm(vor + (d_lok - vor) * (grenze / ang))
            Re = Rk @ von_nach(vor, d_lok)
        if pose.get("blick_off") is not None:
            Re = Re @ pose["blick_off"]
        W["auge" + s] = (Re, pa)
    Rb, pb = W["brust"]
    for s in SEITEN:
        sx = _sx(s)
        fk("schulter" + s, "brust", pose["schulter" + s])
        Rs, ps = W["schulter" + s]
        S = ps + Rs @ (P["oberarm" + s] - P["schulter" + s])
        arm = pose["arm" + s]
        if arm.get("lokal", True):
            ziel = pb + Rb @ np.asarray(arm["ziel"], float)
            pole = Rb @ np.asarray(arm["pole"], float)
            Rh = Rb @ arm["hand"]
        else:
            ziel, pole, Rh = np.asarray(arm["ziel"], float), np.asarray(arm["pole"], float), arm["hand"]
        E, Wp = _zwei_knochen(S, ziel, prop.l_oberarm, prop.l_unterarm, pole)
        a_rest = norm(P["unterarm" + s] - P["oberarm" + s])
        b_rest = norm(P["hand" + s] - P["unterarm" + s])
        a = norm(E - S)
        b = norm(Wp - E)
        flex = b - a * np.dot(b, a)
        if np.linalg.norm(flex) < 1e-6:
            flex = pole
        Ro = basis(a, flex, a_rest, np.array([0, -1.0, 0]))
        Ru = von_nach(Ro @ b_rest, b) @ Ro
        W["oberarm" + s] = (Ro, S)
        W["unterarm" + s] = (Ru, E)
        W["hand" + s] = (Rh, Wp)
        fing = pose["finger" + s]
        for fi in FINGER:
            for j in (1, 2, 3):
                parent = "hand" + s if j == 1 else f"{fi}{j - 1}{s}"
                fk(f"{fi}{j}{s}", parent, _finger_R(fi, j, fing.get(fi, 0.3), fing.get("spreiz", 0.0),
                                                    fing.get("daumen_quer", 0.0), sx))
    Rbk, pbk = W["becken"]
    for s in SEITEN:
        H = pbk + Rbk @ (P["oberschenkel" + s] - P["becken"])
        fu = pose["fuss" + s]
        A = np.asarray(fu["p"], float)
        Rf = fu["R"]
        vor = Rf @ np.array([0, -1.0, 0])
        vor = norm(np.array([vor[0], vor[1], 0.0]) + 0.12 * (Rbk @ np.array([_sx(s), 0, 0])))
        K, A2 = _zwei_knochen(H, A, prop.l_ober, prop.l_unter, vor)
        a_rest = norm(P["unterschenkel" + s] - P["oberschenkel" + s])
        b_rest = norm(P["fuss" + s] - P["unterschenkel" + s])
        a = norm(K - H)
        Ro = basis(a, vor, a_rest, np.array([0, -1.0, 0]))
        b = norm(A2 - K)
        Ru = von_nach(Ro @ b_rest, b) @ Ro
        W["oberschenkel" + s] = (Ro, H)
        W["unterschenkel" + s] = (Ru, K)
        W["fuss" + s] = (Rf, A2)
        fk("zehen" + s, "fuss" + s, rx(math.radians(-fu.get("zehen", 0.0))))
    return W


def skin_matrizen(W, prop):
    """(J, 3, 4) matrices in joint-list order: v' = R v + (p - R rest)."""
    M = np.zeros((len(prop.gelenke), 3, 4))
    for i, (n, _) in enumerate(prop.gelenke):
        R, p = W[n]
        M[i, :, :3] = R
        M[i, :, 3] = p - R @ prop.P[n]
    return M


def skin(V, idx, gew, M):
    """Linear blend skinning. V (n,3) rest, idx/gew (n,k)."""
    out = np.zeros_like(V)
    Vh = np.concatenate([V, np.ones((len(V), 1))], axis=1)
    for k in range(idx.shape[1]):
        w = gew[:, k]
        if not np.any(w > 0):
            continue
        Mk = M[idx[:, k]]                       # (n,3,4)
        out += w[:, None] * np.einsum("nij,nj->ni", Mk, Vh)
    return out
