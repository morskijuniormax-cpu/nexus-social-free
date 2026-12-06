"""English subtitles in the reference style: short cues, thick black outline, light pop animation,
keywords in yellow and slightly larger (style "nexus_en", the standard). Writes an ASS file for FFmpeg/libass
from plan["untertitel"]. Older styles "nexus_schnell"/"nexus_welt" remain available.

Gemessen an den Referenzen: Position 65 % Bildhöhe, Textfarbe A weiß (247,251,250), B gelb (232,237,30),
Großbuchstaben (A) bzw. Kleinbuchstaben (B), Schrift sehr fett, keine Box, kein Schatten.
Schrift: Montserrat Black (SIL Open Font License); fehlt sie, nimmt libass die nächste fette Schrift.

Aufruf: python3 -m nexus3d.bibliothek.untertitel_stil --plan plan.json --out untertitel.ass
"""
import argparse
import json

BREITE, HOEHE = 1080, 1920

GELB = (232, 237, 30)
STILE = {
    "nexus_en": {"farbe": (247, 251, 250), "gross": True, "groesse": 104, "kontur": 8, "betont_faktor": 1.12, "betont_winkel": 0,
                 "hervor_farbe": GELB, "hervor_faktor": 1.12},
    "nexus_schnell": {"farbe": (247, 251, 250), "gross": True, "groesse": 116, "kontur": 8, "betont_faktor": 1.35, "betont_winkel": 7},
    # TikTok reference (Quality Phase 1): one word at a time, yellow fill, thick black outline, lowercase, centre
    "nexus_ref": {"farbe": (250, 240, 62), "gross": False, "groesse": 124, "kontur": 11, "betont_faktor": 1.0, "betont_winkel": 0},
    "nexus_welt": {"farbe": (232, 237, 30), "gross": False, "groesse": 150, "kontur": 10, "betont_faktor": 1.2, "betont_winkel": 0},
}


def _ass_farbe(rgb, alpha=0):
    r, g, b = rgb
    return f"&H{alpha:02X}{b:02X}{g:02X}{r:02X}"


def _zeit(t):
    t = max(0.0, t)
    h = int(t // 3600)
    m = int(t % 3600 // 60)
    s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def ass(untertitel, stil_name="nexus_en", position_y=0.65, schrift="Montserrat Black"):
    s = STILE[stil_name]
    margin_v = int(HOEHE * (1 - position_y))
    kopf = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {BREITE}", f"PlayResY: {HOEHE}", "WrapStyle: 2",
        "ScaledBorderAndShadow: yes", "", "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Wort,{schrift},{s['groesse']},{_ass_farbe(s['farbe'])},{_ass_farbe(s['farbe'])},&H00000000,&H00000000,"
        f"-1,0,0,0,100,100,1,0,1,{s['kontur']},0,2,60,60,{margin_v},1",
        "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    zeilen = []
    for i, u in enumerate(untertitel):
        t0 = u["t0"]
        t1 = untertitel[i + 1]["t0"] if i + 1 < len(untertitel) and untertitel[i + 1]["t0"] - u["t1"] < 0.25 else u["t1"]
        text = u["text"].upper() if s["gross"] else u["text"].lower()
        text = text.replace("{", "(").replace("}", ")")
        if s.get("hervor_farbe") is not None:
            # keywords yellow and slightly larger, the rest white; one gentle pop for the whole cue
            woerter = text.split(" ")
            hv = set(u.get("hervorheben", []))
            f = int(100 * s["hervor_faktor"])
            teile = [(f"{{\\1c{_ass_farbe(s['hervor_farbe'])}\\fscx{f}\\fscy{f}}}{w_}{{\\1c{_ass_farbe(s['farbe'])}\\fscx100\\fscy100}}"
                      if j in hv else w_) for j, w_ in enumerate(woerter)]
            anim = "{\\fscx88\\fscy88\\t(0,80,\\fscx103\\fscy103)\\t(80,150,\\fscx100\\fscy100)}"
            zeilen.append(f"Dialogue: 0,{_zeit(t0)},{_zeit(t1)},Wort,,0,0,0,,{anim}{' '.join(teile)}")
            continue
        if u.get("betont"):
            f = int(100 * s["betont_faktor"])
            winkel = s["betont_winkel"] * (1 if i % 2 else -1)
            anim = (f"{{\\fscx{int(f * 0.7)}\\fscy{int(f * 0.7)}\\frz{winkel}\\i1"
                    f"\\t(0,90,\\fscx{int(f * 1.08)}\\fscy{int(f * 1.08)})\\t(90,170,\\fscx{f}\\fscy{f})}}")
        else:
            anim = "{\\fscx80\\fscy80\\t(0,70,\\fscx106\\fscy106)\\t(70,140,\\fscx100\\fscy100)}"
        zeilen.append(f"Dialogue: 0,{_zeit(t0)},{_zeit(t1)},Wort,,0,0,0,,{anim}{text}")
    return "\n".join(kopf + zeilen) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    with open(a.plan, encoding="utf-8") as f:
        p = json.load(f)
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(ass(p["untertitel"], "nexus_en"))


if __name__ == "__main__":
    main()
