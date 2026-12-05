"""NEXUS Hybrid: prozedurale Animation der Figuren aus dem Drehbuch.

Für jeden Zeitpunkt t werden Pose und Mimik deterministisch berechnet (jeder Runner rendert unabhängig
einen Teil der Bilder, deshalb kein Zustand zwischen Bildern):
- Sprechen: Mundöffnung folgt der Lautstärke der Tonspur, dazu Kopfnicken im Silbenrhythmus
- Gesten je Emotion und Satz (erklären, fragen, zeigen, Kinn, Nacken reiben, winken, Handy halten/zeigen)
- Zuhören: Kopf und Oberkörper drehen sich zum Sprecher, Augen folgen, Reaktionen (nicken, zurücklehnen,
  Brauen hoch) auf den Ton des Satzes
- Blinzeln, Atmen, Gewichtsverlagerung
Übergänge werden geglättet, indem Zielwerte über ein kurzes Zeitfenster gemittelt werden.
"""
import math
from mathutils import Vector, Quaternion

FPS_ENV = 30.0
REST = {"R": Vector((-0.10, 0.03, -1.0)).normalized(), "L": Vector((0.10, 0.03, -1.0)).normalized()}
NAMEN = {"nex": "Nex", "mia": "Mia", "jonas": "Jonas", "robin": "Robin", "lea": "Lea", "can": "Can", "kiki": "Kiki"}
FRAGE_EMO = {"zweifelnd", "unsicher"}


def _h(s):
    v = 0
    for c in s:
        v = (v * 131 + ord(c)) % 1000003
    return v / 1000003.0


def _smoothstep(a, b, x):
    if b == a:
        return 1.0 if x >= b else 0.0
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def _lerp(a, b, t):
    return a + (b - a) * t


def _vlerp(a, b, t):
    return Vector(a).lerp(Vector(b), t)


class Regie:
    def __init__(self, plan, welt, figuren):
        self.zeilen = plan["zeilen"]
        self.env = plan["env"]
        self.welt = welt
        self.F = figuren
        self.cast = list(figuren.keys())
        self.ort = welt["name"]
        self.requisit = plan.get("requisit", {})

    # ---------------------------------------------------------------- Drehbuch-Abfragen
    def zeile_bei(self, t, vor=0.05, nach=0.12):
        for z in self.zeilen:
            if z["t0"] - vor <= t <= z["t1"] + nach:
                return z
        return None

    def letzte_zeile(self, t):
        best = None
        for z in self.zeilen:
            if z["t0"] <= t:
                best = z
        return best

    def lautstaerke(self, t):
        i = int(t * FPS_ENV)
        if 0 <= i < len(self.env):
            return self.env[i]
        return 0.0

    def spricht(self, k, t):
        z = self.zeile_bei(t, vor=0.0, nach=0.0)
        return z is not None and z["sprecher"] == k

    def adressat(self, z):
        if z is None:
            return None
        for k in self.cast:
            if k != z["sprecher"] and NAMEN.get(k, k.title()) in z["text"]:
                return k
        return None

    def pos(self, k):
        x, y, _ = self.welt["marks"][k]
        return Vector((x, y, self.F[k]["kopf_z"]))

    # ---------------------------------------------------------------- Blickziel
    def ziel(self, k, t):
        z = self.zeile_bei(t, vor=0.15, nach=0.3)
        if z is None:
            z = self.letzte_zeile(t)
        if z is None:
            return None
        sp = z["sprecher"]
        if sp == k:
            a = self.adressat(z)
            if a:
                return a
            andere = [c for c in self.cast if c != k]
            nah = sorted(andere, key=lambda c: (self.pos(c) - self.pos(k)).length)[:2]
            if not nah:
                return None
            phase = int((t - z["t0"]) / 1.7 + _h(k) * 3)
            return nah[phase % len(nah)]
        if sp in self.cast:
            return sp
        # Erzähler: Einstieg alle zum Handy-Träger, Schluss zur Kamera
        if z["i"] >= len(self.zeilen) - 2:
            return "kamera"
        traeger = self.handy_traeger(t)
        if traeger and traeger != k:
            return traeger
        return None

    def ziel_winkel(self, k, t):
        x, y, yaw = self.welt["marks"][k]
        zi = self.ziel(k, t)
        if zi is None:
            return 0.0, 0.0
        if zi == "kamera":
            d = Vector((0, -1, 0))
            dz = 0.0
        else:
            p = self.pos(zi)
            d = Vector((p.x - x, p.y - y, 0))
            dz = p.z - self.F[k]["kopf_z"]
            if d.length < 1e-3:
                return 0.0, 0.0
        welt_w = math.atan2(d.x, -d.y)
        rel = (welt_w - yaw + math.pi) % (2 * math.pi) - math.pi
        rel = max(-0.95, min(0.95, rel))
        pitch = -math.atan2(dz, max(0.5, d.length)) * 0.8 if zi != "kamera" else 0.0
        return rel, pitch

    # ---------------------------------------------------------------- Requisit Handy
    def handy_traeger(self, t):
        best = None
        for wechsel in self.requisit.get("handy", []):
            if t >= wechsel["t"]:
                best = wechsel["wer"]
        return best

    # ---------------------------------------------------------------- Geste
    def geste(self, k, t):
        z = self.zeile_bei(t, vor=0.0, nach=0.25)
        traeger = self.handy_traeger(t)
        if z is not None and z["sprecher"] == k:
            emo = z["emotion"]
            txt = z["text"]
            override = z.get("geste", {}).get(k) if isinstance(z.get("geste"), dict) else None
            if override:
                return override, z
            if traeger == k and ("Handy" in txt or "schaut" in txt.lower() or "hier" in txt):
                return "handy_zeigen", z
            if emo in ("wuetend", "provokant") and self.adressat(z):
                return "zeigen", z
            if txt.strip().endswith("?") or emo in FRAGE_EMO:
                return "frage", z
            if emo in ("nachdenklich",):
                return "kinn", z
            if emo in ("nervoes", "schuldig"):
                return "nacken", z
            if emo in ("traurig",):
                return "haengen", z
            if emo in ("aufgeregt",):
                return "beide", z
            if emo in ("entschlossen", "ueberzeugend", "überzeugend", "ernst", "provokant", "wuetend"):
                return "erklaeren", z
            return "erklaeren_leicht", z
        if z is not None and z["sprecher"] == "erzaehler" and z["i"] == len(self.zeilen) - 1 and k == self.cast[0]:
            return "winken", z
        if traeger == k:
            return "handy_halten", z
        return "ruhe", z

    def arm_richtung(self, k, t, seite):
        g, z = self.geste(k, t)
        e = self.lautstaerke(t) if self.spricht(k, t) else 0.0
        rest = REST[seite]
        m = -1 if seite == "R" else 1   # Spiegelung x
        sway = 0.04 * math.sin(t * 1.3 + _h(k + seite) * 6)
        rest = Vector((rest.x, rest.y + sway, rest.z)).normalized()
        if g == "ruhe":
            return rest
        if g == "handy_halten":
            return Vector((0.05, -0.8, -0.6)).normalized() if seite == "R" else rest
        if g == "handy_zeigen":
            return Vector((-0.1, -0.95, -0.02 + 0.08 * math.sin(t * 5))).normalized() if seite == "R" else rest
        if g == "erklaeren":
            if seite == "R":
                return _vlerp((-0.25, -0.75, -0.62), (-0.2, -0.95, -0.12), min(1, e * 1.2)).normalized()
            return Vector((0.14, -0.2, -0.97)).normalized()
        if g == "erklaeren_leicht":
            if seite == "R":
                return _vlerp((-0.2, -0.45, -0.87), (-0.25, -0.78, -0.55), min(1, e)).normalized()
            return rest
        if g == "beide":
            return _vlerp((0.45 * m, -0.6, -0.65), (0.5 * m, -0.85, -0.1), min(1, e * 1.1)).normalized()
        if g == "frage":
            return Vector((0.68 * m, -0.6, -0.42 + 0.06 * e)).normalized()
        if g == "kinn":
            return Vector((0.5, -0.75, 0.42)).normalized() if seite == "R" else Vector((0.25, -0.45, -0.85)).normalized()
        if g == "nacken":
            return Vector((-0.12, 0.2, 1.0)).normalized() if seite == "R" else rest
        if g == "haengen":
            return Vector((0.03 * m, 0.06, -1.0)).normalized()
        if g == "winken":
            return Vector((-0.5 + 0.28 * math.sin(t * 2 * math.pi * 2.2), -0.3, 0.8)).normalized() if seite == "R" else rest
        if g == "zeigen":
            a = self.adressat(z)
            if seite == "R" and a:
                rel, _ = self.ziel_winkel_fuer(k, a)
                return Vector((math.sin(rel), -math.cos(rel), 0.08 + 0.05 * math.sin(t * 7))).normalized()
            return rest
        return rest

    def ziel_winkel_fuer(self, k, a):
        x, y, yaw = self.welt["marks"][k]
        p = self.pos(a)
        d = Vector((p.x - x, p.y - y))
        welt_w = math.atan2(d.x, -d.y)
        rel = (welt_w - yaw + math.pi) % (2 * math.pi) - math.pi
        return rel, 0.0

    # ---------------------------------------------------------------- Reaktion (Zuhörer)
    def reaktion(self, k, t):
        z = self.zeile_bei(t, vor=0.0, nach=0.0)
        r = {"lehnen": 0.0, "nicken": 0.0, "brauen": 0.0, "neigen": 0.0}
        if z is None or z["sprecher"] == k:
            return r
        dt = t - z["t0"]
        w = _smoothstep(0.25, 0.6, dt) * (1 - _smoothstep(z["t1"] - z["t0"] + 0.1, z["t1"] - z["t0"] + 0.6, dt))
        emo = z["emotion"]
        txt = z["text"]
        if emo in ("provokant", "wuetend"):
            r["lehnen"] = -0.07 * w; r["brauen"] = -0.035 * w
        elif emo in ("aufgeregt",) or "Wartet" in txt:
            r["lehnen"] = 0.06 * w; r["brauen"] = 0.06 * w
        elif emo in ("entschlossen", "erleichtert", "sanft", "ueberzeugend", "überzeugend"):
            if 0.5 < dt < 1.7:
                r["nicken"] = 0.09 * math.sin((dt - 0.5) * 2 * math.pi * 1.6) * w
        elif emo in ("zweifelnd", "nachdenklich", "unsicher", "nervoes", "schuldig", "traurig"):
            r["neigen"] = 0.08 * w * (1 if _h(k + str(z["i"])) > 0.5 else -1)
            r["brauen"] = 0.02 * w
        return r

    # ---------------------------------------------------------------- Mimik
    def mimik(self, k, t):
        z = self.zeile_bei(t, vor=0.1, nach=0.4)
        emo = "neutral"
        if z is not None:
            emo = z["emotion"] if z["sprecher"] == k else {
                "provokant": "ernst", "wuetend": "ernst", "aufgeregt": "aufgeregt", "traurig": "traurig"}.get(z["emotion"], "neutral")
        kurve, br, br_tilt = 0.55, 0.0, 0.0
        if emo in ("aufgeregt", "erleichtert", "sanft"):
            kurve, br = 1.0, 0.05
        elif emo in ("traurig", "schuldig"):
            kurve, br, br_tilt = -0.6, 0.02, 0.18
        elif emo in ("wuetend", "provokant", "ernst"):
            kurve, br, br_tilt = -0.15, -0.035, -0.22
        elif emo in ("entschlossen", "ueberzeugend", "überzeugend"):
            kurve, br, br_tilt = 0.35, -0.015, -0.1
        elif emo in ("zweifelnd", "nachdenklich", "unsicher", "nervoes", "vorsichtig"):
            kurve, br, br_tilt = 0.1, 0.03, 0.12
        return kurve, br, br_tilt

    def blinzeln(self, k, t):
        off = _h(k) * 3.0
        per = 2.8 + _h(k + "p") * 2.2
        n = math.floor((t - off) / per)
        tb = off + n * per + _h(k + str(n)) * 0.8
        d = abs(t - tb)
        return max(0.0, 1.0 - d / 0.075) if d < 0.075 else 0.0

    # ---------------------------------------------------------------- Pose anwenden
    def _mittel(self, fn, t, fenster=0.32, n=7):
        acc = None
        for i in range(n):
            v = fn(t - fenster * i / (n - 1))
            acc = v if acc is None else acc + v
        return acc / n

    def anwenden(self, t):
        for k, F in self.F.items():
            # Blick (geglättet)
            yaw = self._mittel(lambda s: self.ziel_winkel(k, s)[0], t)
            pitch = self._mittel(lambda s: self.ziel_winkel(k, s)[1], t)
            rk = self.reaktion(k, t)
            spricht = self.spricht(k, t)
            e = self.lautstaerke(t) if spricht else 0.0
            e_s = self._mittel(lambda s: self.lautstaerke(s) if self.spricht(k, s) else 0.0, t, fenster=0.1, n=3)
            g, _ = self.geste(k, t)
            # Rumpf: Drehung zum Ziel, Lehnen, Atmen, Gewicht
            lean = self._mittel(lambda s: (0.035 if self.spricht(k, s) else 0.0) + self.reaktion(k, s)["lehnen"], t) + 0.04 * e_s + (0.08 if g == "haengen" else 0.0)
            roll = 0.025 * math.sin(t * 0.9 + _h(k) * 6)
            F["rumpf"].rotation_euler = (lean, roll, yaw * (0.15 if spricht else 0.25))
            atem = 1.0 + 0.012 * math.sin(t * 2 * math.pi / 3.8 + _h(k) * 6)
            F["rumpf"].scale = (1.0, 1.0, atem)
            F["beinR"].rotation_euler = (0, -roll * 0.6, 0)
            F["beinL"].rotation_euler = (0, -roll * 0.6, 0)
            # Kopf: Rest-Drehung, Nicken beim Sprechen, Reaktionen
            sad = 0.18 if g == "haengen" else 0.0
            if g == "handy_halten" and self.ziel(k, t) is None:
                sad = 0.25
            nod = rk["nicken"] + (0.05 * e_s + 0.03 * math.sin(t * 9.0) * e_s if spricht else 0.0)
            # Sprecher wendet sich nur halb ab (Gesicht bleibt für die Kamera sichtbar), Zuhörer drehen sich stärker
            kfac = 0.42 if spricht else 0.66
            F["kopf"].rotation_euler = (pitch + nod + sad, rk["neigen"] + 0.02 * math.sin(t * 0.7 + 2), yaw * kfac)
            # Augen: Blick + Blinzeln
            b = self.blinzeln(k, t)
            for eye, bl in zip(F["augen"], F["blick"]):
                eye.scale = (1.0, 1.0, max(0.08, 1.0 - 0.92 * b))
                bl.location = (max(-0.035, min(0.035, -yaw * 0.03)), 0.0, max(-0.025, min(0.03, -pitch * 0.04)))
            # Brauen
            kurve, br, tilt = self.mimik(k, t)
            br += rk["brauen"]
            for bp, base, sx in F["brauen"]:
                bp.location = (base[0], base[1], base[2] + br + 0.015 * e)
                bp.rotation_euler = (0, tilt * (1 if sx < 0 else -1), 0)
            # Mund
            offen = max(0.0, min(1.0, e))
            F["laecheln"].scale = (1.0, 1.0, kurve * (1.0 - 0.55 * offen) if abs(kurve) > 0.05 else 0.05)
            s = 0.0001 if offen < 0.06 else 1.0
            F["mund_offen"].scale = (s * (0.85 + 0.25 * offen), s, s * max(0.05, offen * 1.15))
            # Arme
            for seite in ("R", "L"):
                d = self._mittel(lambda s_: self.arm_richtung(k, s_, seite), t, fenster=0.3, n=6)
                if d.length < 1e-4:
                    d = REST[seite]
                F["arm" + seite].rotation_quaternion = Vector((0, 0, -1)).rotation_difference(d.normalized())
            # Handy
            tr = self.handy_traeger(t)
            vis = tr == k
            for ob in [F["handy"]] + list(F["handy"].children):
                ob.hide_render = not vis
