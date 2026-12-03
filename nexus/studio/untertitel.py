"""Untertitel (ASS) für den Erzähler: 2–5 Wörter je Einblendung, Wort-für-Wort-Hervorhebung,
Schlüsselwörter gelb und größer, Position im sicheren Bereich (über der Plattform-Bedienleiste)."""
from __future__ import annotations

import re

from .config import H, W


def _ts(t):
    cs = int(round(max(0, t) * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _esc(t):
    return t.replace("\\", "/").replace("{", "(").replace("}", ")")


def _norm(w):
    return re.sub(r"[^\wäöüÄÖÜß]", "", w).lower()


def _gruppen(worte, max_w=4, max_z=22):
    out, cur = [], []
    for w in worte:
        if cur and (len(cur) >= max_w or len(" ".join(cur + [w])) > max_z):
            out.append(cur)
            cur = []
        cur.append(w)
        if re.search(r"[.!?:;,]$", w) and len(cur) >= 2:
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


def _namen() -> dict:
    """Namensschild + Farbe je Figur (aus figuren.json; Robin/Kiki wie bisher)."""
    n = {"robin": ("ROBIN", "&H0064D250&"), "kiki": ("KIKI", "&H0000A5FF&")}
    try:
        from .stimmbank import figuren
        for k, f in figuren()["figuren"].items():
            n[k] = (f["name"].upper(), f.get("farbe", "&H00FFFFFF&"))
    except Exception:  # noqa: BLE001
        pass
    return n


NAMEN = _namen()


def baue(zeiten: list[dict], titel: str, schluessel: list[str]) -> tuple[str, int]:
    key = {_norm(k) for k in schluessel if k}
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,DejaVu Sans,78,&H00FFFFFF,&H00FFFFFF,&H00141414,&H8C000000,-1,0,0,0,100,100,0,0,1,6,3,2,80,80,430,1
Style: Name,DejaVu Sans,54,&H00FFFFFF,&H00FFFFFF,&H00141414,&H8C000000,-1,0,0,0,100,100,1,0,1,5,2,2,80,80,560,1
Style: Titel,DejaVu Sans,72,&H00FFFFFF,&H00FFFFFF,&H00141414,&HB4000000,-1,0,0,0,100,100,0,0,3,18,0,8,70,70,200,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = [f"Dialogue: 3,{_ts(0.1)},{_ts(3.2)},Titel,,0,0,0,,{{\\fad(200,300)}}{_esc(titel)}"]
    n = 0
    for z in zeiten:
        worte = z["text"].split()
        if not worte:
            continue
        rolle = z.get("sprecher", "erzaehler")
        if rolle in NAMEN:
            name, farbe = NAMEN[rolle]
            ev.append(f"Dialogue: 1,{_ts(z['t0'])},{_ts(z['t1'])},Name,,0,0,0,,{{\\fad(60,60)\\1c{farbe}}}{name}")
        dauer = z["t1"] - z["t0"]
        gesamt = sum(len(w) + 1 for w in worte)
        t = z["t0"]
        for g in _gruppen(worte):
            gd = dauer * sum(len(w) + 1 for w in g) / gesamt
            teile = []
            for w in g:
                k = max(1, int(round(gd * 100 * (len(w) + 1) / sum(len(x) + 1 for x in g))))
                if _norm(w) in key:
                    teile.append(f"{{\\k{k}\\1c&H0000E1FF&\\fs90}}{_esc(w)}{{\\1c&H00FFFFFF&\\fs78}}")
                else:
                    teile.append(f"{{\\k{k}}}{_esc(w)}")
            ev.append(f"Dialogue: 2,{_ts(t)},{_ts(t + gd)},Sub,,0,0,0,,{{\\fad(40,30)\\fscx94\\fscy94\\t(0,100,\\fscx100\\fscy100)}}"
                      + " ".join(teile))
            n += 1
            t += gd
    return head + "\n".join(ev) + "\n", n
