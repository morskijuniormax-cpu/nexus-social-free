"""Bild-Phase: pro Dialogzeile ein 3D-Clip (Blockfiguren in passender Welt), parallel zur Stimme gerendert.

Die echte Satzlänge ist beim Rendern noch nicht bekannt (die Stimme läuft gleichzeitig auf anderen Runnern).
Darum wird jede Zeile mit großzügig geschätzter Länge gerendert und später im Schnitt auf die echte Länge
gekürzt (reicht sie ausnahmsweise nicht, wird sie im Schnitt verlängert). Gemessen in Lauf 4: Median 2,78 Wörter/s,
langsamste Zeile 1,79 Wörter/s → Schätzung Wörter/2,3 + 1,3 s.
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import subprocess
import time
from multiprocessing import get_context
from pathlib import Path

from .orte import norm_ort

FPS = 30
RW, RH = 720, 1280           # Renderauflösung; Export skaliert auf 1080×1920
WPS_SCHAETZUNG = 2.6
RESERVE_S = 0.9
WPS_MUND = 2.8           # gemessen (Lauf 4): Median 2,78 Wörter/s je Zeile ohne Pausen


def geschaetzt(text: str) -> float:
    """Geschätzte Länge eines Zeilen-Clips. Im Schnitt wird der Clip per Zeitdehnung exakt auf die echte Sprechdauer
    gebracht (Mund beginnt und endet mit dem Ton); die Schätzung muss daher nur grob stimmen."""
    return max(1.6, len(text.split()) / WPS_SCHAETZUNG + RESERVE_S)


def orte_fuer(skript: dict, seed: int) -> list[str]:
    """Ort je Zeile. Fehlt er, wird der letzte bekannte Ort weiterverwendet (Start: Stadt oder Park)."""
    start = random.Random(seed).choice(["stadt", "park"])
    out, letzter = [], None
    for o in skript.get("orte") or [None] * len(skript["saetze"]):
        o = norm_ort(o) or letzter or start
        out.append(o)
        letzter = o
    while len(out) < len(skript["saetze"]):
        out.append(letzter or start)
    return out


def verteilen(dauern: list[float], von: int) -> list[list[int]]:
    """Zeilen gleichmäßig (nach Bildanzahl) auf Runner verteilen."""
    fach = [[] for _ in range(von)]
    last = [0.0] * von
    for i in sorted(range(len(dauern)), key=lambda i: -dauern[i]):
        k = min(range(von), key=lambda k: last[k])
        fach[k].append(i)
        last[k] += dauern[i]
    return [sorted(f) for f in fach]


def plan(skript: dict, job_id: str) -> list[dict]:
    from .regie import animation_fuer, plane_einstellungen
    seed = int(hashlib.sha1(job_id.encode()).hexdigest()[:8], 16)
    orte = orte_fuer(skript, seed)
    from nexus.studio.stimmbank import norm_emotion
    sprecher = skript.get("sprecher") or ["erzaehler"] * len(skript["saetze"])
    emotionen = [norm_emotion(e) for e in (skript.get("emotionen") or ["neutral"] * len(sprecher))]
    besetzung = skript.get("besetzung") or ["robin", "kiki"]
    out = []
    for i, (txt, spr, ort, emo) in enumerate(zip(skript["saetze"], sprecher, orte, emotionen)):
        rnd = random.Random(seed * 1000 + i)
        d = round(geschaetzt(txt), 3)
        out.append({"i": i, "text": txt, "sprecher": spr, "ort": ort, "dauer": d, "emotion": emo,
                    "besetzung": besetzung, "stimmung": skript.get("stimmung"),
                    "anim": animation_fuer(txt, spr, rnd, emo),
                    "einstellungen": plane_einstellungen(d, spr, rnd),
                    "welt_seed": seed % 100000 + sum(map(ord, ort))})
    return out


# ---------- Worker (eine Welt je Prozess und Ort, wird zwischengespeichert) ----------
_WELTEN: dict = {}


def _welt(ort, seed, besetzung=None, stimmung=None):
    from .regie import Welt
    k = (ort, seed, tuple(besetzung or ()), stimmung)
    if k not in _WELTEN:
        _WELTEN[k] = Welt(ort, seed, RW, RH, besetzung, stimmung)
    return _WELTEN[k]


def _mund(t: float, dauer_sprechen: float, seed: int) -> bool:
    if t > dauer_sprechen:
        return False
    # Silbentakt ~5,5 Hz mit kleinen Pausen
    return ((t * 5.5 + (seed % 7) * 0.13) % 1.0) < 0.55 and ((t * 0.9 + seed % 3) % 1.0) < 0.85


def _bild(args):
    z, f, t_global = args
    from .regie import kamera
    w = _welt(z["ort"], z["welt_seed"], z.get("besetzung"), z.get("stimmung"))
    t = f / FPS
    e = next((e for e in z["einstellungen"] if e[0] <= t < e[1]), z["einstellungen"][-1])
    u = (t - e[0]) / max(0.01, e[1] - e[0])
    spr = z["sprecher"]
    mund = spr in w.haupt and _mund(t, z["dauer"] - 0.25, z["i"])
    kam = kamera(w, e[2], spr if e[2] in ("nah", "halbnah", "unten", "schulter", "zweier") else None, u, e[3])
    return w.render(kam, t_global + t, spr, z["anim"], mund, z.get("emotion", "neutral")).tobytes()


def _init():
    os.environ["OMP_NUM_THREADS"] = "1"


def zeile_rendern(z: dict, ziel: Path, pool, t_global: float) -> dict:
    n = int(round(z["dauer"] * FPS))
    t0 = time.time()
    enc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{RW}x{RH}",
                            "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "17",
                            "-pix_fmt", "yuv420p", "-g", str(FPS), str(ziel)], stdin=subprocess.PIPE)
    for b in pool.imap(_bild, [(z, f, t_global) for f in range(n)], chunksize=4):
        enc.stdin.write(b)
    enc.stdin.close()
    if enc.wait() != 0:
        raise RuntimeError(f"Kodierung Zeile {z['i']} fehlgeschlagen")
    return {"i": z["i"], "bilder": n, "s": round(time.time() - t0, 2)}


def rendern(jd: Path, teil: int = 0, von: int = 1, prozesse: int | None = None) -> dict:
    """Rendert die diesem Runner zugeteilten Zeilen nach jd/welt/zeile_XXX.mp4 und schreibt welt_teil_N.json."""
    sk = json.loads((jd / "skript.json").read_text())
    job = json.loads((jd / "job.json").read_text())
    p = plan(sk, job["id"])
    meine = verteilen([z["dauer"] for z in p], von)[teil]
    out = jd / "welt"
    out.mkdir(exist_ok=True)
    (jd / "welt_plan.json").write_text(json.dumps(p, ensure_ascii=False, indent=1))
    prozesse = prozesse or os.cpu_count() or 2
    t0 = time.time()
    ergebnisse = []
    ctx = get_context("fork")
    with ctx.Pool(prozesse, initializer=_init) as pool:
        for i in meine:
            z = p[i]
            t_global = sum(x["dauer"] for x in p[:i])
            ergebnisse.append(zeile_rendern(z, out / f"zeile_{i:03d}.mp4", pool, t_global))
    bilder = sum(e["bilder"] for e in ergebnisse)
    info = {"teil": teil, "von": von, "zeilen": meine, "bilder": bilder, "prozesse": prozesse,
            "render_s": round(time.time() - t0, 1), "s_pro_bild_wand": round((time.time() - t0) / max(1, bilder), 3),
            "aufloesung": f"{RW}x{RH}", "einzeln": ergebnisse}
    (jd / f"welt_teil_{teil}.json").write_text(json.dumps(info, ensure_ascii=False, indent=1))
    return info
