"""Stimme reproduzierbar fixieren und Hörvergleich mit identischem Text.

Problem aus dem Stimmabgleich: Dieselbe eingebaute Stimme klingt je nach Zufallswert sehr verschieden
(Eric mit Seed 11: Abstand 0,98, mit Seed 23: 3,26). Lösung: Die gute Aufnahme wird zur festen Vorlage,
neue Sätze entstehen mit dem Qwen3-TTS-Base-Modell als Klon DIESER EIGENEN Aufnahme (keine fremde Stimme).
Danach immer dieselbe Nachbearbeitung mit festen Werten.

Ablauf:
1. Je Grundstimme (aus dem Stimmabgleich) die Rohaufnahme als Vorlage nehmen.
2. Neuen, emotionalen Testtext mit 3 Seeds erzeugen -> Wiederholbarkeit messen (Abstand zwischen den Seeds).
3. Die vier Kandidaten (Grundstimme + feste Nachbearbeitung) auf dem identischen Text erzeugen und vermessen.
4. kandidaten_fixiert.json: alles, was zum exakten Wiedererzeugen nötig ist.

Aufruf: python -m nexus3d.bibliothek.stimmfix --roh abgleich --rangliste rangliste.json --out stimmfix
"""
import argparse
import itertools
import json
import shutil
import subprocess
import time
from pathlib import Path

from . import stimmanalyse as SA
from .stimmabgleich import TEXT as VORLAGE_TEXT, ziel, _ffmpeg, _hat_rubberband

TEXT2 = ("Okay, stellt euch vor: Ich komme nach Hause, und mein Hund sitzt auf dem Sofa. Mit meiner Spielkonsole! "
         "Und er gewinnt. Ich so: Wie bitte?! Mein eigener Hund ist besser als ich. Wallah, in diesem Moment "
         "wusste ich: Mein Leben ist offiziell vorbei.")
KANDIDATEN = [  # Name, Grundstimme, Stufe aus dem Stimmabgleich
    ("1_eric_leicht_hoeher_hell", "custom_eric_s11", "tempo_hoeher_halb_hell"),
    ("2_dylan_hoeher_hell", "custom_dylan_s11", "tempo_hoeher_hell"),
    ("3_eric_leicht_hoeher", "custom_eric_s11", "tempo_hoeher_halb"),
    ("0_eric_unbearbeitet", "custom_eric_s11", "trocken"),
]
SEEDS = [1, 2, 3]
BASE = "Qwen/Qwen3-TTS-12Hz-1.7B-Base"
EQ = "highpass=f=120,equalizer=f=2800:t=q:w=1.2:g=3,treble=g=4:f=4500"
TROCKEN = ("silenceremove=start_periods=1:start_threshold=-45dB:stop_periods=-1:stop_duration=0.1:"
           "stop_threshold=-45dB:stop_silence=0.08")


def kette(ein, aus, tempo, halbtoene, hell):
    """Feste Nachbearbeitung: Pausen kürzen, Tempo, Tonlage, Klang, Lautheit."""
    f = [TROCKEN]
    if halbtoene >= 0.05:
        if _hat_rubberband():
            f.append(f"rubberband=pitch={2 ** (halbtoene / 12):.4f}:tempo={tempo:.4f}")
        else:
            p = 2 ** (halbtoene / 12)
            f.append(f"asetrate=24000*{p:.4f},aresample=24000,atempo={tempo / p:.4f}")
    elif abs(tempo - 1) > 1e-3:
        f.append(f"atempo={tempo:.4f}")
    if hell:
        f.append(EQ)
    f.append("loudnorm=I=-16:TP=-1.5")
    _ffmpeg(["-i", str(ein), "-af", ",".join(f), "-ar", "24000", "-ac", "1", str(aus)])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--roh", required=True, help="Ordner mit den Rohaufnahmen aus dem Stimmabgleich (*.wav)")
    ap.add_argument("--rangliste", required=True)
    ap.add_argument("--out", default="stimmfix")
    a = ap.parse_args()
    out = Path(a.out)
    (out / "vorlagen").mkdir(parents=True, exist_ok=True)
    (out / "hoervergleich").mkdir(exist_ok=True)
    (out / "wiederholbarkeit").mkdir(exist_ok=True)
    rang = json.loads(Path(a.rangliste).read_text(encoding="utf-8"))["rangliste"]
    param = {(r["kandidat"], r["stufe"]): r for r in rang}
    z = ziel()

    import torch
    import soundfile as sf
    from huggingface_hub import snapshot_download
    from qwen_tts import Qwen3TTSModel
    pfad = snapshot_download(BASE)
    modell = Qwen3TTSModel.from_pretrained(pfad, device_map="cpu", dtype=torch.float32)
    bericht = {"modell": BASE, "revision": Path(pfad).name, "text": TEXT2, "vorlage_text": VORLAGE_TEXT,
               "grundstimmen": {}, "kandidaten": []}

    for basis in sorted({k[1] for k in KANDIDATEN}):
        roh = next(Path(a.roh).rglob(f"{basis}.wav"), None)
        if roh is None:
            bericht["grundstimmen"][basis] = {"fehler": "Rohaufnahme nicht gefunden"}
            continue
        vorlage = out / "vorlagen" / f"{basis}.wav"
        shutil.copy(roh, vorlage)
        erg = {"vorlage": f"vorlagen/{basis}.wav", "seeds": {}}
        for seed in SEEDS:
            torch.manual_seed(seed)
            t = time.time()
            wavs, sr = modell.generate_voice_clone(text=TEXT2, language="German", ref_audio=str(vorlage), ref_text=VORLAGE_TEXT)
            w = out / "wiederholbarkeit" / f"{basis}_seed{seed}.wav"
            sf.write(str(w), wavs[0], sr)
            tr = out / "wiederholbarkeit" / f"{basis}_seed{seed}_trocken.wav"
            kette(w, tr, 1.0, 0.0, False)
            m = SA.messen(SA.lade(str(tr)))
            erg["seeds"][seed] = {"synth_s": round(time.time() - t, 1), "messung": m, "abstand_zu_A": SA.abstand(m, z)[0]}
            _ffmpeg(["-i", str(tr), "-b:a", "128k", str(tr.with_suffix(".mp3"))])
        paare = [SA.abstand(erg["seeds"][x]["messung"], erg["seeds"][y]["messung"])[0] for x, y in itertools.combinations(SEEDS, 2)]
        erg["abstand_zwischen_seeds_max"] = round(max(paare), 3)
        erg["abstand_zwischen_seeds_mittel"] = round(sum(paare) / len(paare), 3)
        bericht["grundstimmen"][basis] = erg
        (out / "stimmfix.json").write_text(json.dumps(bericht, ensure_ascii=False, indent=1), encoding="utf-8")

    for name, basis, stufe in KANDIDATEN:
        p = param.get((basis, stufe))
        quelle = out / "wiederholbarkeit" / f"{basis}_seed1.wav"
        if p is None or not quelle.exists():
            bericht["kandidaten"].append({"name": name, "fehler": "Parameter oder Aufnahme fehlt"})
            continue
        ziel_wav = out / "hoervergleich" / f"{name}.wav"
        hell = stufe.endswith("_hell")
        kette(quelle, ziel_wav, p["tempo"], p["halbtoene"], hell)
        m = SA.messen(SA.lade(str(ziel_wav)))
        d, teile = SA.abstand(m, z)
        mp3 = ziel_wav.with_suffix(".mp3")
        _ffmpeg(["-i", str(ziel_wav), "-b:a", "160k", str(mp3)])
        ziel_wav.unlink()
        bericht["kandidaten"].append({
            "name": name, "datei": f"hoervergleich/{mp3.name}", "abstand_zu_A": d, "abweichung": teile, "messung": m,
            "fixierung": {"modell": BASE, "revision": bericht["revision"], "vorlage": f"vorlagen/{basis}.wav",
                          "vorlage_text": VORLAGE_TEXT, "seed": 1, "tempo": p["tempo"], "halbtoene": p["halbtoene"],
                          "hell_eq": EQ if hell else None, "pausen": TROCKEN, "lautheit": "loudnorm I=-16 TP=-1.5"}})
    (out / "stimmfix.json").write_text(json.dumps(bericht, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "kandidaten_fixiert.json").write_text(json.dumps([k for k in bericht["kandidaten"] if "fixierung" in k],
                                                            ensure_ascii=False, indent=1), encoding="utf-8")
    # alle vier nacheinander, mit kurzem Signalton dazwischen
    liste = [out / k["datei"] for k in bericht["kandidaten"] if "datei" in k]
    if liste:
        ton = out / "ton.wav"
        _ffmpeg(["-f", "lavfi", "-i", "sine=frequency=880:duration=0.25", "-af", "volume=0.3,apad=pad_dur=0.7", "-ar", "24000", "-ac", "1", str(ton)])
        args, filt = [], []
        for i, f in enumerate(liste):
            args += ["-i", str(ton), "-i", str(f)]
            filt.append(f"[{2 * i}:a][{2 * i + 1}:a]")
        _ffmpeg(args + ["-filter_complex", "".join(filt) + f"concat=n={2 * len(liste)}:v=0:a=1", "-b:a", "160k",
                        str(out / "hoervergleich" / "alle_vier_nacheinander.mp3")])
        ton.unlink()
    zeilen = ["# Hörvergleich: vier Kandidaten, identischer Text", "", f"Text: „{TEXT2}“", "",
              "| Kandidat | Abstand zu A | Tonlage | Helligkeit | Tempo |", "|---|---|---|---|---|"]
    for k in bericht["kandidaten"]:
        if "messung" in k:
            m = k["messung"]
            zeilen.append(f"| {k['name']} | {k['abstand_zu_A']} | {m['f0_median']} Hz | {m['schwerpunkt_hz']} Hz | {m['silben_pro_s']} |")
    zeilen += ["", "## Wiederholbarkeit (Klon der eigenen Vorlage, 3 Seeds)", "", "| Grundstimme | Abstand zwischen Seeds (max) | (mittel) |", "|---|---|---|"]
    for b, e in bericht["grundstimmen"].items():
        zeilen.append(f"| {b} | {e.get('abstand_zwischen_seeds_max')} | {e.get('abstand_zwischen_seeds_mittel')} |")
    (out / "README.md").write_text("\n".join(zeilen) + "\n", encoding="utf-8")
    print("\n".join(zeilen))


if __name__ == "__main__":
    main()
