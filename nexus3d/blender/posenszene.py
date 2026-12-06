"""Szenentest: Nex läuft über den Schulhof, bleibt stehen, zeigt, erschrickt, jubelt, schaut sich um und rennt los.
Prüft: echtes Laufen durch die Umgebung, weiche Übergänge, Zusammenspiel von Armen/Beinen/Kopf/Rumpf,
Mimik passend zur Szene, Kamera, die mitgeht (Verfolgung beim Laufen, nah bei Gesten, harte Schnitte).

Aufruf: blender -b --factory-startup -P posenszene.py -- --figuren figuren.json --assets DIR --out DIR
        --von 0 --bis 60 [--fps 12] [--samples 12] [--breite 540]
"""
import bpy, os, sys, json, math, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hy_basis as B
import hy_figur, hy_welten
import hy_posen as HP
from mathutils import Vector

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def arg(n, d=None):
    return ARGS[ARGS.index(n) + 1] if n in ARGS else d


FIG = json.load(open(arg("--figuren", "figuren.json"), encoding="utf-8"))["figuren"]
OUT = os.path.abspath(arg("--out", "szene_out"))
FPS = int(arg("--fps", "12"))
SAMPLES = int(arg("--samples", "12"))
BREITE = int(arg("--breite", "540"))
os.makedirs(OUT, exist_ok=True)
B.init(arg("--assets", "assets"))

# Ablauf: (Start s, Clip, Mimik, Kamera)
ABLAUF = [
    (0.0, "gehen", "freude", "verfolgung"),
    (2.6, "stehen_idle", "neutral", "halbnah"),
    (3.0, "zeigen", "freude", "halbnah"),
    (4.2, "haende_hoch_schock", "schock", "nah"),
    (5.2, "jubeln", "begeistert", "halbnah"),
    (6.6, "drehen_umschauen", "skeptisch", "halbnah"),
    (7.4, "rennen", "freude", "verfolgung"),
]
ENDE = 9.0
GESAMT = int(ENDE * FPS)
VON = int(arg("--von", "0"))
BIS = min(GESAMT, int(arg("--bis", str(GESAMT))))

bpy.ops.wm.read_factory_settings(use_empty=True)
g = 0.34
kopf_z = (hy_figur.Z_SHOULDER + 0.05 + 0.13 + hy_figur.HEAD_H / 2) * g
W = hy_welten.WELTEN["schulhof"](["nex"], {"nex": kopf_z})
mx, my = W["mitte"]
richtung = math.radians(90)          # läuft von links nach rechts (Blick nach +X)
ZUR_KAMERA = math.radians(25)        # beim Stehen/Gestikulieren dreht sich Nex zu Dreiviertel zur Kamera (-Y-Seite)
DREH_S = 0.6                         # Dauer der Körperdrehung beim Anhalten (mit Ausgleichsschritt)
LAUF_DREH_S = 0.3                    # Drehung beim Loslaufen (geht in den ersten Schritt über)
RAND = 1.12                          # Bildrand-Reserve beim automatischen Kamerarahmen
start = Vector((mx - 2.2, my - 0.6, 0.0))
F = hy_figur.baue("nex", FIG["nex"], ort=tuple(start), yaw=richtung, groesse=g)
basis = HP.Basis(F)
# Das Handy-Requisit hängt an der rechten Hand und wird sonst von hy_anim nur bei Bedarf eingeblendet.
# In diesem Test braucht Nex kein Handy -> ausblenden (vorher sichtbar als weißes Teil mit leuchtendem Display).
hy_figur.sichtbar(F["handy"], False)

cam = B.kamera("Kam", (mx, my - 6, 1.2), (mx, my, 0.8), 35, 8.0, (mx, my, 0.8))
bpy.context.scene.camera = cam
B.render_setup((BREITE, int(BREITE * 16 / 9)), 100, SAMPLES, transparent=False, exposure=W["exposure"])
B.compositor(mit_nebel=True)
sc = bpy.context.scene
sc.cycles.max_bounces = 3; sc.cycles.diffuse_bounces = 1; sc.cycles.glossy_bounces = 1


def segment(t):
    i = max(k for k, (s, *_ ) in enumerate(ABLAUF) if s <= t)
    return i, ABLAUF[i]


# Wurzelposition: Geschwindigkeit der Lauf-Clips mit derselben Überblendung wie die Beine aufintegrieren,
# damit Abbremsen/Anlaufen zur Beinbewegung passt (kein Rutschen, kein Ruck).
UEB = 0.25
TEMPO = {c: HP.P.pose(c, 1.0)["wurzel_vor"] - HP.P.pose(c, 0.0)["wurzel_vor"] for c in ("gehen", "rennen")}


def tempo_bei(t):
    i = max([k for k, (s, *_ ) in enumerate(ABLAUF) if s <= t] or [0])
    s, clip = ABLAUF[i][0], ABLAUF[i][1]
    v_neu = TEMPO.get(clip, 0.0)
    if i > 0 and t - s < UEB:
        w = HP.P._ease_in_out((t - s) / UEB)
        return (1 - w) * TEMPO.get(ABLAUF[i - 1][1], 0.0) + w * v_neu
    return v_neu


def vorwaerts_bis(t, schritte_pro_s=240):
    n = max(1, int(t * schritte_pro_s))
    dt = t / n
    return sum(tempo_bei((j + 0.5) * dt) for j in range(n)) * dt


spur = HP.P.Spur([(s, c) for s, c, *_ in ABLAUF], ueberblendung=UEB)
glatt_cam = None


LAUFEN = ("gehen", "rennen")
# Wechsel zwischen Laufen und Stehen: (Zeitpunkt, Richtung vorher, Richtung nachher, Dauer, Anhalten?)
WECHSEL = []
for _k in range(1, len(ABLAUF)):
    _a, _b = ABLAUF[_k - 1][1] in LAUFEN, ABLAUF[_k][1] in LAUFEN
    if _a != _b:
        WECHSEL.append((ABLAUF[_k][0], richtung if _a else ZUR_KAMERA, richtung if _b else ZUR_KAMERA,
                        LAUF_DREH_S if _b else DREH_S, _a and not _b))


def _letzter_wechsel(t):
    w = [x for x in WECHSEL if x[0] <= t]
    return w[-1] if w else None


def blick_bei(t):
    """Körperrichtung: beim Gehen/Rennen in Laufrichtung, sonst zur Kamera gedreht; weiche Drehung an jedem
    Wechsel Laufen<->Stehen, unabhängig davon, wie viele Gesten-Abschnitte dazwischen beginnen."""
    w = _letzter_wechsel(t)
    if w is None:
        return richtung if ABLAUF[0][1] in LAUFEN else ZUR_KAMERA
    t0, vorher, ziel, dauer, _ = w
    return vorher + (ziel - vorher) * HP.P._ease_in_out(min(1.0, (t - t0) / dauer))


def ausgleichsschritt(t, p):
    """Beim Anhalten mit Drehung: zwei kleine Schritte (erst das Bein auf der Drehseite, dann das andere),
    Kopf führt die Drehung an, Körper federt leicht. Danach steht Nex ruhig."""
    w = _letzter_wechsel(t)
    if w is None or not w[4]:
        return p
    u = (t - w[0]) / w[3]
    if not 0.0 <= u < 1.0:
        return p
    dreh = w[2] - w[1]                              # negativ = Drehung nach rechts
    erst, zweit = ("R", "L") if dreh < 0 else ("L", "R")
    a = math.sin(math.pi * min(1.0, u * 2)) if u < 0.5 else 0.0
    b = math.sin(math.pi * (u * 2 - 1)) if u >= 0.5 else 0.0
    p = dict(p)
    p[f"bein{erst}_x"] += 20 * a
    p[f"bein{zweit}_x"] -= 6 * a
    p[f"bein{zweit}_x"] += 16 * b
    p[f"bein{erst}_x"] -= 5 * b
    p["knie"] = max(p["knie"], 0.22 * max(a, b))
    p["wurzel_z"] += 0.018 * max(a, b)
    p["kopf_z"] += 14 * math.sin(math.pi * u) * (1 if dreh > 0 else -1)
    p["rumpf_z"] += 5 * math.sin(math.pi * u) * (1 if dreh > 0 else -1)
    p["armR_y"] += 6 * max(a, b)
    p["armL_y"] += 6 * max(a, b)
    return p


def figur_pos(t):
    v = vorwaerts_bis(t) * HP.LEG_H * g
    return start + Vector((math.sin(richtung), -math.cos(richtung), 0)) * v


def _richtung(yaw):
    return Vector((math.sin(yaw), -math.cos(yaw), 0))


def _figur_pose(t):
    p = ausgleichsschritt(t, spur.bei(t))
    p["wurzel_vor"] = 0.0
    return p


def _setze_figur(t):
    p = _figur_pose(t)
    basis.loc = figur_pos(t).copy()
    basis.yaw = blick_bei(t)
    F["root"].rotation_euler.z = basis.yaw
    HP.anwenden(F, p, basis, mit_vorwaerts=False)
    bpy.context.view_layer.update()


def _punkte(modus):
    """Weltpunkte, die im Bild bleiben müssen: Kopf oben, beide Hände, Schultern; halbnah zusätzlich die Hüfte."""
    kopf = F["kopfmitte"].matrix_world.translation
    oben = kopf + Vector((0, 0, (hy_figur.HEAD_H / 2 + 0.25) * g))
    pts = [oben, kopf, F["handR"].matrix_world.translation, F["handL"].matrix_world.translation,
           F["armR"].matrix_world.translation, F["armL"].matrix_world.translation]
    if modus == "halbnah":
        pts.append(F["root"].matrix_world.translation + Vector((0, 0, hy_figur.Z_HIP * 0.75 * g)))
    return pts


RAHMEN = {}


def rahmen_fuer_segment(k):
    """Kamerarahmen einer Einstellung: Ziel und Abstand so, dass alle Punkte (auch erhobene Arme) über die ganze
    Einstellung mit Reserve im Bild sind. Pro Einstellung fest, damit die Kamera nicht pumpt."""
    if k in RAHMEN:
        return RAHMEN[k]
    s, clip, mim, modus = ABLAUF[k]
    e = ABLAUF[k + 1][0] if k + 1 < len(ABLAUF) else ENDE
    lens = 40 if modus == "halbnah" else 45
    blick = _richtung(ZUR_KAMERA + math.radians(22))
    rechts = Vector((-blick.y, blick.x, 0))
    tan_v = 18.0 / lens                                   # Hochformat: Sensor 36 mm auf der Höhe (sensor_fit AUTO)
    tan_h = tan_v * BREITE / int(BREITE * 16 / 9)
    proben = []
    n = max(2, int((e - s) * FPS))
    for j in range(n + 1):
        tt = min(e - 1e-3, s + (e - s) * j / n)
        _setze_figur(tt)
        proben.append([q.copy() for q in _punkte(modus)])
    alle = [q for pr in proben for q in pr]
    pos = figur_pos(s)
    zmin, zmax = min(q.z for q in alle), max(q.z for q in alle)
    xs = [(q - pos).dot(rechts) for q in alle]
    mitte = pos + rechts * ((min(xs) + max(xs)) / 2) + Vector((0, 0, (zmin + zmax) / 2 - pos.z))
    d = 0.0
    for q in alle:
        r = q - mitte
        tiefe = r.dot(blick)                              # Punkte näher zur Kamera brauchen mehr Abstand
        d = max(d, tiefe + abs(r.dot(rechts)) * RAND / tan_h, tiefe + abs(r.z) * RAND / tan_v)
    if modus == "nah":
        d = max(d, 1.6)
    RAHMEN[k] = (mitte, d, lens, blick)
    return RAHMEN[k]


def kamera_setzen(t, modus, pos):
    """Verfolgung: seitlich-vorn zur Laufrichtung (Gesicht im Dreiviertel-Profil).
    Halbnah/nah: vor dem Gesicht, leicht von der linken Körperseite, damit Gesten (rechter Arm) das Gesicht nicht verdecken."""
    global glatt_cam
    vor = _richtung(richtung)
    seite = Vector((math.cos(richtung), math.sin(richtung), 0))
    if modus == "verfolgung":
        ziel = pos + vor * 0.35 + Vector((0, 0, kopf_z * 0.55))
        loc = pos + seite * -3.4 + vor * 1.9 + Vector((0, 0, kopf_z * 0.7))
        lens = 32
    else:
        # Rahmen automatisch aus den Körperpunkten der ganzen Einstellung (Arme bleiben vollständig im Bild)
        k, _ = segment(t)
        mitte, d, lens, blick = rahmen_fuer_segment(k)
        ziel = mitte
        loc = mitte + blick * d + Vector((0, 0, 0.04))
    # weiche Verfolgung innerhalb einer Einstellung, harter Schnitt beim Moduswechsel
    if glatt_cam is None or glatt_cam[0] != modus:
        glatt_cam = (modus, loc.copy())
    else:
        glatt_cam = (modus, glatt_cam[1].lerp(loc, 0.35))
    cam.location = glatt_cam[1]
    cam.rotation_euler = (ziel - glatt_cam[1]).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens
    cam.data.dof.focus_distance = max(0.3, (ziel - glatt_cam[1]).length)


log = {"fps": FPS, "von": VON, "bis": BIS, "bilder": []}
# Kamerazustand für die Glättung ab Szenenbeginn aufbauen (damit Teil-Jobs nahtlos aneinanderpassen)
for k_ in range(len(ABLAUF)):                    # Rahmen aller Einstellungen vorab (posiert die Figur nur, rendert nicht)
    if ABLAUF[k_][3] != "verfolgung":
        rahmen_fuer_segment(k_)
for i in range(0, BIS):
    t = i / FPS
    k, (s, clip, mim, modus) = segment(t)
    pos = figur_pos(t)
    kamera_setzen(t, modus, pos)
    if i < VON:
        continue
    _setze_figur(t)
    # Mimik: 0,2 s weich in die neue Mimik
    neu = HP.mimik_werte(mim)
    alt = HP.mimik_werte(ABLAUF[k - 1][2]) if k > 0 else neu
    HP.mimik_anwenden(F, HP.mimik_mischen(alt, neu, min(1.0, (t - s) / 0.2)))
    bpy.context.view_layer.update()
    sc.render.filepath = os.path.join(OUT, f"szene_{i:04d}.png")
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    log["bilder"].append({"i": i, "clip": clip, "kamera": modus, "s": round(time.time() - t0, 2)})
    print("BILD", i, clip, modus, log["bilder"][-1]["s"], flush=True)
json.dump(log, open(os.path.join(OUT, f"szene_log_{VON}.json"), "w"), indent=1)
print("FERTIG", flush=True)
