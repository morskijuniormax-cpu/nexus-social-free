"""Collects the probe renders (artifacts probe-*) into a browsable result: JPGs, contact sheets, README.

Usage: python -m nexus3d.film.probe_sammeln --roh roh --out /tmp/erg --titel "Probe 12"
"""
import argparse
import glob
import os
import re

from PIL import Image, ImageDraw


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--roh", default="roh")
    ap.add_argument("--out", default="/tmp/erg")
    ap.add_argument("--titel", default="Probe")
    a = ap.parse_args()
    os.makedirs(os.path.join(a.out, "bilder"), exist_ok=True)
    os.makedirs(os.path.join(a.out, "logs"), exist_ok=True)
    pngs = sorted(glob.glob(os.path.join(a.roh, "**", "*.png"), recursive=True))
    namen = []
    for p in pngs:
        n = os.path.splitext(os.path.basename(p))[0]
        im = Image.open(p).convert("RGB")
        if im.width < 1080:
            im = im.resize((1080, int(round(im.height * 1080 / im.width))), Image.LANCZOS)
        im.save(os.path.join(a.out, "bilder", n + ".jpg"), quality=90)
        namen.append(n)
    zeiten = {}
    for lg in glob.glob(os.path.join(a.roh, "**", "blender.txt"), recursive=True):
        teil = os.path.basename(os.path.dirname(lg))
        txt = open(lg, errors="replace").read()
        open(os.path.join(a.out, "logs", teil + ".txt"), "w").write(txt[-20000:])
        for m in re.finditer(r"^BILD (\S+) ([\d.]+)", txt, re.M):
            zeiten[m.group(1)] = float(m.group(2))
    # contact sheets with labels, 4 per row
    w, h = 270, 480
    for i in range(0, len(namen), 16):
        teil = namen[i:i + 16]
        rows = (len(teil) + 3) // 4
        bl = Image.new("RGB", (4 * w, rows * (h + 22)), "white")
        d = ImageDraw.Draw(bl)
        for j, n in enumerate(teil):
            im = Image.open(os.path.join(a.out, "bilder", n + ".jpg")).resize((w, h))
            x, y = (j % 4) * w, (j // 4) * (h + 22)
            bl.paste(im, (x, y + 22))
            d.text((x + 4, y + 4), n, fill="black")
        bl.save(os.path.join(a.out, f"kontakt_{i // 16 + 1}.jpg"), quality=88)
    with open(os.path.join(a.out, "README.md"), "w") as f:
        f.write(f"# {a.titel}\n\n{len(namen)} Bilder. Nichts davon ist veröffentlicht.\n\n")
        for k in sorted(glob.glob(os.path.join(a.out, "kontakt_*.jpg"))):
            f.write(f"![{os.path.basename(k)}]({os.path.basename(k)})\n\n")
        f.write("| Bild | Renderzeit (s) |\n|---|---|\n")
        for n in namen:
            f.write(f"| [{n}](bilder/{n}.jpg) | {zeiten.get(n, '')} |\n")


if __name__ == "__main__":
    main()
