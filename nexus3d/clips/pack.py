"""Gerenderte Einzelbilder → eine MP4 je Einstellung + clips.json (Index für den Schnitt).

  python -m nexus3d.clips.pack --frames frames --out clips
"""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

from .library import FPS, TAKES


def pack(frames: Path, out: Path, crf: int = 16) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    idx, fehlt = {}, []
    for take, spec in TAKES.items():
        for cam, c in spec["cams"].items():
            name = f"{take}_{cam}"
            a, b = c["nutzbar"]
            d = frames / name
            missing = [f for f in range(a, b) if not (d / f"f_{f:05d}.jpg").exists()]
            if missing:
                fehlt.append(f"{name}: {len(missing)} Bilder fehlen (z. B. {missing[:3]})")
                continue
            ziel = out / f"{name}.mp4"
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-framerate", str(FPS), "-start_number", str(a),
                            "-i", str(d / "f_%05d.jpg"), "-frames:v", str(b - a), "-c:v", "libx264", "-preset", "medium",
                            "-crf", str(crf), "-pix_fmt", "yuv420p", "-g", "15", "-movflags", "+faststart", str(ziel)], check=True)
            idx[name] = {"datei": ziel.name, "take": take, "cam": cam, "art": c["art"], "ort": spec["ort"],
                         "start": a, "nutzbar": [a, b], "bilder": b - a, "mb": round(ziel.stat().st_size / 1e6, 2)}
    (out / "clips.json").write_text(json.dumps({"fps": FPS, "clips": idx, "fehlt": fehlt}, ensure_ascii=False, indent=1))
    return {"clips": len(idx), "fehlt": fehlt}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", default="frames")
    ap.add_argument("--out", default="clips")
    x = ap.parse_args()
    r = pack(Path(x.frames), Path(x.out))
    print(json.dumps(r, ensure_ascii=False))
    raise SystemExit(1 if r["fehlt"] else 0)
