"""NEXUS film – English dialogue track for one film file (nexus3d/film/<name>.json).

Per character one fixed, original voice (Qwen3-TTS, Apache 2.0, CPU in the GitHub runner, free):
  - "klon":        clone of OUR OWN earlier recording (e.g. the VoiceDesign draft that won the English match)
  - "design_klon": VoiceDesign creates a reference once (fixed seed), every line is cloned from it
                   -> the voice stays the same in every line and every episode
  - "custom":      built-in native English speaker (e.g. Ryan) with a style instruction
No real person's voice is cloned.

Then: trim silence, place lines on one timeline, word timings with faster-whisper (MIT), mouth shapes with
Rhubarb Lip Sync (MIT), ASR check per line. Output: <out>/dialog.wav, <out>/zeilen.json, <out>/zeilen/*.wav

Usage: python -m nexus3d.film.film_ton --film nexus3d/film/snowman_alibi.json --vorlagen roh --out ton
"""
import argparse
import difflib
import json
import re
import shutil
import subprocess
import time
from pathlib import Path

import numpy as np

SR = 24000
MODELLE = {"custom": "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice", "design": "Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign",
           "base": "Qwen/Qwen3-TTS-12Hz-1.7B-Base"}
EMOTION_INSTRUCT = {"excited": "super excited and fast", "suspicious": "suspicious, lowering the voice",
                    "nervous": "nervous, talking too fast, little forced laugh", "shocked": "caught off guard, defensive",
                    "surprised": "totally surprised, voice going up", "embarrassed": "embarrassed, quick and awkward",
                    "funny": "joking, cheeky, laugh in the voice", "proud": "proud and confident", "happy": "happy and touched",
                    "neutral": "natural and relaxed",
                    "scared": "scared, voice getting quiet and shaky", "angry": "annoyed and loud", "sad": "sad and quiet"}
TEMPO = {"nex": 1.04, "jonas": 1.03, "mia": 1.0}


def _ffmpeg(args):
    subprocess.run(["ffmpeg", "-y", "-v", "error"] + args, check=True)


def lade_wav(p):
    import soundfile as sf
    x, sr = sf.read(str(p), dtype="float32")
    if x.ndim > 1:
        x = x.mean(axis=1)
    if sr != SR:
        tmp = Path(str(p) + ".rs.wav")
        _ffmpeg(["-i", str(p), "-ar", str(SR), "-ac", "1", str(tmp)])
        x, _ = sf.read(str(tmp), dtype="float32")
    return x


def schneiden(x, schwelle_db=-38.0, rand_s=0.05):
    """Trim leading/trailing silence, keep a short margin."""
    hop = int(SR * 0.01)
    e = np.array([np.sqrt(np.mean(x[i:i + hop] ** 2) + 1e-12) for i in range(0, max(1, len(x) - hop), hop)])
    db = 20 * np.log10(e + 1e-12)
    an = np.where(db > db.max() + schwelle_db)[0] if len(db) else []
    if len(an) == 0:
        return x
    a = max(0, an[0] * hop - int(rand_s * SR))
    b = min(len(x), (an[-1] + 1) * hop + int(rand_s * SR))
    return x[a:b]


def pegel(x, ziel_rms=0.085):
    r = np.sqrt(np.mean(x ** 2) + 1e-12)
    y = x * (ziel_rms / r)
    spitze = np.abs(y).max()
    return y / spitze * 0.95 if spitze > 0.95 else y


def _woerter(t):
    return re.findall(r"[A-Za-z0-9']+", t)


def wort_zeiten(skript, erkannt, dauer):
    """Script words get times from ASR words (sequence alignment); unmatched words are interpolated."""
    soll = [w for w in skript.replace("–", " ").split() if re.sub(r"[^A-Za-z0-9']", "", w)]   # keep punctuation for subtitles
    norm = [re.sub(r"[^a-z0-9']", "", w.lower()) for w in soll]
    ist = [(re.sub(r"[^a-z0-9']", "", w["wort"].lower()), w["t0"], w["t1"]) for w in erkannt]
    sm = difflib.SequenceMatcher(a=norm, b=[w[0] for w in ist], autojunk=False)
    zeiten = [None] * len(soll)
    for a, b, n in sm.get_matching_blocks():
        for k in range(n):
            zeiten[a + k] = (ist[b + k][1], ist[b + k][2])
    # interpolate gaps
    bekannt = [i for i, z in enumerate(zeiten) if z]
    if not bekannt:
        step = dauer / max(1, len(soll))
        return [{"wort": w, "t0": round(i * step, 3), "t1": round((i + 1) * step, 3)} for i, w in enumerate(soll)]
    out = []
    for i, w in enumerate(soll):
        if zeiten[i] is None:
            vor = max([j for j in bekannt if j < i], default=None)
            nach = min([j for j in bekannt if j > i], default=None)
            t_a = zeiten[vor][1] if vor is not None else 0.0
            t_b = zeiten[nach][0] if nach is not None else dauer
            lo = vor if vor is not None else -1
            hi = nach if nach is not None else len(soll)
            n_gap, k = hi - lo - 1, i - lo - 1
            f0, f1 = k / n_gap, (k + 1) / n_gap
            zeiten[i] = (t_a + (t_b - t_a) * f0, t_a + (t_b - t_a) * f1)
        out.append({"wort": w, "t0": round(zeiten[i][0], 3), "t1": round(max(zeiten[i][1], zeiten[i][0] + 0.06), 3)})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--film", required=True)
    ap.add_argument("--vorlagen", default="roh", help="folder with our own earlier recordings (voice-match artifacts)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--rhubarb", default="rhubarb")
    a = ap.parse_args()
    import soundfile as sf
    import torch
    from huggingface_hub import snapshot_download
    from qwen_tts import Qwen3TTSModel

    film = json.loads(Path(a.film).read_text(encoding="utf-8"))
    out = Path(a.out)
    (out / "zeilen").mkdir(parents=True, exist_ok=True)
    bericht = {"film": film["titel"], "stimmen": {}, "zeilen": []}
    modelle = {}

    def modell(art):
        if art not in modelle:
            t = time.time()
            modelle[art] = Qwen3TTSModel.from_pretrained(snapshot_download(MODELLE[art]), device_map="cpu", dtype=torch.float32)
            print(f"MODELL {art} {time.time() - t:.0f}s", flush=True)
        return modelle[art]

    # ---- fixed voice per character
    vorlagen = {}
    for key, c in film["besetzung"].items():
        st = c["stimme"]
        if st["typ"] == "klon":
            wav = next(Path(a.vorlagen).rglob(st["vorlage"] + ".wav"), None)
            if wav is None:
                raise SystemExit(f"reference recording {st['vorlage']}.wav not found in {a.vorlagen}")
            from nexus3d.bibliothek.stimmabgleich import TEXT_EN
            vorlagen[key] = (str(wav), TEXT_EN)
        elif st["typ"] == "design_klon":
            torch.manual_seed(st["seed"])
            wavs, sr = modell("design").generate_voice_design(text=st["vorlage_text"], language="English", instruct=st["design"])
            ref = out / f"vorlage_{key}.wav"
            sf.write(str(ref), wavs[0], sr)
            vorlagen[key] = (str(ref), st["vorlage_text"])
        bericht["stimmen"][key] = st
    if "design" in modelle:
        del modelle["design"]

    # ---- lines
    t = 0.45
    spur = []
    for z in film["zeilen"]:
        key = z["sprecher"]
        st = film["besetzung"][key]["stimme"]
        t_syn = time.time()
        # run 13a: one Jonas line came out 11 s long with garbage at the end (TTS runaway). A line may take at
        # most ~0.5 s per word + 1.3 s; otherwise it is synthesised again with another seed (max 4 tries, the
        # shortest take wins). Lines that pass on the first try stay exactly as before (same seed).
        grenze = 0.5 * len(z["text"].split()) + 1.3
        beste = None
        for versuch in range(4):
            torch.manual_seed(st.get("seed", 11) + z["id"] + 1000 * versuch)
            if st["typ"] == "custom":
                instr = f"{st['stil']}, {EMOTION_INSTRUCT.get(z['emotion'], 'natural')}"
                wavs, sr = modell("custom").generate_custom_voice(text=z["text"], language="English", speaker=st["sprecher"], instruct=instr)
            else:
                ref, ref_text = vorlagen[key]
                wavs, sr = modell("base").generate_voice_clone(text=z["text"], language="English", ref_audio=ref, ref_text=ref_text)
            roh = out / "zeilen" / f"{z['id']:02d}_{key}_roh.wav"
            sf.write(str(roh), wavs[0], sr)
            fertig = out / "zeilen" / f"{z['id']:02d}_{key}.wav"
            tempo = TEMPO.get(key, 1.0)
            _ffmpeg(["-i", str(roh), "-af", f"atempo={tempo},highpass=f=80", "-ar", str(SR), "-ac", "1", str(fertig)])
            x = pegel(schneiden(lade_wav(fertig)))
            d_ = len(x) / SR
            if beste is None or d_ < beste[0]:
                beste = (d_, x)
            if d_ <= grenze:
                break
            print(f"ZEILE {z['id']} take {versuch + 1}: {d_:.2f}s > {grenze:.2f}s, new take", flush=True)
        x = beste[1]
        sf.write(str(fertig), x, SR)
        dauer = len(x) / SR
        eintrag = {"id": z["id"], "sprecher": key, "emotion": z["emotion"], "text": z["text"], "t0": round(t, 3),
                   "t1": round(t + dauer, 3), "datei": fertig.name, "synth_s": round(time.time() - t_syn, 1)}
        spur.append((t, x))
        bericht["zeilen"].append(eintrag)
        print(f"ZEILE {z['id']} {key} {dauer:.2f}s ({eintrag['synth_s']}s)", flush=True)
        t += dauer + film.get("zwischenpause_s", 0.3) + z.get("pause_danach", 0.0)
    gesamt = bericht["zeilen"][-1]["t1"] + film.get("nachlauf_s", 1.2)
    voll = np.zeros(int(gesamt * SR) + SR)
    for t0, x in spur:
        s = int(t0 * SR)
        voll[s:s + len(x)] += x
    voll = voll[:int(gesamt * SR)]
    sf.write(str(out / "dialog.wav"), voll.astype(np.float32), SR)
    bericht["dauer_s"] = round(gesamt, 3)

    # ---- word timings + ASR check (faster-whisper)
    from faster_whisper import WhisperModel
    from nexus3d.bibliothek.aussprache import wer
    asr = WhisperModel("small.en", device="cpu", compute_type="int8")
    for e in bericht["zeilen"]:
        p = out / "zeilen" / e["datei"]
        segs, _ = asr.transcribe(str(p), language="en", word_timestamps=True, initial_prompt=e["text"], beam_size=5)
        erkannt, txt = [], []
        for sg in segs:
            txt.append(sg.text)
            for w in (sg.words or []):
                erkannt.append({"wort": w.word.strip(), "t0": float(w.start), "t1": float(w.end)})
        d = e["t1"] - e["t0"]
        e["woerter"] = [dict(w, t0=round(e["t0"] + w["t0"], 3), t1=round(e["t0"] + min(w["t1"], d), 3))
                        for w in wort_zeiten(e["text"], erkannt, d)]
        e["asr"] = " ".join(x.strip() for x in txt)
        e["wortfehler"] = wer(e["text"], e["asr"])

    # ---- mouth shapes (Rhubarb Lip Sync)
    rb = shutil.which(a.rhubarb) or (a.rhubarb if Path(a.rhubarb).exists() else None)
    for e in bericht["zeilen"]:
        p = out / "zeilen" / e["datei"]
        e["mund"] = []
        if rb:
            txtf = p.with_suffix(".txt")
            txtf.write_text(e["text"], encoding="utf-8")
            r = subprocess.run([rb, "-f", "json", "-r", "phonetic", "--extendedShapes", "GHX", "-d", str(txtf), str(p)],
                               capture_output=True, text=True)
            if r.returncode == 0:
                cues = json.loads(r.stdout).get("mouthCues", [])
                e["mund"] = [[round(e["t0"] + c["start"], 3), c["value"]] for c in cues]
        e["mund_quelle"] = "rhubarb" if e["mund"] else "lautstaerke"
    (out / "zeilen.json").write_text(json.dumps(bericht, ensure_ascii=False, indent=1), encoding="utf-8")
    z = ["# Dialogue track", "", f"Total {bericht['dauer_s']} s", "", "| # | Speaker | Duration | Word error (ASR) | Mouth |", "|---|---|---|---|---|"]
    for e in bericht["zeilen"]:
        z.append(f"| {e['id']} | {e['sprecher']} | {e['t1'] - e['t0']:.2f}s | {e['wortfehler']} | {e['mund_quelle']} |")
    (out / "README.md").write_text("\n".join(z) + "\n", encoding="utf-8")
    print("\n".join(z))


if __name__ == "__main__":
    main()
