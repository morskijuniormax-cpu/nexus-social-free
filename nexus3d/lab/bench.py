"""Auswertung des Lab-Laufs: Renderzeiten, MP4-Proben, Kontaktbögen, Renderer-Vergleich, Bildprüfung.

Erwartet: frames/<ENGINE>/f_00000.jpg … und frames/report_<ENGINE>_<shard>.json (aus scene.py).
"""
from __future__ import annotations

import json
import re
import statistics as st
import subprocess
from pathlib import Path

ENGINES = ["CYCLES", "EEVEE", "WORKBENCH"]
FPS = 30
NFRAMES = 300
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def stats(values):
    v = sorted(values)
    if not v:
        return {}
    return {"n": len(v), "mean": round(st.mean(v), 2), "median": round(st.median(v), 2),
            "p90": round(v[min(len(v) - 1, int(0.9 * len(v)))], 2), "min": round(v[0], 2), "max": round(v[-1], 2)}


def projection(steady_median, setup_s, runners=20):
    """Hochrechnung reine Renderzeit (Minuten) für 61 s und 75 s bei N parallelen Runnern."""
    out = {}
    for sec in (61, 75):
        frames = sec * FPS
        out[f"{sec}s"] = round((frames * steady_median / runners + setup_s) / 60, 1)
    return out


def collect(frames: Path) -> dict:
    res = {}
    for rp in sorted(frames.glob("report_*.json")):
        r = json.loads(rp.read_text())
        e = r["engine"]
        d = res.setdefault(e, {"reports": [], "times": {}, "first": [], "steady": [], "setup": [], "errors": []})
        d["reports"].append(r)
        if r.get("error"):
            d["errors"].append(r["error"][:600])
        fr = sorted(((int(k), v) for k, v in r.get("frames", {}).items()))
        for i, (f, t) in enumerate(fr):
            d["times"][f] = t
            (d["first"] if i == 0 else d["steady"]).append(t)
        if "setup_s" in r:
            d["setup"].append(r["setup_s"])
    return res


def make_mp4(src_dir: Path, out: Path) -> dict:
    cmd = ["ffmpeg", "-y", "-v", "error", "-framerate", str(FPS), "-start_number", "0", "-i", str(src_dir / "f_%05d.jpg"),
           "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)]
    p = run(cmd)
    if p.returncode:
        return {"ok": False, "error": p.stderr[-400:]}
    pr = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames", "-show_entries",
              "stream=codec_name,width,height,r_frame_rate,nb_read_frames", "-show_entries", "format=duration,size",
              "-of", "json", str(out)])
    info = json.loads(pr.stdout or "{}")
    s = (info.get("streams") or [{}])[0]
    fmt = info.get("format", {})
    dec = run(["ffmpeg", "-v", "error", "-i", str(out), "-f", "null", "-"])
    return {"ok": True, "codec": s.get("codec_name"), "size": f"{s.get('width')}x{s.get('height')}",
            "fps": s.get("r_frame_rate"), "frames": int(s.get("nb_read_frames", 0) or 0),
            "duration_s": round(float(fmt.get("duration", 0)), 2), "bytes": int(fmt.get("size", 0)),
            "decodes_cleanly": dec.returncode == 0 and not dec.stderr.strip()}


def sheet(images, labels, out: Path, cols: int, title: str, tile_w=270):
    from PIL import Image, ImageDraw, ImageFont
    tile_h = int(tile_w * 16 / 9)
    rows = -(-len(images) // cols)
    head, lab = 54, 30
    W, H = cols * tile_w, head + rows * (tile_h + lab)
    canvas = Image.new("RGB", (W, H), (18, 18, 22))
    dr = ImageDraw.Draw(canvas)
    try:
        f1, f2 = ImageFont.truetype(FONT, 22), ImageFont.truetype(FONT, 16)
    except Exception:  # noqa: BLE001
        f1 = f2 = ImageFont.load_default()
    dr.text((12, 14), title, fill=(245, 245, 245), font=f1)
    for i, (p, l) in enumerate(zip(images, labels)):
        x, y = (i % cols) * tile_w, head + (i // cols) * (tile_h + lab)
        if p and Path(p).exists():
            im = Image.open(p).convert("RGB").resize((tile_w, tile_h))
            canvas.paste(im, (x, y + lab))
        else:
            dr.rectangle([x + 4, y + lab, x + tile_w - 4, y + lab + tile_h], outline=(200, 60, 60), width=3)
            dr.text((x + 20, y + lab + tile_h // 2), "fehlt", fill=(230, 90, 90), font=f2)
        dr.text((x + 8, y + 6), l, fill=(255, 205, 120), font=f2)
    canvas.save(out, quality=88)
    return str(out)


def image_check(path: Path) -> dict:
    import numpy as np
    from PIL import Image
    a = np.asarray(Image.open(path).convert("L"), dtype=np.float32)
    return {"mean_luma": round(float(a.mean()), 1), "black_frac": round(float((a < 8).mean()), 3),
            "white_frac": round(float((a > 247).mean()), 3), "contrast_std": round(float(a.std()), 1)}


def ssim(ref: Path, img: Path) -> float | None:
    p = run(["ffmpeg", "-v", "info", "-i", str(img), "-i", str(ref), "-lavfi", "ssim", "-f", "null", "-"])
    m = re.search(r"All:([0-9.]+)", p.stderr)
    return round(float(m.group(1)), 4) if m else None


def evaluate(frames: Path, out: Path, assets: Path | None = None, voice: Path | None = None, runners: int = 20) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    data = collect(frames)
    rep = {"engines": {}, "vergleich": {}, "status": "LAB-TEST – nicht veröffentlicht"}
    for e in ENGINES:
        d = data.get(e)
        if not d:
            rep["engines"][e] = {"ok": False, "error": "keine Berichte"}
            continue
        r0 = d["reports"][0]
        times = d["times"]
        steady = stats(d["steady"]) or stats(d["first"])
        setup = st.median(d["setup"]) if d["setup"] else 0.0
        info = {"ok": not d["errors"] and len(times) > 0, "frames_rendered": len(times),
                "res": r0.get("res"), "samples": r0.get("samples"), "blender": r0.get("blender"),
                "s_per_frame_all": stats(list(times.values())), "s_per_frame_steady": steady,
                "first_frame_per_job": stats(d["first"]), "setup_s_median": round(setup, 1),
                "jobs": len(d["reports"]), "job_wall_s_max": round(max(r.get("total_s", 0) for r in d["reports"]), 1),
                "cpu_s_total": round(sum(times.values()) + sum(d["setup"]), 1),
                "gpu": next((r.get("gpu") for r in d["reports"] if r.get("gpu")), None),
                "errors": d["errors"][:3]}
        if steady:
            info["hochrechnung_min_bei_%d_runnern" % runners] = projection(steady["median"], setup, runners)
        src = frames / e
        if len(times) >= NFRAMES and all((src / f"f_{f:05d}.jpg").exists() for f in range(NFRAMES)):
            info["mp4"] = make_mp4(src, out / f"lab_{e.lower()}_1080x1920.mp4")
        picks = sorted(times)[:: max(1, len(times) // 8)][:8]
        info["kontaktbogen"] = sheet([src / f"f_{f:05d}.jpg" for f in picks],
                                     [f"Bild {f} · {times[f]:.1f}s" for f in picks],
                                     out / f"kontaktbogen_{e.lower()}.jpg", 4,
                                     f"{e} · {r0.get('res')} · Median {steady.get('median', '?')} s/Bild")
        info["bildpruefung"] = {str(f): image_check(src / f"f_{f:05d}.jpg") for f in picks}
        rep["engines"][e] = info
        for k in ("human", "cat", "cat_pilot_error", "cat_quaternius_error", "kitchen_parts"):
            if k in r0 and k not in rep:
                rep[k] = r0[k]
    common = None
    for e in ENGINES:
        if e in data:
            s = set(data[e]["times"])
            common = s if common is None else common & s
    common = sorted(common or [])
    if common:
        pick = [common[int(i * (len(common) - 1) / 3)] for i in range(4)] if len(common) >= 4 else common
        pick = sorted(set(pick))
        imgs, labs = [], []
        for f in pick:
            for e in ENGINES:
                imgs.append(frames / e / f"f_{f:05d}.jpg")
                t = data.get(e, {}).get("times", {}).get(f)
                labs.append(f"{e} · Bild {f}" + (f" · {t:.1f}s" if t else ""))
        rep["vergleich"]["bild"] = sheet(imgs, labs, out / "vergleich_renderer.jpg", 3,
                                         "Gleiche Bilder, drei Renderer (Spalten)")
        if "CYCLES" in data:
            rep["vergleich"]["ssim_zu_cycles"] = {
                e: {str(f): ssim(frames / "CYCLES" / f"f_{f:05d}.jpg", frames / e / f"f_{f:05d}.jpg") for f in pick}
                for e in ENGINES if e != "CYCLES" and e in data}
    if assets and (assets / "assets.json").exists():
        a = json.loads((assets / "assets.json").read_text())
        rep["assets"] = {k: {kk: v.get(kk) for kk in ("source", "commit", "license", "author", "ok", "error", "urls",
                                                       "license_on_page", "license_text_cc0")}
                         | {"files": len(v.get("files", {}))} for k, v in a["assets"].items()}
    if voice and (voice / "voice_probe.json").exists():
        rep["stimme"] = json.loads((voice / "voice_probe.json").read_text())
    (out / "lab_bericht.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1))
    (out / "LAB_BERICHT.md").write_text(markdown(rep))
    return rep


def markdown(rep: dict) -> str:
    L = ["# NEXUS Lab – Renderer-Benchmark und Asset-Test", "", "Status: Test, nichts veröffentlicht.", "",
         "| Renderer | Bilder | Median s/Bild | Mittel | Max | 1. Bild je Job | Hochrechnung 61 s / 75 s (min, 20 Runner) | MP4 |",
         "|---|---|---|---|---|---|---|---|"]
    for e, i in rep["engines"].items():
        if not i.get("frames_rendered"):
            L.append(f"| {e} | 0 | – | – | – | – | – | Fehler: {str(i.get('errors') or i.get('error'))[:120]} |")
            continue
        s, a, f1 = i["s_per_frame_steady"], i["s_per_frame_all"], i["first_frame_per_job"]
        h = next((v for k, v in i.items() if k.startswith("hochrechnung")), {})
        mp4 = i.get("mp4", {})
        L.append(f"| {e} | {i['frames_rendered']} | {s.get('median')} | {a.get('mean')} | {a.get('max')} | "
                 f"{f1.get('median')} | {h.get('61s')} / {h.get('75s')} | "
                 f"{'ja, ' + str(mp4.get('duration_s')) + ' s' if mp4.get('ok') else 'nein'} |")
    L += ["", "Hochrechnung = Bilder × Median ÷ 20 Runner + Szenenaufbau; ohne Warteschlange, Download und Zusammenbau.", ""]
    if rep.get("vergleich", {}).get("ssim_zu_cycles"):
        L += ["SSIM gegenüber Cycles (1,0 = identisch):", "```", json.dumps(rep["vergleich"]["ssim_zu_cycles"]), "```", ""]
    for k in ("human", "cat"):
        if rep.get(k):
            L += [f"## {k}", "```json", json.dumps(rep[k], ensure_ascii=False, indent=1)[:3000], "```", ""]
    return "\n".join(L)
