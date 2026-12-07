"""NEXUS film – direction logic without Blender (testable): from the film file and the timed dialogue it
computes, for every moment t, where each character stands, which way it faces, which motion clip plays,
the facial expression, the mouth opening, blinking, and which camera shot is active with concrete camera
position, target and lens. film.py (Blender) only applies these values and renders.
"""
import json
import math
import os
import sys

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "bibliothek"))
import posen as P  # noqa: E402

LEG_H = 2.0
G = 0.34                         # figure scale (hy_figur): standing height about 1.84 m
GEH_TEMPO = 1.70 * LEG_H * G     # m/s, matches the stride of posen.gehen (no foot sliding)
KOPF_Z = (4.0 + 0.05 + 0.13 + 1.05 / 2) * G      # head centre height
KOPF_OBEN = KOPF_Z + 0.42
DREH_S = 0.9          # integration window for turning (run 10 QC: 0.45 s + fast walk factor snapped the first turn)
ARM_HOCH = {"jubeln", "haende_hoch_schock", "winken", "lachen_koerper", "facepalm"}
MUND = {"A": 0.04, "B": 0.22, "C": 0.42, "D": 0.78, "E": 0.5, "F": 0.28, "G": 0.18, "H": 0.38, "X": 0.0}
EMOTION_MIMIK = {"excited": "begeistert", "suspicious": "skeptisch", "nervous": "verlegen", "shocked": "schock",
                 "surprised": "schock", "embarrassed": "verlegen", "funny": "lachen", "proud": "cool", "happy": "freude",
                 "neutral": "neutral", "angry": "wut", "sad": "traurig", "scared": "angst"}


def _ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def _winkel_diff(a, b):
    return (b - a + math.pi) % (2 * math.pi) - math.pi


def yaw_zu(dx, dy):
    """Figure front is local -Y: yaw so that the front points along (dx, dy)."""
    return math.atan2(dx, -dy)


def front(yaw):
    return (math.sin(yaw), -math.cos(yaw))


# Full render QC (run #3): gestures came in and went out within 3-4 frames (arms flying into close-ups).
# One-shot clips now play slower (tempo < 1), held gestures stay until the line ends, blends last 0.45 s.
GESTEN_TEMPO = {"haende_hoch_schock": 0.6, "nicken": 0.85, "kopfschuetteln": 0.7, "jubeln": 0.45, "lachen_koerper": 0.6}
HALTEN = {"arme_verschraenken"}


class _RuhigeSpur(P.Spur):
    def bei(self, t):
        idx = -1
        for i, (s_, _) in enumerate(self.e):
            if s_ <= t:
                idx = i
        if idx < 0:
            return P.pose("stehen_idle", t)

        def clip_pose(i):
            s_, clip = self.e[i]
            if clip not in P.EINMAL:
                return P.pose(clip, t - s_, ruhe_t=t)
            tempo = GESTEN_TEMPO.get(clip, 0.5)
            keys, schnapp = P.EINMAL[clip]()
            # overshoot ("schnapp") only for the shock jolt; everything else eases in and out
            q = P._schluessel((t - s_) * tempo, keys, False)          # no overshoot snaps (run 8 QC)
            basis = P.atmen(t)
            return {g: q[g] + basis[g] for g in P.GELENKE}
        s_, _ = self.e[idx]
        neu = clip_pose(idx)
        if idx > 0 and t - s_ < self.ub:
            return P.ueberblenden(clip_pose(idx - 1), neu, t - s_, self.ub)
        return neu


class Film:
    def __init__(self, film, zeilen, fps=24):
        self.f = film
        self.fps = fps
        self.z = {e["id"]: e for e in zeilen["zeilen"]}
        self.zeilen = [dict(zl, **self.z[zl["id"]]) for zl in film["zeilen"]]
        self.dauer = zeilen["dauer_s"]
        self.figuren = list(film["besetzung"])
        self._gehen()
        self._spuren()
        self._shots()
        self._enthuellung()

    # ------------------------------------------------------------- walking + positions
    def _gehen(self):
        self.wege = {k: [] for k in self.figuren}
        for zl in self.zeilen:
            for g in zl.get("gehen", []):
                t0 = zl["t0"] + g["start"]
                dx, dy = g["nach"][0] - g["von"][0], g["nach"][1] - g["von"][1]
                d = math.hypot(dx, dy)
                self.wege[g["figur"]].append({"t0": t0, "t1": t0 + d / GEH_TEMPO, "von": g["von"], "nach": g["nach"], "yaw": yaw_zu(dx, dy)})
        for k in self.wege:
            self.wege[k].sort(key=lambda w: w["t0"])

    def pos(self, k, t):
        p = self.f["start_positionen"][k]
        for w in self.wege[k]:
            if t < w["t0"]:
                break
            # speed eases in/out over 0.25 s at both ends, like the leg cross-fade
            dauer = w["t1"] - w["t0"]
            if t >= w["t1"]:
                p = w["nach"]
                continue
            u = (t - w["t0"]) / dauer
            ramp = 0.25 / dauer
            # position along path with trapezoidal speed profile (integrated)
            if u < ramp:
                s = u * u / (2 * ramp)
            elif u > 1 - ramp:
                # (full render v2 QC: the old formula jumped by ramp*distance at the start of the slow-down = teleport)
                s = (1 - ramp) - (1 - u) ** 2 / (2 * ramp)
            else:
                s = u - ramp / 2
            s /= (1 - ramp)
            p = (w["von"][0] + (w["nach"][0] - w["von"][0]) * s, w["von"][1] + (w["nach"][1] - w["von"][1]) * s)
        return tuple(p)

    def geht(self, k, t):
        return next((w for w in self.wege[k] if w["t0"] <= t < w["t1"]), None)

    def anwesend(self, k, t):
        p = self.pos(k, t)
        return abs(p[0]) < 55 and abs(p[1]) < 55

    def zeile_bei(self, t):
        aktiv = None
        for zl in self.zeilen:
            if zl["t0"] - 0.25 <= t:
                aktiv = zl
        return aktiv or self.zeilen[0]

    # ------------------------------------------------------------- facing
    def _ziel_yaw(self, k, t):
        w = self.geht(k, t)
        if w:
            return w["yaw"]
        zl = self.zeile_bei(t)
        p = self.pos(k, t)
        if k == zl["sprecher"]:
            if zl.get("zeigt_auf") and zl["t0"] <= t <= zl["t1"]:
                return yaw_zu(zl["zeigt_auf"][0] - p[0], zl["zeigt_auf"][1] - p[1])
            if k in zl.get("blick_zur_kamera", []):
                return yaw_zu(0.15, -1.0)
            andere = [o for o in self.figuren if o != k and self.anwesend(o, t)]
            if zl.get("zeigt_auf_figur") in andere:
                ziel = zl["zeigt_auf_figur"]
            else:
                ziel = min(andere, key=lambda o: math.dist(p, self.pos(o, t))) if andere else None
        else:
            ziel = zl["sprecher"] if self.anwesend(zl["sprecher"], t) and zl["sprecher"] != k else None
        if ziel is None:
            return yaw_zu(0.0, -1.0)
        q = self.pos(ziel, t)
        roh = yaw_zu(q[0] - p[0], q[1] - p[1])
        kamera = yaw_zu(0.0, -1.0)            # cheat 30 % toward the street side (camera side)
        return roh + _winkel_diff(roh, kamera) * 0.3

    def yaw(self, k, t):
        """Smooth turning: follows the target with a 0.45 s ease after every change."""
        schritt = 1.0 / self.fps
        t_a = max(0.0, t - DREH_S)
        y = y2 = self._ziel_yaw(k, t_a)
        n = max(1, int(round((t - t_a) / schritt)))
        for i in range(1, n + 1):        # two cascaded filters: the turn eases in and out (run 10 QC)
            tt = t_a + i * schritt
            ziel = self._ziel_yaw(k, tt)
            a = 0.3 if not self.geht(k, tt) else 0.38
            y = y + _winkel_diff(y, ziel) * a
            y2 = y2 + _winkel_diff(y2, y) * a
        return y2

    # ------------------------------------------------------------- motion clips + face
    def _spuren(self):
        self.spur = {}
        self.mimik_plan = {k: [(0.0, "neutral")] for k in self.figuren}
        for k in self.figuren:
            e = [(0.0, "stehen_idle")]
            for zl in self.zeilen:
                dauer = zl["t1"] - zl["t0"]
                if zl["sprecher"] == k:
                    tg = zl["t0"] + dauer * zl.get("geste_anteil", 0.06)
                    geste = zl.get("geste", "stehen_idle")
                    e.append((tg, geste))
                    if P.clip_dauer(geste) < 1e6:
                        ende = tg + P.clip_dauer(geste) / GESTEN_TEMPO.get(geste, 0.5) + 0.15
                        if geste in HALTEN:            # held gestures stay until shortly before the line ends
                            ende = max(ende, zl["t1"] - 0.25)
                        e.append((ende, "stehen_idle"))
                    self.mimik_plan[k].append((zl["t0"] - 0.1, EMOTION_MIMIK.get(zl["emotion"], "neutral")))
                else:
                    # listeners: small nod on roughly every third line, otherwise breathing idle
                    if (zl["id"] + len(k)) % 3 == 0 and dauer > 2.0:
                        e.append((zl["t0"] + dauer * 0.45, "nicken"))
                        e.append((zl["t0"] + dauer * 0.45 + P.clip_dauer("nicken") + 0.1, "atmen_wippen"))
                    reakt = {"surprised": "schock", "shocked": "skeptisch", "happy": "freude", "funny": "lachen"}.get(zl["emotion"], "neutral")
                    self.mimik_plan[k].append((zl["t0"] + 0.3, reakt))
            # walking overrides gestures
            for w in self.wege[k]:
                e = [x for x in e if not (w["t0"] - 0.05 <= x[0] < w["t1"])]
                e.append((w["t0"], "gehen"))
                e.append((w["t1"], "stehen_idle"))
            self.spur[k] = _RuhigeSpur(sorted(e), ueberblendung=0.6)
            self.mimik_plan[k].sort()

    def pose(self, k, t):
        p = dict(self.spur[k].bei(t))
        p["wurzel_vor"] = 0.0
        return p

    def mimik(self, k, t):
        """(previous expression, current expression, blend 0..1)."""
        mp = self.mimik_plan[k]
        i = max(j for j, (s, _) in enumerate(mp) if s <= t) if t >= mp[0][0] else 0
        alt = mp[i - 1][1] if i > 0 else mp[i][1]
        return alt, mp[i][1], min(1.0, (t - mp[i][0]) / 0.2)

    def mund(self, k, t):
        """Mouth opening from Rhubarb cues (smoothed); 0 when the character is not speaking."""
        for zl in self.zeilen:
            if zl["sprecher"] != k or not (zl["t0"] - 0.02 <= t <= zl["t1"] + 0.02):
                continue
            cues = zl.get("mund") or []
            if not cues:
                return 0.35 + 0.25 * math.sin(t * 19.0) if zl["t0"] <= t <= zl["t1"] else 0.0
            wert, vorher, t_c = 0.0, 0.0, cues[0][0]
            for tc, v in cues:
                if tc <= t:
                    vorher, wert, t_c = wert, MUND.get(v, 0.0), tc
            return vorher + (wert - vorher) * _ease((t - t_c) / 0.05)
        return 0.0

    def blinzeln(self, k, t):
        """0 = open, 1 = closed. Deterministic blink every 2.6–4.4 s, 0.14 s long."""
        seed = sum(map(ord, k))
        periode = 2.6 + (seed % 19) / 10.0
        phase = (t + seed * 0.37) % periode
        return max(0.0, 1 - abs(phase - 0.07) / 0.07) if phase < 0.14 else 0.0

    # ------------------------------------------------------------- reveal (gift in the snowman)
    def _enthuellung(self):
        self.t_enthuellung = None
        for zl in self.zeilen:
            if "enthuellung_anteil" in zl:
                self.t_enthuellung = zl["t0"] + (zl["t1"] - zl["t0"]) * zl["enthuellung_anteil"]

    # ------------------------------------------------------------- camera
    def _shots(self):
        roh = []
        for i, zl in enumerate(self.zeilen):
            ende = self.zeilen[i + 1]["t0"] if i + 1 < len(self.zeilen) else self.dauer
            frueh = min([zl["t0"] + g["start"] for g in zl.get("gehen", [])] + [zl["t0"]])
            for s in zl["shots"]:
                a = s.get("anteil", 0.0)
                t = frueh if a < 0 else zl["t0"] + (zl["t1"] - zl["t0"]) * a
                roh.append(dict(s, t=t, zeile=zl["id"]))
        roh.sort(key=lambda s: s["t"])
        roh[0]["t"] = 0.0
        self.shotliste = []
        for i, s in enumerate(roh):
            t1 = roh[i + 1]["t"] if i + 1 < len(roh) else self.dauer
            if t1 - s["t"] < 0.35 and self.shotliste:      # too short: merge into previous
                continue
            self.shotliste.append(dict(s, t0=s["t"], t1=t1))
        for a, b in zip(self.shotliste, self.shotliste[1:]):
            a["t1"] = b["t0"]
        self.shotliste[-1]["t1"] = self.dauer

    def shot_bei(self, t):
        for s in self.shotliste:
            if s["t0"] <= t < s["t1"]:
                return s
        return self.shotliste[-1]

    def _punkte(self, k, t, arme):
        """Points that must be in frame for character k (head top, chest, hands if arms are up)."""
        x, y = self.pos(k, t)
        pts = [(x, y, KOPF_OBEN), (x, y, KOPF_Z * 0.62)]
        if arme:
            fx, fy = front(self.yaw(k, t))
            sx, sy = -fy, fx
            pts += [(x + sx * 0.8, y + sy * 0.8, KOPF_OBEN + 0.25), (x - sx * 0.8, y - sy * 0.8, KOPF_OBEN + 0.25),
                    (x + fx * 0.5, y + fy * 0.5, KOPF_Z)]
        return pts

    def _arme_hoch(self, k, s):
        zl = next(z for z in self.zeilen if z["id"] == s["zeile"])
        return zl["sprecher"] == k and zl.get("geste") in ARM_HOCH

    def _arme_vorn(self, k, s):
        zl = next(z for z in self.zeilen if z["id"] == s["zeile"])
        return zl["sprecher"] == k and zl.get("geste") in HALTEN

    def _verdeckt(self, pos, ziel, t, ausser=()):
        """True if the camera sits inside another present character or one blocks the view to the target."""
        for k in self.figuren:
            if k in ausser or not self.anwesend(k, t):
                continue
            x, y = self.pos(k, t)
            # run 13 QC: 0.7 m let a raised arm of a neighbour cover the lens (8 black frames)
            if math.hypot(pos[0] - x, pos[1] - y) < 1.1:
                return True
            dx, dy = ziel[0] - pos[0], ziel[1] - pos[1]
            L = dx * dx + dy * dy
            if L < 1e-6:
                continue
            u = ((x - pos[0]) * dx + (y - pos[1]) * dy) / L
            if 0.05 < u < 0.95:
                z = pos[2] + (ziel[2] - pos[2]) * u
                if z < KOPF_OBEN and math.hypot(pos[0] + dx * u - x, pos[1] + dy * u - y) < 0.42:
                    return True
        return False

    def _gruppe_verdeckt(self, s, t):
        pos, _, _ = self._kamera_roh(t)
        for k in s["an"]:
            if self.anwesend(k, t):
                x, y = self.pos(k, t)
                if self._verdeckt(pos, [x, y, KOPF_Z], t, ausser=(k,)):
                    return 1
        return 0

    def kamera(self, t):
        """Tracking shots are averaged over a short time window (deterministic, so every render job gets the
        same camera) - the raw tracking camera jumps when a walk segment ends or the lead turns."""
        s = self.shot_bei(t)
        if s["typ"] != "verfolgung":
            return self._kamera_roh(t)
        # run 12 QC: the old 25 samples were spread over a window that moved with t, so a jump in the raw camera
        # was picked up in steps every 2-3 frames (visible judder). Now: samples on a fixed grid anchored to the
        # shot start, weighted with a smooth Hann kernel around t -> the average changes continuously.
        R, dt = 1.2, 1.0 / 48
        cache = s.setdefault("_roh", {})
        j0 = max(0, int(math.ceil((t - R - s["t0"]) / dt)))
        j1 = int(math.floor((min(t + R, s["t1"] - 1e-3) - s["t0"]) / dt))
        sp, sz, W = [0.0, 0.0, 0.0], [0.0, 0.0, 0.0], 0.0
        lens = None
        for j in range(j0, j1 + 1):
            tj = s["t0"] + j * dt
            w = 0.5 + 0.5 * math.cos(math.pi * (tj - t) / R)
            if w <= 0:
                continue
            if j not in cache:
                cache[j] = self._kamera_roh(tj)
            p_, z_, l_ = cache[j]
            lens = lens or l_
            for i in range(3):
                sp[i] += w * p_[i]
                sz[i] += w * z_[i]
            W += w
        if W <= 0:
            return self._kamera_roh(t)
        return [v / W for v in sp], [v / W for v in sz], lens

    def _kamera_roh(self, t):
        """Camera position, look-at target and lens for time t (cuts at shot boundaries, gentle push-in inside a shot)."""
        s = self.shot_bei(t)
        u = (t - s["t0"]) / max(0.01, s["t1"] - s["t0"])
        typ = s["typ"]
        if typ in ("total", "boden"):
            pos, ziel = list(s["pos"]), list(s["blick"])
            vor = [(ziel[i] - pos[i]) * 0.035 * _ease(u) for i in range(3)]
            return [pos[i] + vor[i] for i in range(3)], ziel, s.get("lens", 26)
        figs = [k for k in s["an"] if k in self.figuren]
        tt = t if typ == "verfolgung" else s["t0"] + 0.5 * (s["t1"] - s["t0"])   # framing fixed per shot, except tracking
        if typ == "nah" and any(self._arme_hoch(k, s) or self._arme_vorn(k, s) for k in figs):
            typ = "halbnah"            # run 10 QC: crossed arms filled the close-up with two huge hands
        if typ in ("nah", "reaktion", "halbnah"):
            k = figs[0]
            x, y = self.pos(k, tt)
            yw = self.yaw(k, tt) if typ != "reaktion" else self._ziel_yaw(k, tt)
            seite0 = {"vorne": 0.0, "links": 0.55, "rechts": -0.55}.get(s.get("von", "vorne"), 0.0)
            lens = {"nah": 50, "reaktion": 50, "halbnah": 38}[typ]
            # visible frame height: close-up = head and shoulders, medium = to the waist (probe 1: 0.62 m cut the head)
            hoehe = 1.2 if typ != "halbnah" else 1.75
            if typ == "halbnah" and self._arme_hoch(k, s):
                hoehe = 2.15
            tan_v = 18.0 / lens
            d = (hoehe / 2) * 1.12 / tan_v
            ziel_z = KOPF_OBEN + 0.12 - hoehe / 2          # a little headroom above the hat
            seiten = (seite0, seite0 + 0.6, seite0 - 0.6, seite0 + 1.1, seite0 - 1.1)
            if "_seite" not in s:          # one side per shot, free over the whole shot (no jump inside a shot)
                s["_seite"] = seite0
                for seite in seiten:
                    fx, fy = front(yw + seite + 0.18)
                    pos = [x + fx * d, y + fy * d, ziel_z + 0.06]
                    if not any(self._verdeckt(pos, [x, y, ziel_z], s["t0"] + (s["t1"] - s["t0"]) * j / 6, ausser=(k,))
                               for j in range(7)):
                        s["_seite"] = seite
                        break
            fx, fy = front(yw + s["_seite"] + 0.18)
            pos = [x + fx * d, y + fy * d, ziel_z + 0.06]
            ziel = [x, y, ziel_z]
        elif typ == "ots":
            # camera on a circle around the listener b, rotated ~14 deg away from the axis b->a and 1.5 m behind a:
            # the foreground shoulder of a then stays at the frame edge instead of covering the middle (probe 1+2)
            a, b = figs[0], figs[1]
            pa, pb = self.pos(a, tt), self.pos(b, tt)
            dx, dy = pa[0] - pb[0], pa[1] - pb[1]
            L = math.hypot(dx, dy) or 1.0
            ang = math.atan2(dy, dx)
            D = L + 1.5
            for th in (0.24, -0.24, 0.4, -0.4):
                pos = [pb[0] + math.cos(ang + th) * D, pb[1] + math.sin(ang + th) * D, KOPF_Z + 0.12]
                if pos[1] < pb[1] + 1.0 or abs(th) > 0.3:          # prefer the street side
                    break
            ziel = [pb[0], pb[1], KOPF_Z - 0.08]
            lens = 45
        else:                              # zwei, drei, verfolgung
            pts = []
            for k in figs:
                pts += self._punkte(k, tt, self._arme_hoch(k, s))
            cx = sum(p[0] for p in pts) / len(pts)
            cy = sum(p[1] for p in pts) / len(pts)
            if typ == "verfolgung":
                w = self.geht(figs[0], tt) or (self.wege[figs[0]][-1] if self.wege[figs[0]] else None)
                fx, fy = front(w["yaw"]) if w else (1.0, 0.0)
                rx, ry = fy, -fx           # right of walking direction
                if ry > 0:
                    rx, ry = -rx, -ry
                kands = [(rx * 0.85 + fx * 0.52, ry * 0.85 + fy * 0.52), (rx * 0.55 + fx * 0.85, ry * 0.55 + fy * 0.85),
                         (rx * 0.95 - fx * 0.3, ry * 0.95 - fy * 0.3), (-rx * 0.85 + fx * 0.52, -ry * 0.85 + fy * 0.52)]
                if "_wahl" not in s:       # one direction per shot (no jumps): the one where nobody blocks the lead
                    best = None
                    for i in range(len(kands)):
                        s["_wahl"] = i
                        n = sum(self._gruppe_verdeckt(s, s["t0"] + (s["t1"] - s["t0"]) * (j + 0.5) / 8) for j in range(8))
                        if best is None or n < best[0]:
                            best = (n, i)
                        if n == 0:
                            break
                    s["_wahl"] = best[1]
                richt = kands[s["_wahl"]]
                lens = 30
            else:
                if len(figs) >= 2:
                    pa, pb = self.pos(figs[0], tt), self.pos(figs[-1], tt)
                    ax_, ay_ = pb[0] - pa[0], pb[1] - pa[1]
                    n = math.hypot(ax_, ay_) or 1.0
                    richt = (ay_ / n, -ax_ / n)
                    if richt[1] > 0:
                        richt = (-richt[0], -richt[1])
                else:
                    richt = (0.0, -1.0)
                lens = 32 if typ == "drei" else 35
            n = math.hypot(*richt)
            richt = (richt[0] / n, richt[1] / n)
            tan_v = 18.0 / lens
            tan_h = tan_v * 9 / 16
            rechts = (-richt[1], richt[0])
            breite = max(abs((p[0] - cx) * rechts[0] + (p[1] - cy) * rechts[1]) for p in pts) + 0.35
            hoehe = (max(p[2] for p in pts) - 0.0) / 2 + 0.2
            d = max(breite / tan_h, hoehe / tan_v) * 1.08
            ziel_z = max(p[2] for p in pts) / 2 + 0.15
            pos = [cx + richt[0] * d, cy + richt[1] * d, ziel_z + 0.25]
            ziel = [cx, cy, ziel_z]
        # gentle push-in (reference: light push-in is the most common camera move)
        if s["typ"] != "verfolgung":
            for i in range(3):
                pos[i] += (ziel[i] - pos[i]) * 0.05 * _ease(u)
        return pos, ziel, lens

    # ------------------------------------------------------------- sound effects for the mix
    def geraeusche(self):
        g = []
        for k, ws in self.wege.items():
            for w in ws:
                t = w["t0"] + 0.15
                while t < w["t1"]:
                    g.append({"t": round(t, 3), "geraeusch": "schritte", "grund": k})
                    t += 1.1
        for s in self.shotliste[1:]:
            if s["typ"] in ("total", "verfolgung"):
                g.append({"t": round(max(0.0, s["t0"] - 0.08), 3), "geraeusch": "whoosh", "grund": "cut"})
        if self.t_enthuellung:
            g.append({"t": round(self.t_enthuellung, 3), "geraeusch": "pop", "grund": "reveal"})
            g.append({"t": round(self.t_enthuellung + 0.05, 3), "geraeusch": "konfetti", "grund": "reveal"})
        return sorted(g, key=lambda x: x["t"])


def lade(film_pfad, zeilen_pfad):
    with open(film_pfad, encoding="utf-8") as f:
        film = json.load(f)
    with open(zeilen_pfad, encoding="utf-8") as f:
        zeilen = json.load(f)
    return Film(film, zeilen, film.get("fps", 24))
