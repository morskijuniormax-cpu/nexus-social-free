"""NEXUS film – final cut: frames + dialogue -> mixed audio (music bed, sound effects, winter wind),
English subtitles (style nexus_en: white, keywords yellow) and the finished MP4 (1080x1920, 9:16, H.264/AAC).
Afterwards an automatic check (resolution, duration, frame count, black frames, audio) and a contact sheet.

Usage: python -m nexus3d.film.film_schnitt --film F.json --ton ton --frames frames --out ergebnis
"""
import argparse
import json
import subprocess
from pathlib import Path

import numpy as np

from nexus3d.bibliothek import klang as K
from nexus3d.bibliothek import untertitel_stil as U
from nexus3d.bibliothek import zusammenstellen as Z
from nexus3d.film import filmlogik as L


def _ff(args):
    subprocess.run(["ffmpeg", "-y", "-v", "error"] + args, check=True)


def wind(n, seed=5):
    rng = np.random.default_rng(seed)
    x = rng.standard_normal(n + 4000)
    k = np.ones(400) / 400                       # low-pass (soft wind)
    x = np.convolve(x, k, "same")[:n]
    lfo = 0.6 + 0.4 * np.sin(np.arange(n) / K.SR * 2 * np.pi * 0.11)
    return x / (np.abs(x).max() + 1e-9) * lfo


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--film", required=True)
    ap.add_argument("--ton", required=True)
    ap.add_argument("--frames", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    ton = Path(a.ton)
    film = L.lade(a.film, str(ton / "zeilen.json"))
    zeilen = json.loads((ton / "zeilen.json").read_text(encoding="utf-8"))

    # ---- audio mix
    sprache = K.lese_wav(str(ton / "dialog.wav"))
    n = int(film.dauer * K.SR)
    sprache = np.r_[sprache, np.zeros(max(0, n - len(sprache)))][:n]
    plan = {"musikbett": film.f.get("musikbett", "winter"), "geraeusche": film.geraeusche()}
    kat = Z.lade_katalog()
    mix, info = K.mischen(sprache, plan, kat["ton"], 16.0)
    w = wind(n) * 10 ** (-38 / 20)
    mix[:, 0] += w
    mix[:, 1] += np.roll(w, 300)
    K.schreibe_wav(str(out / "mix_roh.wav"), mix)
    K.lautheit(str(out / "mix_roh.wav"), str(out / "mix.wav"), -14.5)

    # ---- subtitles from the final English voice timing
    # reference style: exactly one word on screen at a time, shown from its start until the next word starts
    # (short gaps are bridged, never across two lines / speakers)
    cues = []
    for e in zeilen["zeilen"]:
        ws = [w for w in e.get("woerter", []) if w.get("wort", "").strip()]
        for i, w in enumerate(ws):
            t1 = w["t1"]
            if i + 1 < len(ws) and ws[i + 1]["t0"] - w["t1"] < 0.35:
                t1 = ws[i + 1]["t0"]
            wort = w["wort"].strip().strip('"')
            wort = wort.rstrip(",.;:") if not wort.endswith(("!", "?")) else wort
            cues.append({"t0": w["t0"], "t1": max(t1, w["t0"] + 0.12), "text": wort})
    (out / "untertitel.ass").write_text(U.ass(cues, "nexus_ref", position_y=0.72), encoding="utf-8")

    # ---- video
    frames = sorted(Path(a.frames).glob("f_*.png"))
    erwartet = int(np.ceil(film.dauer * film.fps))
    _ff(["-framerate", str(film.fps), "-start_number", "0", "-i", str(Path(a.frames) / "f_%05d.png"),
         "-i", str(out / "mix.wav"),
         "-vf", f"scale=1080:1920:flags=lanczos,format=yuv420p,subtitles={out / 'untertitel.ass'}",
         "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-r", str(film.fps), "-c:a", "aac", "-b:a", "192k",
         "-shortest", "-movflags", "+faststart", str(out / "film.mp4")])

    # ---- checks
    pr = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(out / "film.mp4")],
                                   capture_output=True, text=True).stdout)
    v = next(s for s in pr["streams"] if s["codec_type"] == "video")
    au = [s for s in pr["streams"] if s["codec_type"] == "audio"]
    schwarz = subprocess.run(["ffmpeg", "-v", "info", "-i", str(out / "film.mp4"), "-vf", "blackdetect=d=0.1:pix_th=0.06", "-an", "-f", "null", "-"],
                             capture_output=True, text=True).stderr.count("black_start")
    qc = {"breite": v["width"], "hoehe": v["height"], "dauer_s": round(float(pr["format"]["duration"]), 2),
          "bilder_gerendert": len(frames), "bilder_erwartet": erwartet, "audio": bool(au), "schwarze_stellen": schwarz,
          "musik_unter_sprache_db": info["musik_unter_sprache_db"], "geraeusche": info["geraeusche"],
          "untertitel": len(cues), "wortfehler_max": max(e.get("wortfehler", 0) for e in zeilen["zeilen"]),
          "mund": sorted({e.get("mund_quelle") for e in zeilen["zeilen"]})}
    qc["ok"] = (qc["breite"], qc["hoehe"]) == (1080, 1920) and 60 <= qc["dauer_s"] <= 90 and qc["audio"] \
        and qc["bilder_gerendert"] == erwartet and qc["schwarze_stellen"] == 0
    (out / "qc.json").write_text(json.dumps(qc, indent=1), encoding="utf-8")
    # contact sheet: 24 frames across the film
    _ff(["-i", str(out / "film.mp4"), "-vf", f"fps=24/{max(1.0, qc['dauer_s'])},scale=270:-1,tile=6x4", "-frames:v", "1", str(out / "kontakt.jpg")])
    print(json.dumps(qc, indent=1))
    if not qc["ok"]:
        raise SystemExit("QC failed – film is NOT marked finished")


if __name__ == "__main__":
    main()
