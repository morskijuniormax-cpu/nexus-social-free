"""Untertitel mit Sprecherwechsel: Name in Figurenfarbe, Wort-für-Wort-Hervorhebung,
Platzierung im unteren Bilddrittel (Gesichter bleiben frei)."""
from __future__ import annotations

import re

W, H = 1080, 1920


def _ts(t):
    cs = int(round(max(0, t) * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _bgr(hexrgb, alpha="00"):
    h = hexrgb.lstrip("#")
    return f"&H{alpha}{h[4:6]}{h[2:4]}{h[0:2]}".upper()


def _esc(t):
    return t.replace("\\", "/").replace("{", "(").replace("}", ")")


def _chunks(text, max_words=5):
    words = text.split()
    out, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) >= max_words or (len(cur) >= 2 and re.search(r"[.,!?]$", w)):
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


def build(dialogue: list[dict], colors: dict, total: float, title: str) -> str:
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Line,DejaVu Sans,64,&H0000E1FF,&H00FFFFFF,&H00101010,&H96000000,-1,0,0,0,100,100,0,0,1,5,3,2,70,70,250,1
Style: Name,DejaVu Sans,42,&H00FFFFFF,&H00FFFFFF,&H00101010,&H96000000,-1,0,0,0,100,100,2,0,1,4,2,2,70,70,345,1
Style: Title,DejaVu Sans,74,&H00FFFFFF,&H00FFFFFF,&H00101010,&H96000000,-1,0,0,0,100,100,0,0,1,6,3,8,60,60,170,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = [f"Dialogue: 3,{_ts(0.2)},{_ts(2.6)},Title,,0,0,0,,{{\\fad(250,350)}}{_esc(title)}"]
    for d in dialogue:
        col = _bgr(colors.get(d["speaker"], "#FFFFFF"))
        t0, t1 = d["t"], d["t"] + d["dur"]
        ev.append(f"Dialogue: 2,{_ts(t0)},{_ts(t1 + 0.15)},Name,,0,0,0,,"
                  f"{{\\fad(80,80)\\1c{col}}}{_esc(d['name'].upper())}")
        chunks = _chunks(d["text"])
        total_chars = sum(len(w) + 1 for c in chunks for w in c) or 1
        t = t0
        for c in chunks:
            cd = (t1 - t0) * sum(len(w) + 1 for w in c) / total_chars
            parts = []
            for w in c:
                k = max(1, int(round(cd * 100 * (len(w) + 1) / sum(len(x) + 1 for x in c))))
                emph = w.isupper() and len(w) > 2 or w.endswith("!")
                style = "\\fs74" if emph else ""
                parts.append(f"{{\\k{k}{style}}}{_esc(w)}{{\\fs64}}" if emph else f"{{\\k{k}}}{_esc(w)}")
            ev.append(f"Dialogue: 2,{_ts(t)},{_ts(t + cd)},Line,,0,0,0,,"
                      f"{{\\fad(40,30)\\fscx92\\fscy92\\t(0,110,\\fscx100\\fscy100)}}" + " ".join(parts))
            t += cd
    return head + "\n".join(ev) + "\n"
