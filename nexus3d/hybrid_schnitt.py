"""NEXUS Hybrid: Schnitt.

segmente: legt pro Render-Teil die Figurenbilder (15/s, RGBA) über den Hintergrund, berechnet Zoom und Schwenk
          mit 30 Bildern/s und schreibt ein Video-Segment ohne Ton.
final:    hängt alle Segmente in Zeitreihenfolge aneinander, legt Originalton und Untertitel (ASS, gelbe
          Hervorhebungen) darüber und prüft das Ergebnis (Länge, Bildzahl, schwarze Bilder).

Aufruf: python3 hybrid_schnitt.py segmente --plan plan.json --platten DIR --figuren DIR --job N --out DIR
        python3 hybrid_schnitt.py final --plan plan.json --segmente DIR --ton ton.m4a --ass untertitel.ass --out video.mp4
"""
import argparse, json, math, os, subprocess, sys, time
import numpy as np
from PIL import Image

OUT_W, OUT_H = 1080, 1920


def ffmpeg():
    return os.environ.get("FFMPEG", "ffmpeg")


def smooth(u):
    u = min(1.0, max(0.0, u))
    return u * u * (3 - 2 * u)


def vignette():
    y, x = np.mgrid[0:OUT_H, 0:OUT_W].astype(np.float32)
    nx, ny = (x - OUT_W / 2) / (OUT_W * 0.62), (y - OUT_H / 2) / (OUT_H * 0.6)
    r = np.sqrt(nx * nx + ny * ny)
    return (1.0 - 0.2 * np.clip((r - 0.55) / 0.6, 0, 1) ** 1.6)[..., None]


def kamera(shot, f, canvas, overscan):
    t = f / 30.0
    b = shot["bew"]
    dauer = max(1e-3, shot["t1"] - shot["t0"])
    u = smooth((t - shot["t0"]) / dauer)
    uz = smooth((t - shot["t0"]) / b["dauer_zoom"]) if b.get("dauer_zoom") else u
    z = b["z0"] + (b["z1"] - b["z0"]) * uz
    x = b["x0"] + (b["x1"] - b["x0"]) * u
    y = b["y0"] + (b["y1"] - b["y0"]) * uz
    W, H = canvas
    w, h = W / overscan / z, H / overscan / z
    cx = W / 2 + x * (W - w) / 2
    cy = H / 2 + y * (H - h) / 2
    return (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)


def segmente(a):
    plan = json.load(open(a.plan, encoding="utf-8"))
    shots = {s["id"]: s for s in plan["shots"]}
    canvas, ov = tuple(plan["canvas"]), plan["overscan"]
    vig = vignette()
    os.makedirs(a.out, exist_ok=True)
    stat = {"job": a.job, "teile": [], "start": time.time()}
    for t in plan["teile"]:
        if t["job"] != a.job:
            continue
        shot = shots[t["shot"]]
        t0 = time.time()
        platte = Image.open(os.path.join(a.platten, f"platte_{t['welt']}_{t['setup']}.png")).convert("RGBA")
        if platte.size != canvas:
            platte = platte.resize(canvas, Image.LANCZOS)
        ziel = os.path.join(a.out, f"seg_{t['id']:03d}.mp4")
        p = subprocess.Popen([ffmpeg(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{OUT_W}x{OUT_H}",
                              "-r", "30", "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
                              "-pix_fmt", "yuv420p", ziel], stdin=subprocess.PIPE)
        cache_m, cache_img = None, None
        for f in range(t["f0"], t["f1"]):
            m = f // 2
            if m != cache_m:
                pfad = os.path.join(a.figuren, f"fig_{t['id']:03d}_{m:05d}.png")
                if not os.path.exists(pfad):
                    p.stdin.close(); p.wait()
                    sys.exit(f"Figurenbild fehlt: {pfad}")
                cache_img = Image.open(pfad).convert("RGBA")
                cache_m = m
            box = kamera(shot, f, canvas, ov)
            hg = platte.resize((OUT_W, OUT_H), Image.BICUBIC, box=box)
            sx = cache_img.size[0] / canvas[0]
            fg = cache_img.resize((OUT_W, OUT_H), Image.BICUBIC, box=tuple(v * sx for v in box))
            bild = Image.alpha_composite(hg, fg).convert("RGB")
            arr = (np.asarray(bild, dtype=np.float32) * vig).clip(0, 255).astype(np.uint8)
            p.stdin.write(arr.tobytes())
        p.stdin.close()
        if p.wait() != 0:
            sys.exit(f"ffmpeg-Fehler in Teil {t['id']}")
        stat["teile"].append({"id": t["id"], "bilder": t["f1"] - t["f0"], "s": round(time.time() - t0, 1)})
        print("SEGMENT", t["id"], t["f1"] - t["f0"], "Bilder", round(time.time() - t0, 1), "s", flush=True)
    stat["gesamt_s"] = round(time.time() - stat["start"], 1)
    json.dump(stat, open(os.path.join(a.out, f"schnitt_{a.job}.json"), "w"))


def probe(pfad, *felder):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames", "-show_entries",
                        "stream=" + ",".join(felder), "-of", "json", pfad], capture_output=True, text=True)
    return json.loads(r.stdout or "{}").get("streams", [{}])[0]


def final(a):
    plan = json.load(open(a.plan, encoding="utf-8"))
    teile = sorted(plan["teile"], key=lambda t: t["f0"])
    liste = os.path.join(a.segmente, "liste.txt")
    erwartet = 0
    with open(liste, "w") as fh:
        for t in teile:
            pfad = os.path.join(a.segmente, f"seg_{t['id']:03d}.mp4")
            if not os.path.exists(pfad):
                sys.exit(f"Segment fehlt: {pfad}")
            fh.write(f"file '{os.path.abspath(pfad)}'\n")
            erwartet += t["f1"] - t["f0"]
    roh = a.out.replace(".mp4", "_roh.mp4")
    subprocess.run([ffmpeg(), "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", liste, "-c", "copy", roh], check=True)
    vf = f"ass={a.ass}" if a.ass and os.path.exists(a.ass) else "null"
    probe_lauf = bool(plan.get("probe"))
    soll = erwartet / 30.0 if probe_lauf else plan["dauer"]
    if probe_lauf:
        vf = "null"
    subprocess.run([ffmpeg(), "-v", "error", "-y", "-i", roh, "-i", a.ton, "-map", "0:v", "-map", "1:a", "-vf", vf, "-shortest",
                    "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                    "-movflags", "+faststart", a.out], check=True)
    info = probe(a.out, "nb_read_frames", "width", "height", "r_frame_rate")
    dauer = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", a.out],
                                 capture_output=True, text=True).stdout.strip() or 0)
    bd = subprocess.run([ffmpeg(), "-v", "info", "-i", a.out, "-vf", "blackdetect=d=0.3:pix_th=0.06", "-an", "-f", "null", "-"],
                        capture_output=True, text=True).stderr
    schwarz = bd.count("black_start")
    qc = {"bilder": int(info.get("nb_read_frames", 0)), "erwartet": erwartet, "breite": info.get("width"), "hoehe": info.get("height"),
          "fps": info.get("r_frame_rate"), "dauer_s": round(dauer, 2), "soll_dauer_s": round(soll, 2), "schwarze_stellen": schwarz, "probe": probe_lauf}
    qc["bestanden"] = (qc["bilder"] == erwartet and qc["breite"] == OUT_W and qc["hoehe"] == OUT_H and schwarz == 0
                       and abs(dauer - soll) < 0.5)
    json.dump(qc, open(a.out.replace(".mp4", "_qc.json"), "w"), indent=1)
    print("QC", json.dumps(qc), flush=True)
    # Kontaktbogen: 12 Bilder
    os.makedirs("kontakt", exist_ok=True)
    n = 12
    for i in range(n):
        ts = (i + 0.5) * dauer / n
        subprocess.run([ffmpeg(), "-v", "error", "-y", "-ss", f"{ts:.2f}", "-i", a.out, "-frames:v", "1", "-vf", "scale=270:480",
                        f"kontakt/k{i:02d}.png"], check=True)
    ims = [Image.open(f"kontakt/k{i:02d}.png") for i in range(n)]
    sheet = Image.new("RGB", (270 * 6 + 50, 480 * 2 + 10), "white")
    for i, im in enumerate(ims):
        sheet.paste(im, ((i % 6) * 280, (i // 6) * 490))
    sheet.save(a.out.replace(".mp4", "_kontakt.jpg"), quality=88)
    if not qc["bestanden"]:
        sys.exit("QC nicht bestanden – Video wird NICHT als fertig markiert")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("modus", choices=["segmente", "final"])
    ap.add_argument("--plan"); ap.add_argument("--platten"); ap.add_argument("--figuren"); ap.add_argument("--job", type=int, default=0)
    ap.add_argument("--out"); ap.add_argument("--segmente"); ap.add_argument("--ton"); ap.add_argument("--ass")
    a = ap.parse_args()
    segmente(a) if a.modus == "segmente" else final(a)


if __name__ == "__main__":
    main()
