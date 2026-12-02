"""Zusammenbau: gerenderte Frames + Ton + Untertitel → MP4 (1080×1920, H.264, 30 fps).

Prüft das tatsächliche Video (nicht nur Python-Tests):
Auflösung, Bildrate, Dauer = Zeitachse, Tonspur vorhanden und hörbar, keine schwarzen Bilder,
alle Frames vorhanden. Erstellt Kontaktbogen (ein Bild je Kameraeinstellung) und Vorschau.
"""
from __future__ import annotations

import glob
import json
import re
import subprocess
from pathlib import Path


def run(cmd, check=True):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd[:5])}…\n{r.stderr[-2000:]}")
    return r


def probe(path):
    r = run(["ffprobe", "-v", "error", "-show_entries",
             "stream=codec_type,codec_name,width,height,r_frame_rate:format=duration", "-of", "json", str(path)])
    return json.loads(r.stdout)


def assemble(build: Path, frames: Path, out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    tl = json.loads((build / "timeline.json").read_text(encoding="utf-8"))
    n, fps = tl["frames"], tl["fps"]
    have = {int(re.search(r"(\d+)", Path(p).stem).group(1)) for p in glob.glob(str(frames / "f_*.jpg"))}
    missing = [f for f in range(n) if f not in have]
    checks = []

    def check(name, ok, detail=""):
        checks.append({"check": name, "ok": bool(ok), "detail": str(detail)})

    check("Alle Frames gerendert", not missing, f"{len(have)}/{n} vorhanden" + (f", fehlend: {missing[:10]}" if missing else ""))
    if missing:
        return {"ok": False, "checks": checks}

    slug = tl["story"]
    mp4 = out / f"{slug}.mp4"
    ass = (build / "subs.ass").resolve()
    vf = (f"scale=1080:1920:flags=lanczos,unsharp=5:5:0.35,"
          f"ass='{str(ass).replace(':', chr(92) + ':')}',format=yuv420p")
    run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-start_number", "0",
         "-i", str(frames / "f_%05d.jpg"), "-i", str(build / "mix.wav"),
         "-vf", vf, "-af", "loudnorm=I=-16:TP=-1.5:LRA=11,aresample=44100",
         "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "medium", "-crf", "19",
         "-r", str(fps), "-c:a", "aac", "-b:a", "192k", "-t", f"{n / fps:.3f}",
         "-movflags", "+faststart", str(mp4)])

    # ------------------------------------------------------------ Prüfungen am fertigen MP4
    p = probe(mp4)
    v = next(s for s in p["streams"] if s["codec_type"] == "video")
    a = [s for s in p["streams"] if s["codec_type"] == "audio"]
    dur = float(p["format"]["duration"])
    num, den = [int(x) for x in v["r_frame_rate"].split("/")]
    check("Format 1080×1920 (9:16)", (v["width"], v["height"]) == (1080, 1920), f"{v['width']}×{v['height']}")
    check("H.264", v["codec_name"] == "h264", v["codec_name"])
    check("30 fps", abs(num / den - fps) < 0.01, f"{num}/{den}")
    check("Dauer = Zeitachse (±0,2 s)", abs(dur - n / fps) <= 0.2, f"{dur:.2f} s vs. {n / fps:.2f} s")
    check("Tonspur vorhanden (AAC)", bool(a) and a[0]["codec_name"] == "aac", a[0]["codec_name"] if a else "keine")
    vol = run(["ffmpeg", "-hide_banner", "-i", str(mp4), "-af", "volumedetect", "-vn", "-f", "null", "-"], check=False).stderr
    mean = float(re.search(r"mean_volume: (-?[\d.]+)", vol).group(1)) if "mean_volume" in vol else -99
    check("Ton hörbar (mittlere Lautstärke > −35 dB)", mean > -35, f"{mean} dB")
    bd = run(["ffmpeg", "-hide_banner", "-i", str(mp4), "-vf", "blackdetect=d=0.15:pix_th=0.06", "-an", "-f", "null", "-"],
             check=False).stderr
    blacks = re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", bd)
    check("Keine schwarzen Bilder", not blacks, blacks[:5])
    dec = run(["ffmpeg", "-v", "error", "-i", str(mp4), "-f", "null", "-"], check=False)
    check("Video vollständig dekodierbar", dec.returncode == 0 and not dec.stderr.strip(), dec.stderr[-300:])
    voices = {d["voice_id"]: d["engine"] for d in tl["dialogue"]}
    check("Unterschiedliche Stimmen je Figur", len(set(voices)) >= 2, voices)
    check("Keine Bildausschnitt-Warnungen des Kameraplaners", not tl["warnings"], tl["warnings"][:5])

    # ------------------------------------------------------------ Kontaktbogen
    sheet = out / "kontaktbogen.jpg"
    thumbs = []
    tmp = out / ".thumbs"
    tmp.mkdir(exist_ok=True)
    for i, sh in enumerate(tl["shots"]):
        f = (sh["f0"] + sh["f1"]) // 2
        t = f / fps
        jpg = tmp / f"s{i:02d}.jpg"
        run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t:.3f}", "-i", str(mp4), "-frames:v", "1",
             "-vf", "scale=270:480", str(jpg)])
        label = f"{i + 1:02d} {sh['kind']} {(sh.get('on') or '').replace('cat_', '')} {t:.1f}s"
        thumbs.append((jpg, label))
    try:
        from PIL import Image, ImageDraw, ImageFont
        cols = 5
        rows = (len(thumbs) + cols - 1) // cols
        W, H, pad = 270, 480, 34
        img = Image.new("RGB", (cols * W, rows * (H + pad)), (20, 20, 24))
        dr = ImageDraw.Draw(img)
        try:
            font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 18)
        except Exception:
            font = ImageFont.load_default()
        for k, (jpg, label) in enumerate(thumbs):
            x, y = (k % cols) * W, (k // cols) * (H + pad)
            img.paste(Image.open(jpg), (x, y + pad))
            dr.text((x + 8, y + 7), label, fill=(255, 220, 120), font=font)
        img.save(sheet, quality=88)
    except ImportError:
        run(["ffmpeg", "-y", "-loglevel", "error", "-pattern_type", "glob", "-i", str(tmp / "s*.jpg"),
             "-vf", "tile=5x4", str(sheet)])
    preview = out / "vorschau_540x960.mp4"
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp4), "-vf", "scale=540:960", "-c:v", "libx264",
         "-crf", "27", "-preset", "veryfast", "-c:a", "aac", "-b:a", "96k", str(preview)])

    renders = [json.loads(Path(r).read_text()) for r in glob.glob(str(frames / "render_report_*.json"))]
    rep = {
        "ok": all(c["ok"] for c in checks if c["check"] != "Keine Bildausschnitt-Warnungen des Kameraplaners"),
        "video": mp4.name, "duration_s": round(dur, 2), "frames": n, "shots": len(tl["shots"]),
        "scenes": [s["label"] for s in tl["scenes"]], "dialogue_lines": len(tl["dialogue"]),
        "voices": voices, "mean_volume_db": mean, "checks": checks,
        "render": {
            "shards": len(renders),
            "frames": sum(r["frames"] for r in renders),
            "render_s_sum": round(sum(r["render_s"] for r in renders), 1),
            "render_s_max_shard": round(max([r["render_s"] + r["build_s"] + r["anim_s"] for r in renders] or [0]), 1),
            "avg_frame_s": round(sum(r["render_s"] for r in renders) / max(1, sum(r["frames"] for r in renders)), 2),
            "blender": renders[0]["blender"] if renders else None,
            "res": renders[0]["res"] if renders else None, "samples": renders[0]["samples"] if renders else None,
        },
        "status": "ENTWURF – nicht veröffentlicht, wartet auf manuelle Freigabe",
    }
    (out / "pruefbericht.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    return rep


def preview_sheet(build: Path, frames: Path, out: Path) -> dict:
    """Stichproben-Modus: Kontaktbogen direkt aus den gerenderten Einzelbildern (ohne MP4)."""
    from PIL import Image, ImageDraw, ImageFont
    out.mkdir(parents=True, exist_ok=True)
    tl = json.loads((build / "timeline.json").read_text(encoding="utf-8"))
    imgs = sorted(glob.glob(str(frames / "f_*.jpg")))
    shots = tl["shots"]

    def shot_of(f):
        for i, sh in enumerate(shots):
            if sh["f0"] <= f < sh["f1"]:
                return i, sh
        return -1, {"kind": "?", "on": ""}

    cols, W, H, pad = 5, 270, 480, 34
    rows = (len(imgs) + cols - 1) // cols or 1
    sheet = Image.new("RGB", (cols * W, rows * (H + pad)), (20, 20, 24))
    dr = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 18)
    except Exception:
        font = ImageFont.load_default()
    for k, p in enumerate(imgs):
        f = int(re.search(r"(\d+)", Path(p).stem).group(1))
        i, sh = shot_of(f)
        x, y = (k % cols) * W, (k // cols) * (H + pad)
        sheet.paste(Image.open(p).resize((W, H)), (x, y + pad))
        dr.text((x + 8, y + 7), f"{i + 1:02d} {sh['kind']} {(sh.get('on') or '').replace('cat_', '')} f{f}",
                fill=(255, 220, 120), font=font)
    sheet.save(out / "kontaktbogen_vorschau.jpg", quality=88)
    renders = [json.loads(Path(r).read_text()) for r in glob.glob(str(frames / "render_report_*.json"))]
    rep = {"ok": len(imgs) > 0, "mode": "preview", "frames_rendered": len(imgs), "render": renders,
           "warnings": tl["warnings"], "voices": {d["voice_id"]: d["engine"] for d in tl["dialogue"]},
           "duration_s": tl["duration_s"]}
    (out / "pruefbericht_vorschau.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    return rep
