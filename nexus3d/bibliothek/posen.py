"""Bewegungsbibliothek für die Blockfiguren: Gehen, Rennen, Springen, Gesten und Reaktionen.

Stil wie in den Referenzen: klare Posen, schnell erreicht (Pose-zu-Pose), mit Ausholen (Antizipation)
und leichtem Überschwingen, danach kurzes Halten. Ergebnis ist ein Gelenk-Dict je Zeitpunkt, das ein
Renderer (Blender, 2D-Vorschau) auf die Figur anwendet. Reines Python, keine Abhängigkeiten.

Gelenke (Winkel in Grad, Figur schaut nach -Y, rechte Körperseite = -X):
  wurzel_z    Hüpfen/Federn (Figurenhöhen-Einheiten, 1.0 = Beinlänge)
  wurzel_vor  Vorwärtsweg seit Clipstart (Beinlängen)
  rumpf_x     Vorlehnen (+) / Zurücklehnen (-)        rumpf_z  Drehen um die Hochachse
  kopf_x      Nicken (+ nach unten)  kopf_y  Neigen  kopf_z  Kopfdrehen
  armR_x, armL_x  Arm vor (+) / zurück (-) aus der Hängeposition
  armR_y, armL_y  Arm seitlich abspreizen (+ = nach außen)
  bein R/L _x     Bein vor (+) / zurück (-)
  knie        Einknicken beider Beine (0..1, für Hocke/Landung)
"""
import math

GELENKE = ("wurzel_z", "wurzel_vor", "rumpf_x", "rumpf_z", "kopf_x", "kopf_y", "kopf_z",
           "armR_x", "armR_y", "armL_x", "armL_y", "beinR_x", "beinL_x", "knie")
NULL = {g: 0.0 for g in GELENKE}


def _ease_in_out(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def _ease_out_back(x, s=1.70158):
    x = min(1.0, max(0.0, x)) - 1
    return 1 + (s + 1) * x ** 3 + s * x ** 2


def _p(**kw):
    d = dict(NULL)
    d.update(kw)
    return d


def _mix(a, b, w):
    return {g: a[g] + (b[g] - a[g]) * w for g in GELENKE}


def _schluessel(t, keys, schnapp=True):
    """keys: Liste (zeit, pose). Interpolation mit Überschwingen (schnapp) oder weich."""
    if t <= keys[0][0]:
        return dict(keys[0][1])
    for (t0, p0), (t1, p1) in zip(keys, keys[1:]):
        if t <= t1:
            x = (t - t0) / max(1e-6, t1 - t0)
            w = _ease_out_back(x, 1.2) if schnapp else _ease_in_out(x)
            return _mix(p0, p1, w)
    return dict(keys[-1][1])


# ------------------------------------------------------------------ Zyklen

def gehen(t, tempo=1.0):
    ph = 2 * math.pi * t / (1.1 / tempo)
    s = math.sin(ph)
    # Arme schwingen gegengleich zu den Beinen, etwas weiter nach vorn als nach hinten und leicht verzögert
    # (Pendel an der Schulter); Rumpf dreht gegen die Hüfte, Kopf bleibt ruhig.
    a = math.sin(ph - 0.25)
    vor = lambda w: w if w > 0 else 0.75 * w      # arm_x > 0 = nach vorn; nach hinten schwingt der Arm kürzer
    return _p(wurzel_z=0.035 * abs(math.cos(ph)), wurzel_vor=1.70 * t * tempo, rumpf_x=3, rumpf_z=5 * s,
              kopf_z=-3 * s, armR_x=vor(-36 * a), armL_x=vor(36 * a), armR_y=8, armL_y=8,
              beinR_x=28 * s, beinL_x=-28 * s)


def rennen(t, tempo=1.0):
    ph = 2 * math.pi * t / (0.7 / tempo)
    s = math.sin(ph)
    return _p(wurzel_z=0.09 * abs(math.cos(ph)), wurzel_vor=4.0 * t * tempo, rumpf_x=12, rumpf_z=7 * s,
              kopf_x=-6, armR_x=-50 * s, armL_x=50 * s, armR_y=10, armL_y=10, beinR_x=45 * s, beinL_x=-45 * s, knie=0.15)


def atmen(t):
    s = math.sin(2 * math.pi * t / 3.2)
    return _p(wurzel_z=0.006 * s, rumpf_x=0.8 * s, armR_y=3 + 0.8 * s, armL_y=3 + 0.8 * s, kopf_x=0.6 * s)


def stehen(t):
    p = atmen(t)
    p["kopf_z"] = 4 * math.sin(2 * math.pi * t / 5.5)
    return p


def tanzen(t):
    ph = 2 * math.pi * t / 0.5
    s, c = math.sin(ph), math.cos(ph / 2)
    return _p(wurzel_z=0.05 * abs(s), rumpf_z=14 * c, kopf_y=8 * c, armR_x=60 + 40 * s, armL_x=60 - 40 * s,
              armR_y=30, armL_y=30, beinR_x=10 * s, beinL_x=-10 * s, knie=0.2 * abs(s))


# ------------------------------------------------------------------ Einmal-Clips (Posen)

def _springen():
    hocke = _p(wurzel_z=-0.12, knie=0.6, rumpf_x=14, armR_x=-35, armL_x=-35)
    luft = _p(wurzel_z=0.55, rumpf_x=-4, armR_x=150, armL_x=150, armR_y=20, armL_y=20, beinR_x=10, beinL_x=-6)
    land = _p(wurzel_z=-0.1, knie=0.5, rumpf_x=10, armR_x=30, armL_x=30, armR_y=35, armL_y=35)
    return [(0, NULL), (0.18, hocke), (0.42, luft), (0.62, luft), (0.75, land), (0.95, NULL)], False


def _zeigen():
    aus = _p(rumpf_z=-10, armR_x=-15, armR_y=10, kopf_z=-6)
    zeig = _p(rumpf_z=8, armR_x=88, armR_y=-8, kopf_z=10, rumpf_x=4)
    return [(0, NULL), (0.12, aus), (0.28, zeig), (0.85, zeig), (1.0, _p(armR_x=60, rumpf_z=4))], True


def _winken():
    hoch = _p(armR_x=20, armR_y=150, kopf_y=-6)
    keys = [(0, NULL), (0.18, hoch)]
    for i in range(4):
        keys.append((0.18 + 0.2 * (i + 0.5), _p(armR_x=20, armR_y=150 + (18 if i % 2 == 0 else -18), kopf_y=-6)))
    keys.append((1.2, _p(armR_y=40)))
    return keys, False


def _jubeln():
    hocke = _p(wurzel_z=-0.06, knie=0.35, armR_x=-20, armL_x=-20)
    hoch = _p(wurzel_z=0.22, armR_x=170, armL_x=170, armR_y=25, armL_y=25, kopf_x=-12, rumpf_x=-6)
    tief = _p(wurzel_z=0.0, armR_x=165, armL_x=165, armR_y=35, armL_y=35, kopf_x=-10)
    return [(0, NULL), (0.12, hocke), (0.3, hoch), (0.55, tief), (0.75, hoch), (1.0, tief), (1.4, _p(armR_x=40, armL_x=40))], True


def _kopfschuetteln():
    keys = [(0, NULL)]
    for i in range(5):
        keys.append((0.08 + i * 0.15, _p(kopf_z=(22 if i % 2 == 0 else -22), kopf_x=4, rumpf_z=(4 if i % 2 == 0 else -4))))
    keys.append((0.9, NULL))
    return keys, False


def _nicken():
    return [(0, NULL), (0.15, _p(kopf_x=18)), (0.3, _p(kopf_x=-4)), (0.45, _p(kopf_x=14)), (0.7, NULL)], False


def _achselzucken():
    oben = _p(wurzel_z=0.02, armR_x=35, armL_x=35, armR_y=40, armL_y=40, kopf_y=10, rumpf_x=-3)
    return [(0, NULL), (0.18, oben), (0.6, oben), (0.9, NULL)], True


def _arme_verschraenken():
    v = _p(armR_x=70, armL_x=70, armR_y=-55, armL_y=-55, kopf_x=-6, kopf_z=-12, rumpf_x=-4)
    return [(0, NULL), (0.25, v), (1.0, v)], True


def _schock():
    ruck = _p(wurzel_z=0.08, rumpf_x=-12, armR_x=120, armL_x=120, armR_y=45, armL_y=45, kopf_x=-10)
    return [(0, NULL), (0.1, ruck), (0.55, ruck), (0.8, _p(rumpf_x=-6, armR_x=90, armL_x=90, armR_y=30, armL_y=30))], True


def _facepalm():
    hand = _p(armR_x=135, armR_y=-25, kopf_x=22, rumpf_x=10)
    return [(0, NULL), (0.25, hand), (0.95, hand), (1.2, NULL)], True


def _lachen():
    keys = [(0, NULL)]
    for i in range(6):
        keys.append((0.1 + i * 0.2, _p(rumpf_x=(-10 if i % 2 == 0 else 6), kopf_x=(-14 if i % 2 == 0 else 4),
                                        wurzel_z=0.02 * (i % 2), armR_x=30, armL_x=30, armR_y=-20, armL_y=-20)))
    keys.append((1.4, NULL))
    return keys, False


def _hinfallen():
    stolper = _p(rumpf_x=25, armR_x=80, armL_x=80, armR_y=40, armL_y=40, beinR_x=35, beinL_x=-20)
    liegen = _p(wurzel_z=-0.85, rumpf_x=88, armR_x=170, armL_x=170, armR_y=20, armL_y=20, beinR_x=-10, beinL_x=-10)
    return [(0, NULL), (0.25, stolper), (0.6, liegen), (1.2, liegen)], False


def _sitzen():
    s = _p(wurzel_z=-0.45, beinR_x=88, beinL_x=88, knie=0.9, armR_x=40, armL_x=40, rumpf_x=-3)
    return [(0, NULL), (0.4, s), (2.0, s)], False


def _geben():
    hin = _p(armR_x=80, armR_y=-10, rumpf_x=8, rumpf_z=10, kopf_x=6)
    return [(0, NULL), (0.25, hin), (0.85, hin), (1.2, _p(armR_x=20))], True


def _husten():
    vor = _p(rumpf_x=22, kopf_x=18, armR_x=110, armR_y=-30, wurzel_z=-0.03)
    return [(0, NULL), (0.1, _p(rumpf_x=-8, kopf_x=-12)), (0.25, vor), (0.4, _p(rumpf_x=6)), (0.5, vor), (0.8, NULL)], True


def _telefonieren():
    t = _p(armR_x=150, armR_y=-35, kopf_y=-10, kopf_z=6)
    return [(0, NULL), (0.3, t), (2.0, t)], False


def _schlafen():
    s = _p(kopf_x=28, kopf_y=14, rumpf_x=6, armR_y=0, armL_y=0)
    return [(0, NULL), (0.6, s), (2.4, s)], False


def _drehen():
    return [(0, NULL), (0.12, _p(rumpf_z=-12, kopf_z=-10)), (0.4, _p(rumpf_z=55, kopf_z=70)), (0.8, _p(rumpf_z=45, kopf_z=50))], True


EINMAL = {"springen": _springen, "zeigen": _zeigen, "winken": _winken, "jubeln": _jubeln,
          "kopfschuetteln": _kopfschuetteln, "nicken": _nicken, "achselzucken": _achselzucken,
          "arme_verschraenken": _arme_verschraenken, "haende_hoch_schock": _schock, "facepalm": _facepalm,
          "lachen_koerper": _lachen, "hinfallen": _hinfallen, "sitzen": _sitzen, "objekt_geben": _geben,
          "husten_niesen": _husten, "telefonieren": _telefonieren, "schlafen": _schlafen,
          "drehen_umschauen": _drehen, "weinen": _schlafen}
ZYKLEN = {"gehen": gehen, "rennen": rennen, "atmen_wippen": atmen, "stehen_idle": stehen, "tanzen": tanzen}
ALLE = sorted(set(EINMAL) | set(ZYKLEN))


def clip_dauer(name):
    if name in EINMAL:
        return EINMAL[name]()[0][-1][0]
    return math.inf


def pose(name, t, ruhe_t=None):
    """Gelenkwerte von Clip `name` zur Clipzeit t (Sekunden seit Clipstart).
    Einmal-Clips gehen danach in die Ruhepose (Atmen) über; ruhe_t = Zeit für das Atmen (Default t)."""
    if name in ZYKLEN:
        return ZYKLEN[name](t)
    if name not in EINMAL:
        name = "stehen_idle"
        return stehen(t)
    keys, schnapp = EINMAL[name]()
    p = _schluessel(t, keys, schnapp)
    basis = atmen(ruhe_t if ruhe_t is not None else t)
    return {g: p[g] + basis[g] for g in GELENKE}


def ueberblenden(alt, neu, t_seit_wechsel, dauer=0.2):
    """Weicher Wechsel zwischen zwei Posen nach einem Clipwechsel."""
    w = _ease_in_out(t_seit_wechsel / dauer) if dauer > 0 else 1.0
    return _mix(alt, neu, w)


class Spur:
    """Zeitachse einer Figur: Liste (start, clip). Liefert pose(t) mit Überblendung an jedem Wechsel."""

    def __init__(self, eintraege, ueberblendung=0.2):
        self.e = sorted(eintraege)
        self.ub = ueberblendung

    def bei(self, t):
        idx = -1
        for i, (s, _) in enumerate(self.e):
            if s <= t:
                idx = i
        if idx < 0:
            return stehen(t)
        s, clip = self.e[idx]
        neu = pose(clip, t - s, ruhe_t=t)
        if idx > 0 and t - s < self.ub:
            s0, clip0 = self.e[idx - 1]
            alt = pose(clip0, t - s0, ruhe_t=t)
            return ueberblenden(alt, neu, t - s, self.ub)
        return neu
