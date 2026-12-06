"""Visuelle Comic-Effekte als Ebene über dem fertigen Bild (PIL), wie in Referenz A:
Schweißtropfen, Ausrufe- und Fragezeichen, Zzz, Sterne, Herz, Dampfwolke, Speedlines, Aufprall-Blitz.

Jeder Effekt ist eine Funktion (bild, x, y, groesse, t) -> bild, t = Zeit seit Effektstart in Sekunden
(für Aufploppen, Wippen, Ausblenden). Positionen in Pixeln des Ausgabebilds (1080×1920).
Alles selbst gezeichnet, keine Fremdgrafiken.
"""
import math
from PIL import Image, ImageDraw, ImageFilter

WEISS, SCHWARZ = (255, 255, 255, 255), (20, 20, 25, 255)


def _pop(t, dauer=0.18):
    """Skalierung beim Erscheinen: 0 -> 1.15 -> 1.0."""
    if t >= dauer:
        return 1.0
    x = t / dauer
    return 1.15 * math.sin(x * math.pi / 2) if x < 0.7 else 1.15 - 0.15 * (x - 0.7) / 0.3


def _ebene(bild):
    return Image.new("RGBA", bild.size, (0, 0, 0, 0))


def _komp(bild, ebene):
    b = bild.convert("RGBA")
    b.alpha_composite(ebene)
    return b


def schweisstropfen(bild, x, y, g=60, t=0.0):
    e = _ebene(bild)
    d = ImageDraw.Draw(e)
    s = g * _pop(t)
    y = y + 6 * math.sin(t * 6)
    for i, (dx, dy, k) in enumerate(((0, 0, 1.0), (g * 0.7, g * 0.35, 0.7))):
        cx, cy, r = x + dx, y + dy, s * 0.35 * k
        pts = [(cx, cy - r * 2.0), (cx + r, cy), (cx, cy + r), (cx - r, cy)]
        d.polygon(pts, fill=(120, 200, 255, 255), outline=SCHWARZ, width=max(2, int(g / 15)))
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(120, 200, 255, 255), outline=SCHWARZ, width=max(2, int(g / 15)))
        d.ellipse([cx - r * 0.45, cy - r * 0.6, cx - r * 0.05, cy - r * 0.15], fill=WEISS)
    return _komp(bild, e)


def zeichen(bild, x, y, g=110, t=0.0, text="!", farbe=(255, 70, 60, 255)):
    e = _ebene(bild)
    d = ImageDraw.Draw(e)
    s = g * _pop(t)
    w = max(3, int(s / 12))
    if text == "!":
        d.rounded_rectangle([x - s * 0.14, y - s * 0.6, x + s * 0.14, y + s * 0.18], radius=s * 0.1, fill=farbe, outline=SCHWARZ, width=w)
        d.ellipse([x - s * 0.15, y + s * 0.3, x + s * 0.15, y + s * 0.6], fill=farbe, outline=SCHWARZ, width=w)
    else:  # Fragezeichen als Bogen + Punkt
        d.arc([x - s * 0.35, y - s * 0.65, x + s * 0.35, y + s * 0.05], 200, 450, fill=SCHWARZ, width=int(s * 0.22) + 2 * w)
        d.arc([x - s * 0.35, y - s * 0.65, x + s * 0.35, y + s * 0.05], 200, 450, fill=farbe, width=int(s * 0.22))
        d.line([x, y + 0.05 * s, x, y + 0.2 * s], fill=farbe, width=int(s * 0.2))
        d.ellipse([x - s * 0.14, y + s * 0.32, x + s * 0.14, y + s * 0.6], fill=farbe, outline=SCHWARZ, width=w)
    return _komp(bild, e)


def zzz(bild, x, y, g=70, t=0.0):
    e = _ebene(bild)
    d = ImageDraw.Draw(e)
    for i in range(3):
        phase = (t * 0.8 + i / 3) % 1.0
        s = g * (0.5 + 0.5 * phase)
        cx, cy = x + phase * g * 1.2, y - phase * g * 2.2
        a = int(255 * (1 - phase) ** 0.5)
        w = max(3, int(s / 7))
        pts = [(cx - s / 2, cy - s / 2), (cx + s / 2, cy - s / 2), (cx - s / 2, cy + s / 2), (cx + s / 2, cy + s / 2)]
        d.line(pts, fill=(20, 20, 25, a), width=w + 4)
        d.line(pts, fill=(255, 255, 255, a), width=w)
    return _komp(bild, e)


def sterne(bild, x, y, g=50, t=0.0):
    e = _ebene(bild)
    d = ImageDraw.Draw(e)
    for i in range(3):
        a = t * 3 + i * 2 * math.pi / 3
        cx, cy = x + math.cos(a) * g * 1.4, y + math.sin(a) * g * 0.45
        r = g * 0.45
        pts = []
        for k in range(10):
            rr = r if k % 2 == 0 else r * 0.45
            w = -math.pi / 2 + k * math.pi / 5
            pts.append((cx + rr * math.cos(w), cy + rr * math.sin(w)))
        d.polygon(pts, fill=(255, 220, 40, 255), outline=SCHWARZ, width=3)
    return _komp(bild, e)


def herz(bild, x, y, g=70, t=0.0):
    e = _ebene(bild)
    d = ImageDraw.Draw(e)
    s = g * _pop(t) * (1 + 0.08 * math.sin(t * 10))
    r = s * 0.3
    d.ellipse([x - 2 * r, y - r, x, y + r], fill=(255, 70, 110, 255))
    d.ellipse([x, y - r, x + 2 * r, y + r], fill=(255, 70, 110, 255))
    d.polygon([(x - 1.95 * r, y + 0.25 * r), (x + 1.95 * r, y + 0.25 * r), (x, y + 2.2 * r)], fill=(255, 70, 110, 255))
    return _komp(bild, e)


def dampf(bild, x, y, g=60, t=0.0):
    e = _ebene(bild)
    d = ImageDraw.Draw(e)
    for i in range(3):
        ph = (t * 1.5 + i / 3) % 1
        r = g * (0.3 + 0.4 * ph)
        cx, cy = x + (i - 1) * g * 0.6, y - ph * g * 1.6
        a = int(230 * (1 - ph))
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(245, 245, 245, a), outline=(20, 20, 25, a), width=3)
    return _komp(bild, e)


def speedlines(bild, staerke=1.0, t=0.0, mitte=None):
    """Radiale Linien zum Bildrand hin (Schock, Erkenntnis, schneller Zoom)."""
    e = _ebene(bild)
    d = ImageDraw.Draw(e)
    W, H = bild.size
    cx, cy = mitte or (W / 2, H * 0.45)
    n = int(70 * staerke)
    for i in range(n):
        a = 2 * math.pi * (i + 0.37 * math.sin(i * 12.9898 + t * 20)) / n
        r0 = (0.42 + 0.1 * ((i * 7) % 5) / 5) * max(W, H) * 0.5
        r1 = max(W, H) * 0.9
        w = 3 + (i % 3) * 2
        d.line([cx + r0 * math.cos(a), cy + r0 * math.sin(a), cx + r1 * math.cos(a), cy + r1 * math.sin(a)],
               fill=(255, 255, 255, int(170 * staerke)), width=w)
    return _komp(bild, e)


def aufprall_blitz(bild, t=0.0, dauer=0.12):
    """Kurzer heller Blitz über das ganze Bild (Aufprall, Pointe)."""
    if t >= dauer:
        return bild.convert("RGBA")
    a = int(150 * (1 - t / dauer))
    e = Image.new("RGBA", bild.size, (255, 255, 255, a))
    return _komp(bild, e)


EFFEKTE = {"schweisstropfen": schweisstropfen, "ausruf": lambda b, x, y, g=110, t=0.0: zeichen(b, x, y, g, t, "!"),
           "frage": lambda b, x, y, g=110, t=0.0: zeichen(b, x, y, g, t, "?", (255, 200, 40, 255)),
           "zzz": zzz, "sterne": sterne, "herz": herz, "dampf": dampf}
# Mimik (figuren.json) -> Effekt über dem Kopf
MIMIK_EFFEKT = {"schock": "ausruf", "angst": "schweisstropfen", "verlegen": "schweisstropfen", "muede": "zzz",
                "wut": "dampf", "begeistert": "sterne", "skeptisch": "frage"}
