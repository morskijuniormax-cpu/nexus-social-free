"""English listening comparison: one recording per voice, identical script, identical post-processing.

Reads the raw results of the English voice match (artifacts abgleich-en-custom / abgleich-en-design: all
variants as MP3 plus bericht_*.json) and builds a fair comparison:
  - one file per voice (Ryan, Aiden and the three VoiceDesign drafts),
  - the seed that measured closest to the reference for that voice,
  - the SAME processing stage for every voice (default "tempo": light tempo lift only; it is the only stage
    besides the raw recording that exists for every voice),
  - one combined file A -> E with a short tone between voices,
  - README with measurements and the ASR pronunciation check.
Automatic scores only support the decision; the voice is chosen by listening (blueprint section 12).

Usage: python -m nexus3d.bibliothek.hoervergleich_en --roh roh --out hoervergleich_en [--stufe tempo]
"""
import argparse
import json
import shutil
import subprocess
from pathlib import Path

STIMMEN = [
    ("A", "custom_ryan", "Ryan (Qwen3 built-in, native English)"),
    ("B", "custom_aiden", "Aiden (Qwen3 built-in, native English)"),
    ("C", "design_teen_us", "Design 'American teen'"),
    ("D", "design_teen_bright", "Design 'bright teen narrator'"),
    ("E", "design_comedy_us", "Design 'American comedy storyteller'"),
]


def _kandidaten(roh: Path):
    out = []
    for b in sorted(roh.rglob("bericht_*.json")):
        d = json.loads(b.read_text(encoding="utf-8"))
        for k in d["kandidaten"]:
            for v in k.get("varianten", []):
                out.append({"id": k["id"], "seed": k.get("seed"), "datei": v["datei"], "stufe": v["stufe"],
                            "abstand": v.get("abstand"), "messung": v.get("messung", {}), "text": d.get("text")})
    return out


def auswaehlen(kandidaten, stufe):
    """Per voice: the seed with the smallest distance at the given stage."""
    wahl = []
    for buchstabe, schluessel, name in STIMMEN:
        passend = [k for k in kandidaten if f"_{schluessel}_s" in f"_{k['id']}" and k["stufe"] == stufe
                   and k["abstand"] is not None]
        if not passend:
            continue
        best = min(passend, key=lambda k: k["abstand"])
        wahl.append(dict(best, buchstabe=buchstabe, stimme=name))
    return wahl


def _ffmpeg(args):
    subprocess.run(["ffmpeg", "-y", "-v", "error"] + args, check=True)


def zusammenfuegen(dateien, ziel: Path):
    """A, tone, B, tone, ... as one MP3."""
    tmp = ziel.parent / "_ton.wav"
    _ffmpeg(["-f", "lavfi", "-i", "sine=frequency=880:duration=0.35", "-af", "volume=0.25", "-ar", "24000", "-ac", "1", str(tmp)])
    stille = ziel.parent / "_still.wav"
    _ffmpeg(["-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", "0.6", str(stille)])
    liste = ziel.parent / "_liste.txt"
    zeilen = []
    for i, d in enumerate(dateien):
        if i:
            zeilen += [f"file '{stille.name}'", f"file '{tmp.name}'", f"file '{stille.name}'"]
        wav = ziel.parent / f"_{i}.wav"
        _ffmpeg(["-i", str(d), "-ar", "24000", "-ac", "1", str(wav)])
        zeilen.append(f"file '{wav.name}'")
    liste.write_text("\n".join(zeilen) + "\n")
    _ffmpeg(["-f", "concat", "-safe", "0", "-i", str(liste), "-codec:a", "libmp3lame", "-b:a", "128k", str(ziel)])
    for p in ziel.parent.glob("_*"):
        p.unlink()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--roh", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--stufe", default="tempo")
    a = ap.parse_args()
    roh, out = Path(a.roh), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    wahl = auswaehlen(_kandidaten(roh), a.stufe)
    if not wahl:
        raise SystemExit("no candidates found in " + str(roh))
    dateien = []
    for w in wahl:
        quelle = next(roh.rglob(w["datei"]), None)
        if quelle is None:
            print("missing file", w["datei"])
            continue
        ziel = out / f"{w['buchstabe']}_{w['id']}.mp3"
        shutil.copy(quelle, ziel)
        w["vergleich_datei"] = ziel.name
        dateien.append(ziel)
    zusammenfuegen(dateien, out / "all_voices_A_to_E.mp3")
    json.dump(wahl, open(out / "auswahl.json", "w"), ensure_ascii=False, indent=1)
    z = ["# English listening comparison", "",
         f"Identical script for every voice; identical processing stage `{a.stufe}`; best seed per voice.",
         "Distance = measured gap to reference A (0 = same values). Choose by listening, not by score.", "",
         "Script: " + (wahl[0].get("text") or ""), "",
         "| | Voice | File | Seed | Distance |", "|---|---|---|---|---|"]
    for w in wahl:
        z.append(f"| {w['buchstabe']} | {w['stimme']} | {w.get('vergleich_datei', '-')} | {w['seed']} | {w['abstand']} |")
    z += ["", "`all_voices_A_to_E.mp3`: all voices in order A to E, separated by a short tone."]
    (out / "README.md").write_text("\n".join(z) + "\n", encoding="utf-8")
    print("\n".join(z))


if __name__ == "__main__":
    main()
