"""Szenenplanung aus der vorgerenderten Clip-Bibliothek (kein 3D pro Video).

Jeder Satz (bzw. Satzteil bei langen Sätzen) wird eine Einstellung. Regeln:
- Einstieg: Totale mit Auftritt der Figuren.
- Kein Clip zweimal direkt hintereinander, wechselnde Einstellungsgrößen (Mensch, Katze, Zweier, Totale).
- Ortswechsel (Küche ↔ Wohnzimmer) etwa alle 20–25 Sekunden.
- Zufällige, aber reproduzierbare Startpunkte innerhalb des gut nutzbaren Bereichs jedes Clips.
- Leichter Kameraschwenk (Pan) je Einstellung für Bewegung, abwechselnde Richtung.
"""
from __future__ import annotations

import json
import random
from pathlib import Path

MUSTER = ["mensch", "katze", "zweier", "mensch", "totale", "katze", "zweier", "mensch"]


def bibliothek(clips_dir: Path) -> dict:
    idx = clips_dir / "clips.json"
    if not idx.exists():
        raise RuntimeError(f"Clip-Bibliothek fehlt: {idx}")
    lib = json.loads(idx.read_text())["clips"]
    fehlend = [n for n, c in lib.items() if not (clips_dir / c["datei"]).exists()]
    if fehlend:
        raise RuntimeError("Clip-Dateien fehlen: " + ", ".join(fehlend))
    return lib


ROLLEN_KAMERA = {"robin": "mensch", "kiki": "katze"}
ERZAEHLER_KAMERAS = ["totale", "zweier"]
ORT_TAKE = {"kueche": "kitchen", "küche": "kitchen", "wohnzimmer": "living"}


def _einheiten(zeiten: list[dict], max_dauer=5.5, mit_info=False):
    out, info = [], []
    for z in zeiten:
        a, b = z["t0"], z["t1"] + 0.28
        n = max(1, int((b - a) // max_dauer) + (1 if (b - a) % max_dauer > 0.5 else 0))
        step = (b - a) / n
        out += [(a + i * step, a + (i + 1) * step) for i in range(n)]
        info += [{"sprecher": z.get("sprecher", "erzaehler"), "ort": z.get("ort"), "teil": i} for i in range(n)]
    if out:
        out[0] = (0.0, out[0][1])
        out = [(a, out[i + 1][0] if i + 1 < len(out) else b) for i, (a, b) in enumerate(out)]  # lückenlos
    return (out, info) if mit_info else out


def plane(zeiten: list[dict], gesamt: float, lib: dict, seed: int) -> list[dict]:
    rnd = random.Random(seed)
    orte = sorted({c["take"] for c in lib.values()})
    ort = rnd.choice(orte)
    einheiten, infos = _einheiten(zeiten, mit_info=True)
    if einheiten:
        einheiten[-1] = (einheiten[-1][0], gesamt)
    q = lambda t: round(t * 30) / 30  # Schnitte auf Bildraster → keine Drift
    paare = [((q(a), q(b)), inf) for (a, b), inf in zip(einheiten, infos) if q(b) > q(a)]
    hat_dialog = any(z.get("sprecher", "erzaehler") != "erzaehler" for z in zeiten)
    erster_ort = next((ORT_TAKE.get(str(z.get("ort", "")).lower()) for z in zeiten if z.get("ort")), None)
    if erster_ort in orte:
        ort = erster_ort
    shots, letzter, ort_seit, m, e = [], None, 0.0, rnd.randrange(len(MUSTER)), 0
    for i, ((a, b), inf) in enumerate(paare):
        dur = b - a
        rolle = inf["sprecher"]
        gewuenscht = ORT_TAKE.get(str(inf.get("ort") or "").lower())
        ortwechsel = False
        if gewuenscht in orte and gewuenscht != ort:          # Ortswechsel laut Handlung
            ort, ort_seit, ortwechsel = gewuenscht, a, True
        elif not gewuenscht and a - ort_seit > rnd.uniform(19, 26) and len(orte) > 1 and rolle == "erzaehler":
            ort, ort_seit, ortwechsel = orte[(orte.index(ort) + 1) % len(orte)], a, True
        if i == 0 or ortwechsel:
            art = "totale"
        elif hat_dialog:
            if rolle in ROLLEN_KAMERA:                       # wer spricht, ist im Bild
                art = ROLLEN_KAMERA[rolle] if inf["teil"] % 2 == 0 else "zweier"
            else:
                art = ERZAEHLER_KAMERAS[e % 2]
                e += 1
        else:
            art = MUSTER[m % len(MUSTER)]
            m += 1
        name = f"{ort}_{art}"
        if name == letzter or name not in lib:
            for alt in ("zweier", "totale", "mensch", "katze"):
                if f"{ort}_{alt}" in lib and f"{ort}_{alt}" != letzter:
                    name = f"{ort}_{alt}"
                    break
        if name == letzter or name not in lib:
            kandidaten = [n for n, c in lib.items() if c["take"] == ort and n != letzter]
            name = rnd.choice(kandidaten)
        c = lib[name]
        n0, n1 = c["nutzbar"]
        if i == 0 and c["art"] == "totale":
            n0 = c["start"]  # Einstieg mit dem Auftritt
        verfuegbar = (n1 - n0) / 30.0
        if dur <= verfuegbar:
            off = n0 / 30.0 + rnd.uniform(0, verfuegbar - dur) if i else n0 / 30.0
        else:
            off = n0 / 30.0
        shots.append({"i": i, "t0": round(a, 3), "t1": round(b, 3), "dauer": round(dur, 3), "clip": name,
                      "datei": c["datei"], "in_datei_s": round(off - c["start"] / 30.0, 3), "art": c["art"], "ort": c["ort"],
                      "loop": dur > verfuegbar, "sprecher": rolle, "pan": ["links", "rechts", "hoch", "runter"][i % 4]})
        letzter = name
    return shots


def pruefe_bibliothek(clips_dir: Path) -> dict:
    """Vorhandene Clip-Bibliothek prüfen (nicht neu rendern): Index, Dateien, Codec, Auflösung, Länge."""
    import subprocess
    lib = bibliothek(clips_dir)
    fehler, ok = [], []
    for name, c in lib.items():
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=codec_name,width,height,nb_frames:format=duration", "-of", "json",
                            str(clips_dir / c["datei"])], capture_output=True, text=True)
        if r.returncode:
            fehler.append(f"{name}: nicht lesbar")
            continue
        d = json.loads(r.stdout)
        st, dauer = d["streams"][0], float(d["format"]["duration"])
        soll = (c["nutzbar"][1] - c["nutzbar"][0]) / 30.0
        if st["codec_name"] != "h264" or (st["width"], st["height"]) != (1080, 1920) or dauer < soll - 0.2:
            fehler.append(f"{name}: {st['codec_name']} {st['width']}x{st['height']} {dauer:.2f}s (soll {soll:.2f}s)")
        else:
            ok.append(name)
    orte = {c["take"] for c in lib.values()}
    for o in orte:
        for art in ("totale", "mensch", "katze", "zweier"):
            if f"{o}_{art}" not in lib:
                fehler.append(f"Einstellung fehlt: {o}_{art}")
    return {"ok": not fehler, "clips": ok, "fehler": fehler}
