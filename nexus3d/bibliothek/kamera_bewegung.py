"""Kamerabewegung je Einstellung als Bildausschnitt-Kurve (Zoom und Verschiebung pro Ausgabebild).

Die Stärken sind aus den Referenzen gemessen (Optical Flow über jede Einstellung):
  statisch         kaum Bewegung (leichtes Schweben, damit das Bild lebt)
  ranfahrt_leicht  ~8 % Zoom über die Einstellung, gleichmäßig
  ranfahrt_stark   ~30 % Zoom, schnell am Anfang (Punch-in), dann ruhig
  rueckfahrt       ~12 % Zoom heraus
  flug_schwenk     ~18 % Bildbreite seitlich/vertikal plus etwas Zoom
Bei 'schock' kommt ein kurzer Ruck (0,15 s) dazu. Ergebnis: Liste je Bild mit zoom (≥1), dx, dy
(Verschiebung in Anteilen der Bildgröße), anwendbar auf eine überdimensionierte Hintergrundplatte
oder einen 3D-Kamerapfad.
"""
import math

FPS = 30
STAERKE = {"statisch": 0.012, "ranfahrt_leicht": 0.08, "ranfahrt_stark": 0.30, "rueckfahrt": 0.12, "flug_schwenk": 0.18}


def _ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def _ease_out(x, k=4.0):
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** k


def kurve(bewegung, dauer, nr=0, schock=False):
    n = max(1, int(round(dauer * FPS)))
    s = STAERKE.get(bewegung, 0.012)
    richtung = (-1, 1)[nr % 2]
    out = []
    for i in range(n):
        x = i / max(1, n - 1)
        zoom, dx, dy = 1.0, 0.0, 0.0
        if bewegung == "statisch":
            zoom = 1.0 + s * _ease(x)
            dx = 0.004 * math.sin(2 * math.pi * x * 0.7 + nr)
        elif bewegung == "ranfahrt_leicht":
            zoom = 1.0 + s * _ease(x)
        elif bewegung == "ranfahrt_stark":
            zoom = 1.0 + s * _ease_out(x / 0.4) + 0.03 * _ease(max(0, x - 0.4) / 0.6)
        elif bewegung == "rueckfahrt":
            zoom = 1.0 + s * (1 - _ease(x))
        elif bewegung == "flug_schwenk":
            senkrecht = nr % 3 == 0
            w = _ease(x)
            dx = 0 if senkrecht else richtung * s * (w - 0.5)
            dy = richtung * s * (w - 0.5) if senkrecht else 0
            zoom = 1.0 + abs(s) * 0.6 + 0.05 * w
        if schock and i < int(0.15 * FPS):
            a = (1 - i / (0.15 * FPS))
            dx += 0.012 * a * math.sin(i * 2.4)
            dy += 0.010 * a * math.cos(i * 3.1)
        out.append({"zoom": round(zoom, 4), "dx": round(dx, 4), "dy": round(dy, 4)})
    return out


def plan_kurven(plan):
    """Kurven für alle Einstellungen eines Plans aus zusammenstellen.py."""
    erg = []
    for e in plan["einstellungen"]:
        schock = any(f.get("mimik") == "schock" for f in e.get("figuren", [])) and e["bewegung"] == "ranfahrt_stark"
        erg.append({"nr": e["nr"], "bewegung": e["bewegung"], "bilder": kurve(e["bewegung"], e["dauer"], e["nr"], schock)})
    return erg


def ausschnitt(k, breite, hoehe, platte_b, platte_h, ueberbreite=1.25):
    """Ausschnitt (links, oben, b, h) in einer Platte mit Überbreite (Standard 25 %, wie im Hybrid-Test)."""
    b = platte_b / (ueberbreite * k["zoom"])
    h = b * hoehe / breite
    cx = platte_b / 2 + k["dx"] * platte_b
    cy = platte_h / 2 + k["dy"] * platte_h
    l = min(max(0, cx - b / 2), platte_b - b)
    o = min(max(0, cy - h / 2), platte_h - h)
    return (round(l, 1), round(o, 1), round(b, 1), round(h, 1))
