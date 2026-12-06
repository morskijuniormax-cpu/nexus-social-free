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
DREH_S = 0.45                        # Dauer der Körperdrehung beim Anhalten/Loslaufen
start = Vector((mx - 2.2, my - 0.6, 0.0))
F = hy_figur.baue("nex", FIG["nex"], ort=tuple(start), yaw=richtung, groesse=g)
basis = HP.Basis(F)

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


def blick_bei(t):
    """Körperrichtung: beim Gehen/Rennen in Laufrichtung, sonst zur Kamera gedreht; weiche Drehung an Wechseln."""
    i = max(k for k, (s, *_ ) in enumerate(ABLAUF) if s <= t)
    s, clip = ABLAUF[i][0], ABLAUF[i][1]
    ziel = richtung if clip in ("gehen", "rennen") else ZUR_KAMERA
    if i == 0:
        return ziel
    vorher = richtung if ABLAUF[i - 1][1] in ("gehen", "rennen") else ZUR_KAMERA
    dauer = DREH_S if clip not in ("gehen", "rennen") else 0.3
    w = HP.P._ease_in_out(min(1.0, (t - s) / dauer))
    return vorher + (ziel - vorher) * w


def figur_pos(t):
    v = vorwaerts_bis(t) * HP.LEG_H * g
    return start + Vector((math.sin(richtung), -math.cos(richtung), 0)) * v


def _richtung(yaw):
    return Vector((math.sin(yaw), -math.cos(yaw), 0))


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
        blick = _richtung(ZUR_KAMERA + math.radians(22))   # 22° zu Nex' linker Seite (Gesicht frei bei Gesten mit rechts)
        if modus == "halbnah":
            ziel = pos + Vector((0, 0, kopf_z * 0.62))
            loc = pos + blick * 3.3 + Vector((0, 0, kopf_z * 0.78))
            lens = 40
        else:  # nah
            ziel = pos + Vector((0, 0, kopf_z * 0.82))
            loc = pos + blick * 2.3 + Vector((0, 0, kopf_z * 0.88))
            lens = 45
    # weiche Verfolgung innerhalb einer Einstellung, harter Schnitt beim Moduswechsel
    if glatt_cam is None or glatt_cam[0] != modus:
        glatt_cam = (modus, loc.copy())
    else:
        glatt_cam = (modus, glatt_cam[1].lerp(loc, 0.35))
    cam.location = glatt_cam[1]
    cam.rotation_euler = (ziel - glatt_cam[1]).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens


log = {"fps": FPS, "von": VON, "bis": BIS, "bilder": []}
# Kamerazustand für die Glättung ab Szenenbeginn aufbauen (damit Teil-Jobs nahtlos aneinanderpassen)
for i in range(0, BIS):
    t = i / FPS
    k, (s, clip, mim, modus) = segment(t)
    pos = figur_pos(t)
    kamera_setzen(t, modus, pos)
    if i < VON:
        continue
    p = spur.bei(t)
    p["wurzel_vor"] = 0.0
    basis.loc = pos.copy()
    basis.yaw = blick_bei(t)
    F["root"].rotation_euler.z = basis.yaw
    HP.anwenden(F, p, basis, mit_vorwaerts=False)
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
