"""Videoproduktion mit FFmpeg: 1080x1920, Szenen pro Story-Abschnitt, Karaoke-Untertitel.

Ablauf:
  1. synthesize(): Satz für Satz Sprache erzeugen, exakte Zeiten messen.
  2. compose():    Für jeden Abschnitt (Hook, Aufbau, Spannung, Wendung, Abschluss)
                   eine eigene animierte Szene, weiche Übergänge (xfade),
                   Wort-für-Wort hervorgehobene Untertitel, Fortschrittsbalken,
                   Klangfläche + Übergangs-Effekte, Lautheit nach Plattform-Standard.
Alles mit kostenlosen FFmpeg-Bordmitteln, ohne externe Bilder oder Dienste.
"""
from __future__ import annotations

import json
import random
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .story import Story

W, H, FPS = 1080, 1920, 30
BW, BH = 540, 960          # Arbeitsauflösung der Hintergründe (wird hochskaliert)
PAUSE = 0.30               # Pause zwischen Sätzen (s)
SECTION_PAUSE = 0.35       # zusätzliche Pause zwischen Abschnitten (s)
LEAD, TAIL = 0.5, 1.2      # Vorlauf / Ausklang (s)
XF = 0.6                   # Dauer der Szenenübergänge (s)

# Genre-Farben: drei Verlaufsfarben + Akzent (RGB hex) für Untertitel/Balken
PALETTES = {
    "Mystery":    ("0x0b1026", "0x3a1c5c", "0x1d4e6b", "FFC94D"),
    "Motivation": ("0x1b2a1a", "0xc06a1b", "0x6b2d10", "FFB347"),
    "Sci-Fi":     ("0x020b1c", "0x0f6c7a", "0x3b1a6e", "4DE8FF"),
    "Alltag":     ("0x2a1820", "0x7a4b2a", "0x3d5a4a", "FFD27A"),
    "Grusel":     ("0x050505", "0x4a0b12", "0x1b1f2a", "FF4D4D"),
}
DEFAULT_PALETTE = ("0x101020", "0x404080", "0x203040", "FFD24D")

# Szenen-Rezepte pro Abschnitt: (Verlaufstyp, Tempo, Textur-Dichte, Helligkeits-Puls)
SCENES = {
    "hook":      ("radial", 0.030, 0.00, 0.06),
    "aufbau":    ("linear", 0.015, 0.02, 0.00),
    "spannung":  ("spiral", 0.020, 0.05, 0.03),
    "wendung":   ("radial", 0.045, 0.08, 0.09),
    "abschluss": ("linear", 0.008, 0.03, 0.00),
}
TRANSITIONS = ["fade", "smoothup", "circleopen", "slideleft", "dissolve", "radial", "wipeup"]


@dataclass
class Speech:
    voice: Path
    timings: list[tuple[float, float]]          # pro Satz (start, ende)
    scenes: list[tuple[str, float, float]]      # pro Abschnitt (name, start, ende)
    total: float


def run(cmd: list[str]) -> str:
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Befehl fehlgeschlagen: {' '.join(cmd[:6])} …\n{res.stderr[-2000:]}")
    return res.stdout


def duration(path: Path) -> float:
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
               "-of", "default=nw=1:nk=1", str(path)])
    return float(out.strip())


def _silence(path: Path, seconds: float) -> Path:
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
         "-t", f"{seconds:.3f}", "-c:a", "pcm_s16le", str(path)])
    return path


# ------------------------------------------------------------------ Sprache
def synthesize(story: Story, tts, work: Path) -> Speech:
    work.mkdir(parents=True, exist_ok=True)
    pause = _silence(work / "pause.wav", PAUSE)
    sec_pause = _silence(work / "secpause.wav", SECTION_PAUSE)
    concat = [_silence(work / "lead.wav", LEAD)]
    timings, scenes, t, k = [], [], LEAD, 0
    for si, (name, sentences) in enumerate(story.sections):
        scene_start = 0.0 if si == 0 else t
        for sentence in sentences:
            wav = work / f"s{k:02d}.wav"
            tts.synth(sentence, wav)
            d = duration(wav)
            timings.append((t, t + d))
            t += d + PAUSE
            concat += [wav, pause]
            k += 1
        if si < len(story.sections) - 1:
            concat.append(sec_pause)
            t += SECTION_PAUSE
        scenes.append([name, scene_start, t])
    total = t + TAIL
    scenes[-1][2] = total
    for i in range(1, len(scenes)):           # lückenlos aneinanderreihen
        scenes[i - 1][2] = scenes[i][1]

    lst = work / "concat.txt"
    lst.write_text("".join(f"file '{p.resolve()}'\n" for p in concat), encoding="utf-8")
    voice = work / "voice.wav"
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
         "-c:a", "pcm_s16le", str(voice)])
    return Speech(voice, timings, [tuple(s) for s in scenes], total)


# --------------------------------------------------------------- Untertitel
def _ts(t: float) -> str:
    cs = int(round(max(0.0, t) * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _esc(text: str) -> str:
    return text.replace("\\", "/").replace("{", "(").replace("}", ")")


def _ass_color(rgb: str, alpha: str = "00") -> str:
    rgb = rgb.replace("0x", "").replace("#", "")
    return f"&H{alpha}{rgb[4:6]}{rgb[2:4]}{rgb[0:2]}".upper()


def _chunks(sentence: str, max_words: int = 4) -> list[str]:
    """Teilt einen Satz in kurze Untertitel-Häppchen, bevorzugt an Satzzeichen."""
    words = sentence.split()
    out, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) >= max_words or (len(cur) >= 2 and re.search(r"[,:;–]$", w)):
            out.append(" ".join(cur))
            cur = []
    if cur:
        if out and len(cur) == 1 and len(out[-1].split()) < max_words + 1:
            out[-1] += " " + cur[0]       # kein einzelnes Wort allein am Ende
        else:
            out.append(" ".join(cur))
    return out


def build_ass(story: Story, timings: list[tuple[float, float]], total: float,
              scenes: list[tuple[str, float, float]] | None = None, accent: str = "FFD24D") -> str:
    acc = _ass_color(accent)
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,DejaVu Sans,88,{acc},&H00FFFFFF,&H00000000,&H78000000,-1,0,0,0,100,100,0,0,1,7,4,5,80,80,0,1
Style: Big,DejaVu Sans,104,{acc},&H00FFFFFF,&H00000000,&H78000000,-1,0,0,0,100,100,0,0,1,8,5,5,70,70,0,1
Style: Title,DejaVu Sans,60,{acc},{acc},&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,5,2,8,80,80,210,1
Style: Intro,DejaVu Sans,92,&H00FFFFFF,&H00FFFFFF,&H00000000,&H78000000,-1,0,0,0,100,100,0,0,1,8,4,8,90,90,560,1
Style: Tag,DejaVu Sans,38,&H00DDDDDD,&H00DDDDDD,&H00000000,&H64000000,0,0,0,0,100,100,3,0,1,3,0,2,80,80,170,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    first = timings[0][0] if timings else 0.5
    ev = [
        # Titel groß zu Beginn, dann klein oben
        f"Dialogue: 3,{_ts(0)},{_ts(first + 2.5)},Intro,,0,0,0,,{{\\fad(150,200)\\fscx70\\fscy70\\t(0,300,\\fscx100\\fscy100)}}{_esc(story.title)}",
        f"Dialogue: 1,{_ts(first + 2.5)},{_ts(total)},Title,,0,0,0,,{{\\fad(400,600)}}{_esc(story.title)}",
        f"Dialogue: 1,{_ts(0)},{_ts(total)},Tag,,0,0,0,,{{\\fad(400,600)}}{_esc(story.genre.upper())} · ORIGINALGESCHICHTE",
    ]
    big_from = big_to = -1.0
    for name, a, b in scenes or []:
        if name == "wendung":
            big_from, big_to = a, b

    for sentence, (start, end) in zip(story.sentences, timings):
        parts = _chunks(sentence)
        total_chars = sum(len(p) for p in parts) or 1
        t = start
        for p in parts:
            d = (end - start) * len(p) / total_chars
            words = p.split()
            wchars = sum(len(w) + 1 for w in words)
            kar = "".join(
                f"{{\\k{max(1, int(round(d * 100 * (len(w) + 1) / wchars)))}}}{_esc(w)} " for w in words
            ).rstrip()
            style = "Big" if big_from <= t < big_to else "Caption"
            pop = "\\fscx80\\fscy80\\t(0,130,\\fscx104\\fscy104)\\t(130,220,\\fscx100\\fscy100)"
            if style == "Big":
                pop += "\\blur0.6"
            ev.append(f"Dialogue: 2,{_ts(t)},{_ts(t + d)},{style},,0,0,0,,{{\\fad(50,30){pop}}}{kar}")
            t += d
    return head + "\n".join(ev) + "\n"


# --------------------------------------------------------------- Hintergrund
def _scene_filter(i: int, name: str, dur: float, pal: tuple, seed: int) -> str:
    kind, speed, density, pulse = SCENES.get(name, ("linear", 0.015, 0.02, 0.0))
    r = random.Random(seed * 31 + i)
    c0, c1, c2 = pal[0], pal[1], pal[2]
    if i % 2:                                  # Farben je Szene variieren
        c0, c1, c2 = c0, c2, c1
    hue = r.choice([-25, -12, 0, 12, 25])
    g = (f"gradients=s={BW}x{BH}:r={FPS}:d={dur:.3f}:c0={c0}:c1={c1}:c2={c2}:nb_colors=3:"
         f"type={kind}:speed={speed}:seed={r.randint(1, 9999)}")
    chain = f"{g},hue=h={hue}"
    if pulse:
        chain += f",eq=brightness='{pulse}*sin(2*PI*t*1.1)':eval=frame"
    if density:
        life_col = "#" + pal[3]
        tex = (f"life=s={BW}x{BH}:r={FPS}:ratio={density}:mold=18:seed={r.randint(1, 9999)}:"
               f"life_color={life_col}:death_color=black:mold_color={c2.replace('0x', '#')},"
               f"trim=duration={dur:.3f},gblur=sigma=4")
        return (f"{chain},format=gbrp[g{i}];{tex},format=gbrp[t{i}];"
                f"[g{i}][t{i}]blend=all_mode=screen:all_opacity=0.35,"
                f"format=yuv420p,setsar=1,fps={FPS},settb=AVTB[s{i}]")
    return f"{chain},format=yuv420p,setsar=1,fps={FPS},settb=AVTB[s{i}]"


def compose(story: Story, sp: Speech, work: Path, out_mp4: Path, seed: int = 1) -> dict:
    pal = PALETTES.get(story.genre, DEFAULT_PALETTE)
    accent = pal[3]
    ass = work / "subs.ass"
    ass.write_text(build_ass(story, sp.timings, sp.total, sp.scenes, accent), encoding="utf-8")
    ass_path = str(ass.resolve()).replace(":", "\\:").replace("'", "\\'")

    r = random.Random(seed)
    parts, n = [], len(sp.scenes)
    for i, (name, a, b) in enumerate(sp.scenes):
        dur = (b - a) + (XF if i < n - 1 else 0.0)
        parts.append(_scene_filter(i, name, dur, pal, seed))
    # Übergänge: Wendung immer mit Weißblitz, sonst abwechslungsreich
    prev = "s0"
    for i in range(1, n):
        name, a, _ = sp.scenes[i]
        tr = "fadewhite" if name == "wendung" else r.choice(TRANSITIONS)
        parts.append(f"[{prev}][s{i}]xfade=transition={tr}:duration={XF}:offset={a:.3f}[x{i}]")
        prev = f"x{i}"
    bar = "#" + accent
    parts.append(
        f"[{prev}]scale={W}:{H}:flags=bicubic,noise=alls=5:allf=t,vignette=PI/5,"
        f"drawbox=x=0:y={H - 120}:w={W}:h=10:color=white@0.18:t=fill[bg];"
        f"color=c={bar}:s={W}x10:r={FPS}:d={sp.total:.3f}[bar];"
        f"[bg][bar]overlay=x='-w+w*t/{sp.total:.3f}':y={H - 120}:shortest=1,"
        f"ass='{ass_path}',format=yuv420p[v]"
    )

    # Audio: Stimme + Klangfläche + Übergangs-Rauschen + tiefer Schlag zur Wendung
    T = sp.total
    audio = [f"[0:a]aformat=sample_rates=44100:channel_layouts=mono,apad=whole_dur={T:.3f}[vo]",
             f"aevalsrc='0.016*sin(2*PI*110*t)+0.011*sin(2*PI*164.8*t)+0.009*sin(2*PI*220.5*t)"
             f"+0.006*sin(2*PI*277.2*t)*sin(2*PI*0.1*t)':s=44100:d={T:.3f},"
             f"afade=t=in:d=2,afade=t=out:st={max(0, T - 2):.3f}:d=2[pad]"]
    mix = ["[vo]", "[pad]"]
    for i in range(1, n):
        name, a, _ = sp.scenes[i]
        ms = int(max(0, a - 0.35) * 1000)
        audio.append(f"anoisesrc=d=0.9:c=pink:a=0.22:r=44100,highpass=f=500,lowpass=f=7000,"
                     f"afade=t=in:d=0.45,afade=t=out:st=0.45:d=0.45,adelay={ms}:all=1[w{i}]")
        mix.append(f"[w{i}]")
        if name == "wendung":
            ms2 = int(a * 1000)
            audio.append(f"aevalsrc='0.55*sin(2*PI*52*t)*exp(-3.2*t)':s=44100:d=1.6,adelay={ms2}:all=1[boom]")
            mix.append("[boom]")
    audio.append(f"{''.join(mix)}amix=inputs={len(mix)}:duration=first:normalize=0,"
                 f"loudnorm=I=-16:TP=-1.5:LRA=11,aresample=44100[a]")

    fc = ";".join(parts + audio)
    (work / "filter.txt").write_text(fc, encoding="utf-8")
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(sp.voice),
         "-filter_complex_script", str(work / "filter.txt"),
         "-map", "[v]", "-map", "[a]",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-r", str(FPS),
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-ar", "44100",
         "-t", f"{T:.3f}", "-movflags", "+faststart", str(out_mp4)])

    probe = json.loads(run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                            "-show_entries", "stream=width,height", "-of", "json", str(out_mp4)]))
    st = probe["streams"][0]
    if (st["width"], st["height"]) != (W, H):
        raise RuntimeError(f"Falsches Format: {st['width']}x{st['height']}")
    return {"duration_s": round(duration(out_mp4), 2), "width": W, "height": H,
            "scenes": [{"abschnitt": nme, "start_s": round(a, 2), "ende_s": round(b, 2)}
                       for nme, a, b in sp.scenes]}


def render(story: Story, tts, work: Path, out_mp4: Path, seed: int = 1) -> dict:
    """Komplett: Sprache erzeugen + Video bauen (bleibt kompatibel zu Version 0.1)."""
    sp = synthesize(story, tts, work)
    return compose(story, sp, work, out_mp4, seed)
