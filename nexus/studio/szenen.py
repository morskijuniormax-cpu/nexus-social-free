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


def _einheiten(zeiten: list[dict], max_dauer=5.5) -> list[tuple[float, float]]:
    out = []
    for z in zeiten:
        a, b = z["t0"], z["t1"] + 0.28
        n = max(1, int((b - a) // max_dauer) + (1 if (b - a) % max_dauer > 0.5 else 0))
        step = (b - a) / n
        out += [(a + i * step, a + (i + 1) * step) for i in range(n)]
    if out:
        out[0] = (0.0, out[0][1])
        out = [(a, out[i + 1][0] if i + 1 < len(out) else b) for i, (a, b) in enumerate(out)]  # lückenlos
    return out


def plane(zeiten: list[dict], gesamt: float, lib: dict, seed: int) -> list[dict]:
    rnd = random.Random(seed)
    orte = sorted({c["take"] for c in lib.values()})
    ort = rnd.choice(orte)
    einheiten = _einheiten(zeiten)
    if einheiten:
        einheiten[-1] = (einheiten[-1][0], gesamt)
    q = lambda t: round(t * 30) / 30  # Schnitte auf Bildraster → keine Drift
    einheiten = [(q(a), q(b)) for a, b in einheiten if q(b) > q(a)]
    shots, letzter, ort_seit, m = [], None, 0.0, rnd.randrange(len(MUSTER))
    for i, (a, b) in enumerate(einheiten):
        dur = b - a
        if a - ort_seit > rnd.uniform(19, 26) and len(orte) > 1:
            ort = orte[(orte.index(ort) + 1) % len(orte)]
            ort_seit = a
            art = "totale"
        elif i == 0:
            art = "totale"
        else:
            art = MUSTER[m % len(MUSTER)]
            m += 1
        name = f"{ort}_{art}"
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
                      "loop": dur > verfuegbar, "pan": ["links", "rechts", "hoch", "runter"][i % 4]})
        letzter = name
    return shots
