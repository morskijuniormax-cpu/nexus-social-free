"""Stimmabgleich: eigene Ich-Erzählstimme so nah wie möglich an den gemessenen Stil der Referenz A bringen.

Ablauf (läuft im GitHub-Runner auf CPU, alles kostenlos):
1. Kandidaten erzeugen mit Qwen3-TTS (Apache 2.0): eingebaute Sprecher mit Stil-Anweisung und
   selbst entworfene Stimmen (VoiceDesign). Es wird keine Referenzaufnahme als Vorlage benutzt (kein Klonen).
2. Jede Aufnahme nachbearbeiten: Pausen kürzen, Tempo anheben, Tonlage anheben (mehrere Stufen).
3. Jede Variante mit stimmanalyse.messen vermessen und nach Abstand zur Referenz A sortieren.

Englisch (zusätzlich, --sprache en): gleiche Geschichte als natürliches Englisch, englische Muttersprachler-Stimmen
des Modells (Ryan, Aiden) und drei englische VoiceDesign-Entwürfe aus katalog/sprachen.json. Deutsch bleibt Standard.

Aufruf:
  python -m nexus3d.bibliothek.stimmabgleich erzeugen --gruppe custom|design [--sprache en] --out abgleich
  python -m nexus3d.bibliothek.stimmabgleich auswerten --ein abgleich --out ergebnis
"""
import argparse
import json
import math
import os
import shutil
import subprocess
import time
from pathlib import Path

from . import stimmanalyse as SA

HIER = Path(__file__).resolve().parent
TEXT = ("Bei uns an der Schule gibt es eine Regel: Wer zu spät kommt, muss vor allen tanzen. "
        "Und ich? Ich war noch nie zu spät. Bis heute. Mein Wecker hat einfach beschlossen, Urlaub zu machen. "
        "Ich renne los, ohne Schuhe, mit der Zahnbürste im Mund, und genau vor dem Schultor steht der Direktor. "
        "Mit einem Lautsprecher! Digga, ich schwöre, das war der peinlichste Montag meines Lebens.")
STIL_EN = ("Very energetic teenage boy telling his own funny story, fast pace, bright and high young voice, "
           "strong exaggerated emphasis on key words, playful, no pauses between sentences.")
DESIGNS = {
    "design_hell14": "Deutscher Junge, etwa 14 Jahre, sehr helle, hohe und klare Stimme. Er erzählt seine eigene lustige "
                     "Geschichte, extrem lebhaft und schnell, übertriebene Betonung auf Schlüsselwörtern, frech, Hochdeutsch.",
    "design_teen16": "Deutscher Teenager, 16 Jahre, heller jugendlicher Klang, sehr energisch und schnell, große Tonhöhensprünge "
                     "bei Pointen, witzig und schlagfertig, klare Aussprache ohne Dialekt.",
    "design_comedy": "Junge deutsche Comedy-Erzählstimme, hoch und hell, quirlig, spricht atemlos schnell ohne Pausen, "
                     "betont jedes wichtige Wort laut und übertrieben, wirkt wie ein aufgeregter Schüler.",
}
CUSTOM_SPRECHER = ["Aiden", "Dylan", "Ryan", "Eric"]
SEEDS = [11, 23]
# Englisch: dieselbe Geschichte, angepasst statt wörtlich übersetzt (Redewendungen und Pointe englisch)
TEXT_EN = ("At our school there's one rule: if you're late, you have to dance in front of everyone. "
           "And me? I've never been late. Until today. My alarm just decided to take a vacation. "
           "I sprint out the door, no shoes, toothbrush still in my mouth, and right at the school gate stands the principal. "
           "With a speaker! Bro, I swear, that was the most embarrassing Monday of my entire life.")
SEEDS_EN = [11, 23, 37]


def sprach_setup(sprache: str):
    """Text, Sprecher, Entwürfe, Seeds und Qwen-Sprachname je Sprache. Deutsch = bisherige Werte."""
    if sprache == "de":
        return {"text": TEXT, "custom": CUSTOM_SPRECHER, "designs": DESIGNS, "seeds": SEEDS, "language": "German",
                "instruct": STIL_EN}
    sp = json.loads((HIER / "katalog" / "sprachen.json").read_text(encoding="utf-8"))
    st = sp["stimme"][sprache]
    return {"text": TEXT_EN, "custom": st["kandidaten_custom"], "designs": st["designs"], "seeds": SEEDS_EN,
            "language": sp["sprachen"][sprache]["qwen_language"], "instruct": st["stil_instruct"]}
MODELLE = {"custom": "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice", "design": "Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign"}


def ziel():
    z = json.loads((HIER / "katalog" / "stimmen.json").read_text(encoding="utf-8"))["ziel_messung"]["A"]
    z = dict(z)
    z["pause_median_s"] = 0.1  # trocken gemessen (Mitte/Seite-Analyse), in der Mischung nicht messbar
    return z


def _ffmpeg(args):
    subprocess.run(["ffmpeg", "-y", "-v", "error"] + args, check=True)


def _hat_rubberband():
    out = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True).stdout
    return " rubberband " in out


def varianten(roh: Path, ziel_werte: dict, out: Path):
    """Erzeugt aus einer Rohaufnahme die Nachbearbeitungsstufen und misst alle."""
    erg = []
    stamm = roh.stem
    trocken = out / f"{stamm}__trocken.wav"
    _ffmpeg(["-i", str(roh), "-af",
             "silenceremove=start_periods=1:start_threshold=-45dB:stop_periods=-1:stop_duration=0.1:"
             "stop_threshold=-45dB:stop_silence=0.08,loudnorm=I=-16:TP=-1.5", "-ar", "24000", "-ac", "1", str(trocken)])
    m0 = SA.messen(SA.lade(str(trocken)))
    tempo = min(1.25, max(1.0, ziel_werte["silben_pro_s"] / max(0.5, m0["silben_pro_s"])))
    halbtoene = min(4.0, max(0.0, 12 * math.log2(ziel_werte["f0_median"] / max(60.0, m0["f0_median"]))))
    rb = _hat_rubberband()
    stufen = [("trocken", 1.0, 0.0, False), ("tempo", tempo, 0.0, False), ("tempo_hoeher_halb", tempo, halbtoene / 2, False),
              ("tempo_hoeher", tempo, halbtoene, False), ("tempo_hoeher_halb_hell", tempo, halbtoene / 2, True),
              ("tempo_hoeher_hell", tempo, halbtoene, True)]
    EQ = "highpass=f=120,equalizer=f=2800:t=q:w=1.2:g=3,treble=g=4:f=4500"
    for name, t, h, eq in stufen:
        ziel_pfad = out / f"{stamm}__{name}.wav"
        if name == "trocken":
            pass
        else:
            if t == 1.0 and h < 0.05 and name != "tempo":
                continue
            filt = []
            if h >= 0.05:
                if rb:
                    filt.append(f"rubberband=pitch={2 ** (h / 12):.4f}:tempo={t:.4f}")
                else:
                    f = 2 ** (h / 12)
                    filt.append(f"asetrate=24000*{f:.4f},aresample=24000,atempo={t / f:.4f}")
            else:
                filt.append(f"atempo={t:.4f}")
            if eq:
                filt.append(EQ)
            _ffmpeg(["-i", str(trocken), "-af", ",".join(filt) + ",loudnorm=I=-16:TP=-1.5", "-ar", "24000", str(ziel_pfad)])
        m = SA.messen(SA.lade(str(ziel_pfad))) if name != "trocken" else m0
        d, teile = SA.abstand(m, ziel_werte)
        mp3 = ziel_pfad.with_suffix(".mp3")
        _ffmpeg(["-i", str(ziel_pfad), "-codec:a", "libmp3lame", "-b:a", "128k", str(mp3)])
        erg.append({"datei": mp3.name, "stufe": name, "tempo": round(t, 3), "halbtoene": round(h, 2), "eq_hell": eq,
                    "verfahren": ("rubberband" if rb else "asetrate") if h >= 0.05 else None,
                    "abstand": d, "abweichung": teile, "messung": m,
                    "warnung": "starke Tonhöhenverschiebung, Natürlichkeit prüfen" if h > 3 else None})
    return erg


def erzeugen(gruppe: str, out: Path, sprache: str = "de"):
    import torch
    from huggingface_hub import snapshot_download
    from qwen_tts import Qwen3TTSModel
    import soundfile as sf
    out.mkdir(parents=True, exist_ok=True)
    z = ziel()
    cfg = sprach_setup(sprache)
    t0 = time.time()
    pfad = snapshot_download(MODELLE[gruppe])
    modell = Qwen3TTSModel.from_pretrained(pfad, device_map="cpu", dtype=torch.float32)
    bericht = {"gruppe": gruppe, "modell": MODELLE[gruppe], "revision": Path(pfad).name, "laden_s": round(time.time() - t0, 1),
               "text": cfg["text"], "sprache": sprache, "kandidaten": []}
    pre = "" if sprache == "de" else f"{sprache}_"
    if gruppe == "custom":
        jobs = [(f"{pre}custom_{s.lower()}_s{seed}", seed, dict(speaker=s, instruct=cfg["instruct"]))
                for s in cfg["custom"] for seed in cfg["seeds"]]
    else:
        jobs = [(f"{pre}{k}_s{seed}", seed, dict(instruct=v)) for k, v in cfg["designs"].items() for seed in cfg["seeds"]]
    for name, seed, kw in jobs:
        torch.manual_seed(seed)
        t = time.time()
        eintrag = {"id": name, "seed": seed, **kw}
        try:
            if gruppe == "custom":
                wavs, sr = modell.generate_custom_voice(text=cfg["text"], language=cfg["language"], **kw)
            else:
                wavs, sr = modell.generate_voice_design(text=cfg["text"], language=cfg["language"], **kw)
            roh = out / f"{name}.wav"
            sf.write(str(roh), wavs[0], sr)
            eintrag["synth_s"] = round(time.time() - t, 1)
            eintrag["dauer_s"] = round(len(wavs[0]) / sr, 2)
            eintrag["varianten"] = varianten(roh, z, out)
            eintrag["ok"] = True
        except Exception as e:  # noqa: BLE001
            eintrag["ok"] = False
            eintrag["fehler"] = str(e)[:400]
        bericht["kandidaten"].append(eintrag)
        (out / f"bericht_{gruppe}.json").write_text(json.dumps(bericht, ensure_ascii=False, indent=1), encoding="utf-8")
    return bericht


def auswerten(ein: Path, out: Path):
    out.mkdir(parents=True, exist_ok=True)
    z = ziel()
    alle = []
    for p in sorted(ein.rglob("bericht_*.json")):
        b = json.loads(p.read_text(encoding="utf-8"))
        for k in b["kandidaten"]:
            for v in k.get("varianten", []):
                alle.append({"kandidat": k["id"], **{x: v[x] for x in ("datei", "stufe", "tempo", "halbtoene", "abstand", "abweichung", "warnung")},
                             "messung": v["messung"], "quelle": p.parent})
    alle.sort(key=lambda x: x["abstand"])
    zeilen = ["# Stimmabgleich mit Referenz A", "",
              "Abstand 0 = gleiche Messwerte wie die Referenz; Werte je Merkmal in Toleranz-Einheiten (±1 = knapp daneben).",
              "Zum Vergleich: unser Hybrid-Lauf 3 hatte Abstand 3,48, Referenz B (anderer Sprecher, gleicher Stil) 1,33.", "",
              "Ziel A: " + ", ".join(f"{k} {z[k]}" for k in ("f0_median", "f0_spanne_halbtoene", "schwerpunkt_hz", "F1_median", "F2_median", "silben_pro_s", "dynamik_db")), "",
              "| Rang | Datei | Abstand | Tonlage | Klang (Schwerpunkt) | Tempo (Silben/s) | Hinweis |", "|---|---|---|---|---|---|---|"]
    for i, a in enumerate(alle[:15], 1):
        m = a["messung"]
        zeilen.append(f"| {i} | stimmen/{a['datei']} | {a['abstand']} | {m['f0_median']} Hz | {m['schwerpunkt_hz']} Hz | {m['silben_pro_s']} | {a['warnung'] or ''} |")
        q = Path(a["quelle"]) / a["datei"]
        if q.exists():
            (out / "stimmen").mkdir(exist_ok=True)
            shutil.copy(q, out / "stimmen" / a["datei"])
    (out / "README.md").write_text("\n".join(zeilen) + "\n", encoding="utf-8")
    for a in alle:
        a["quelle"] = str(a["quelle"])
    (out / "rangliste.json").write_text(json.dumps({"ziel": z, "rangliste": alle}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n".join(zeilen))
    return alle


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("erzeugen")
    e.add_argument("--gruppe", choices=["custom", "design"], required=True)
    e.add_argument("--sprache", choices=["de", "en"], default="de")
    e.add_argument("--out", default="abgleich")
    a = sub.add_parser("auswerten")
    a.add_argument("--ein", default="abgleich")
    a.add_argument("--out", default="ergebnis")
    args = ap.parse_args()
    if args.cmd == "erzeugen":
        erzeugen(args.gruppe, Path(args.out), args.sprache)
    else:
        auswerten(Path(args.ein), Path(args.out))


if __name__ == "__main__":
    main()
