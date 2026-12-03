"""Schnitt und Export mit FFmpeg: Clip-Segmente + Kamerafahrt (Pan), Untertitel (ASS), Musik mit Ducking,
Lautheit −14 LUFS, H.264 1080×1920 30 fps.

Zwei Bildquellen: (a) 3D-Zeilenclips der Welt-Phase (nexus.welt, Blockfiguren je Dialogzeile, ohne Pan, nur skaliert),
(b) Fallback: die vorgerenderte Clip-Bibliothek (Branch nexus-clips) mit Kameraschwenk."""

from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path

from .config import FPS, H, W

ZOOM = 1.10  # Reserve für den Schwenk


def welt_shots(saetze: list[dict], dauer: float, welt_dir: Path, plan: list[dict]) -> list[dict] | None:
    """Je Dialogzeile ein Schnitt von ihrem Sprechbeginn bis zum Beginn der nächsten Zeile.
    Lippensynchron per Zeitdehnung: Der Clip (Mund bewegt sich bis 0,25 s vor Clipende) wird so gedehnt/gestaucht,
    dass die Mundbewegung genau mit dem echten Ton der Zeile beginnt und endet. Faktor auf 0,6–1,7 begrenzt;
    reicht der Clip dann nicht, wird er wiederholt. None, wenn ein Zeilenclip fehlt (dann greift die Clip-Bibliothek)."""
    if len(plan) != len(saetze):
        return None
    shots = []
    for i, z in enumerate(saetze):
        f = welt_dir / f"zeile_{i:03d}.mp4"
        if not f.exists():
            return None
        a = 0.0 if i == 0 else z["t0"]
        b = saetze[i + 1]["t0"] if i + 1 < len(saetze) else dauer
        d = round(b - a, 3)
        clip = plan[i]["dauer"]
        sprech = max(0.3, z["t1"] - z["t0"] + (z["t0"] if i == 0 else 0.0))
        tempo = min(1.7, max(0.6, sprech / max(0.3, clip - 0.25)))
        quelle = d / tempo
        loop = False
        if quelle > clip - 0.02:   # Pause nach der Zeile passt nicht mehr in den Clip → etwas stärker dehnen statt springen
            if d / (clip - 0.02) <= 1.7:
                tempo, quelle = d / (clip - 0.02), clip - 0.02
            else:
                loop = True
        shots.append({"datei": f.name, "dauer": d, "in_datei_s": 0.0, "pan": None, "loop": loop, "tempo": round(tempo, 4),
                      "quelle_s": round(quelle, 3), "sprecher": z.get("sprecher"), "ort": plan[i]["ort"], "clip_s": clip})
    return shots


def _pan(p: str, d: float) -> str:
    zw, zh = int(W * ZOOM) // 2 * 2, int(H * ZOOM) // 2 * 2
    dx, dy = zw - W, zh - H
    k = f"min(1,t/{max(d, 0.1):.3f})"
    x, y = {"links": (f"{dx}*(1-{k})", f"{dy // 2}"), "rechts": (f"{dx}*{k}", f"{dy // 2}"),
            "hoch": (f"{dx // 2}", f"{dy}*(1-{k})"), "runter": (f"{dx // 2}", f"{dy}*{k}")}[p]
    return f"scale={zw}:{zh}:flags=bicubic,crop={W}:{H}:'{x}':'{y}'"


def audio_mischen(sprache_wav: Path, dauer: float, out: Path, mood: str = "lounge") -> dict:
    from nexus3d.sound import mix
    return mix(dauer, [{"wav": str(sprache_wav), "t": 0.0}], [], [{"mood": mood, "t0": 0.0, "t1": dauer}], out)


def render(shots: list[dict], clips_dir: Path, audio_wav: Path, ass: Path, out: Path, dauer: float,
           threads: int | None = None, preset: str = "veryfast", fortschritt=None) -> dict:
    """Ein einziger FFmpeg-Lauf. Fortschritt wird aus -progress gelesen (echte Werte)."""
    args = ["ffmpeg", "-y", "-v", "error", "-nostdin", "-progress", "pipe:1"]
    for s in shots:
        if s["loop"]:
            args += ["-stream_loop", "-1"]
        quelle = s.get("quelle_s", s["dauer"] / s.get("tempo", 1.0))
        args += ["-ss", f"{max(0.0, s['in_datei_s']):.3f}", "-t", f"{quelle + 0.05:.3f}", "-i", str(clips_dir / s["datei"])]
    args += ["-i", str(audio_wav)]
    fc = []
    for i, s in enumerate(shots):
        bewegung = _pan(s["pan"], s["dauer"]) if s.get("pan") else f"scale={W}:{H}:flags=lanczos"
        f = s.get("tempo", 1.0)
        fc.append(f"[{i}:v]setpts={f:.4f}*(PTS-STARTPTS),fps={FPS},{bewegung},trim=duration={s['dauer']:.3f},"
                  f"setpts=PTS-STARTPTS,setsar=1,format=yuv420p[v{i}]")
    fc.append("".join(f"[v{i}]" for i in range(len(shots))) + f"concat=n={len(shots)}:v=1:a=0[cat]")
    ass_esc = str(ass).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
    fc.append(f"[cat]tpad=stop_mode=clone:stop_duration=2,trim=duration={dauer:.3f},ass='{ass_esc}',fade=t=in:st=0:d=0.3,fade=t=out:st={dauer - 0.4:.3f}:d=0.4[v]")
    fc.append(f"[{len(shots)}:a]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000,afade=t=out:st={dauer - 0.5:.3f}:d=0.5[a]")
    script = out.with_suffix(".filter.txt")
    script.write_text(";\n".join(fc))
    args += ["-filter_complex_script", str(script), "-map", "[v]", "-map", "[a]", "-t", f"{dauer:.3f}",
             "-c:v", "libx264", "-preset", preset, "-crf", "21", "-profile:v", "high", "-pix_fmt", "yuv420p",
             "-r", str(FPS), "-g", str(FPS * 2), "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
             "-movflags", "+faststart"]
    if threads:
        args += ["-threads", str(threads)]
    args.append(str(out))
    t0 = time.time()
    p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    for line in p.stdout:
        if line.startswith("out_time_us=") and fortschritt:
            try:
                fortschritt(min(1.0, int(line.split("=")[1]) / 1e6 / dauer))
            except ValueError:
                pass
    err = p.stderr.read()
    if p.wait() != 0:
        raise RuntimeError("FFmpeg fehlgeschlagen: " + err[-1500:])
    return {"render_s": round(time.time() - t0, 1), "einstellungen": len(shots), "preset": preset}
