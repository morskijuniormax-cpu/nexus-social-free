"""Videoproduktion mit FFmpeg: 1080x1920, animierter Hintergrund, Untertitel, Stimme."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from .story import Story

W, H, FPS = 1080, 1920, 30
PAUSE = 0.30      # Pause zwischen Sätzen (s)
TAIL = 1.0        # Ausklang am Ende (s)

PALETTES = {  # zwei Farben pro Genre für den animierten Verlauf
    "Mystery": ("0x0b1026", "0x3a1c5c"),
    "Motivation": ("0x1b2a1a", "0xc06a1b"),
    "Sci-Fi": ("0x020b1c", "0x0f6c7a"),
    "Alltag": ("0x2a1820", "0x7a4b2a"),
}


def run(cmd: list[str]) -> str:
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Befehl fehlgeschlagen: {' '.join(cmd[:6])} …\n{res.stderr[-1500:]}")
    return res.stdout


def duration(path: Path) -> float:
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
               "-of", "default=nw=1:nk=1", str(path)])
    return float(out.strip())


def _ts(t: float) -> str:
    cs = int(round(t * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _esc(text: str) -> str:
    return text.replace("\\", "/").replace("{", "(").replace("}", ")")


def _chunks(sentence: str, max_words: int = 5) -> list[str]:
    words = sentence.split()
    n = max(1, round(len(words) / max_words + 0.49))
    size = -(-len(words) // n)
    return [" ".join(words[i:i + size]) for i in range(0, len(words), size)]


def build_ass(story: Story, timings: list[tuple[float, float]], total: float) -> str:
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,DejaVu Sans,84,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,6,3,5,90,90,0,1
Style: Title,DejaVu Sans,62,&H0055DDFF,&H0055DDFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,5,2,8,80,80,230,1
Style: Tag,DejaVu Sans,40,&H00DDDDDD,&H00DDDDDD,&H00000000,&H64000000,0,0,0,0,100,100,2,0,1,3,0,2,80,80,200,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = [f"Dialogue: 1,{_ts(0)},{_ts(total)},Title,,0,0,0,,{{\\fad(400,400)}}{_esc(story.title)}",
          f"Dialogue: 1,{_ts(0)},{_ts(total)},Tag,,0,0,0,,{{\\fad(400,400)}}{_esc(story.genre)} · Originalgeschichte"]
    for sentence, (start, end) in zip(story.sentences, timings):
        parts = _chunks(sentence)
        total_chars = sum(len(p) for p in parts) or 1
        t = start
        for p in parts:
            d = (end - start) * len(p) / total_chars
            ev.append(f"Dialogue: 2,{_ts(t)},{_ts(t + d)},Caption,,0,0,0,,"
                      f"{{\\fad(60,40)\\fscx88\\fscy88\\t(0,140,\\fscx100\\fscy100)}}{_esc(p)}")
            t += d
    return head + "\n".join(ev) + "\n"


def render(story: Story, tts, work: Path, out_mp4: Path) -> dict:
    work.mkdir(parents=True, exist_ok=True)
    silence = work / "pause.wav"
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
         f"anullsrc=r=44100:cl=mono", "-t", str(PAUSE), "-c:a", "pcm_s16le", str(silence)])

    # 1) Satzweise Sprache erzeugen und exakte Zeiten messen
    concat, timings, t = [], [], 0.4
    lead = work / "lead.wav"
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
         "-t", "0.4", "-c:a", "pcm_s16le", str(lead)])
    concat.append(lead)
    for i, sentence in enumerate(story.sentences):
        wav = work / f"s{i:02d}.wav"
        tts.synth(sentence, wav)
        d = duration(wav)
        timings.append((t, t + d))
        t += d + PAUSE
        concat += [wav, silence]
    total = t + TAIL

    lst = work / "concat.txt"
    lst.write_text("".join(f"file '{p.resolve()}'\n" for p in concat), encoding="utf-8")
    voice = work / "voice.wav"
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
         "-c:a", "pcm_s16le", str(voice)])

    ass = work / "subs.ass"
    ass.write_text(build_ass(story, timings, total), encoding="utf-8")

    # 2) Hintergrund + Ambient-Klangfläche + Untertitel in einem Durchgang
    c0, c1 = PALETTES.get(story.genre, ("0x101020", "0x404080"))
    bg = (f"gradients=s=540x960:c0={c0}:c1={c1}:nb_colors=2:speed=0.012:"
          f"r={FPS}:d={total:.2f}:seed=7")
    pad = (f"aevalsrc='0.018*sin(2*PI*110*t)+0.012*sin(2*PI*164.8*t)+0.010*sin(2*PI*220.5*t)'"
           f":s=44100:d={total:.2f}")
    ass_path = str(ass.resolve()).replace(":", "\\:")
    fc = (f"[0:v]scale={W}:{H}:flags=bicubic,vignette=PI/5,"
          f"ass='{ass_path}',format=yuv420p[v];"
          f"[2:a]afade=t=in:d=1.5,afade=t=out:st={max(0, total - 1.5):.2f}:d=1.5[pad];"
          f"[1:a]apad=whole_dur={total:.2f}[vo];"
          f"[vo][pad]amix=inputs=2:duration=first:normalize=0,"
          f"loudnorm=I=-16:TP=-1.5:LRA=11[a]")
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    run(["ffmpeg", "-y", "-loglevel", "error",
         "-f", "lavfi", "-i", bg, "-i", str(voice), "-f", "lavfi", "-i", pad,
         "-filter_complex", fc, "-map", "[v]", "-map", "[a]",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-r", str(FPS),
         "-c:a", "aac", "-b:a", "160k", "-ar", "44100",
         "-t", f"{total:.2f}", "-movflags", "+faststart", str(out_mp4)])

    probe = json.loads(run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                            "-show_entries", "stream=width,height", "-of", "json", str(out_mp4)]))
    st = probe["streams"][0]
    if (st["width"], st["height"]) != (W, H):
        raise RuntimeError(f"Falsches Format: {st['width']}x{st['height']}")
    return {"duration_s": round(duration(out_mp4), 2), "width": W, "height": H}
