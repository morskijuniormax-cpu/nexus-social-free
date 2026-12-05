"""Stimmbank: je Figur und Emotion eine feste Referenzaufnahme (einmalig erzeugt, danach immer wiederverwendet).

Warum: Das Base-Modell (Stimmklon) übernimmt Klangfarbe UND Sprechhaltung der Referenz. Mit einer wütenden,
traurigen, aufgeregten … Referenz derselben Figur spricht die Figur im Video passend zur Szene – bei
gleichbleibender Stimme. Erzeugt wird die Bank einmalig im Workflow "NEXUS Stimmbank":
  - Robin, Kiki: eingebaute Sprecher des CustomVoice-Modells + Stil-/Emotionsanweisung (gleiche Identität)
  - Jonas, Mia, Lea, Can: VoiceDesign-Modell aus einer festen Beschreibung + Emotion, fester Seed
Ablage: Branch nexus-stimme, Ordner stimme/bank/ (MP3 + manifest.json mit Prüfsummen). Nichts wird gelöscht.
Neue Stimmen gelten erst nach Freigabe durch den Nutzer als endgültig (manifest: "freigabe": "ausstehend").
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import time
from pathlib import Path

from .config import PKG

MODELLE = {"custom": "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice", "design": "Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign"}
SEED = 20261203
EMOTIONEN = ("neutral", "aufgeregt", "wuetend", "traurig", "nervoes")


def figuren() -> dict:
    return json.loads((PKG / "figuren.json").read_text())


def norm_emotion(e) -> str:
    e = str(e or "").lower().replace("ü", "ue").replace("ö", "oe").replace("ä", "ae").strip()
    alias = {"wuetend": "wuetend", "sauer": "wuetend", "genervt": "wuetend", "aggressiv": "wuetend", "streit": "wuetend",
             "provokant": "wuetend", "froh": "aufgeregt", "freude": "aufgeregt", "lachend": "aufgeregt", "begeistert": "aufgeregt",
             "ueberrascht": "aufgeregt", "geschockt": "aufgeregt", "schockiert": "aufgeregt", "lustig": "aufgeregt",
             "enttaeuscht": "traurig", "verletzt": "traurig", "leise": "traurig", "aengstlich": "nervoes", "unsicher": "nervoes",
             "angst": "nervoes", "verlegen": "nervoes", "fluesternd": "nervoes", "ruhig": "neutral", "sachlich": "neutral",
             "cool": "neutral", "ironisch": "neutral", "sarkastisch": "neutral"}
    e = alias.get(e, e)
    return e if e in EMOTIONEN else "neutral"


def anweisung(fig: dict, emo: dict) -> str:
    s = fig["stimme"]
    if s["typ"] == "custom":
        return f"{s['stil']}. Emotion: {emo['en']}."
    return f"{s['beschreibung']} Stimmung: {emo['de']}."


def erzeugen(rolle: str, out: Path) -> dict:
    """Erzeugt alle Emotions-Referenzen einer Figur (läuft im Workflow, braucht qwen-tts + torch)."""
    import soundfile as sf
    import torch
    from huggingface_hub import snapshot_download
    from qwen_tts import Qwen3TTSModel
    cfg = figuren()
    fig = cfg["figuren"].get(rolle) or cfg.get("stimm_kandidaten", {})[rolle]   # Kandidaten: nur Hörproben zur Freigabe
    typ = fig["stimme"]["typ"]
    out.mkdir(parents=True, exist_ok=True)
    t = time.time()
    path = snapshot_download(MODELLE[typ])
    m = Qwen3TTSModel.from_pretrained(path, device_map="cpu", dtype=torch.float32)
    info = {"rolle": rolle, "modell": MODELLE[typ], "revision": Path(path).name, "laden_s": round(time.time() - t, 1),
            "seed": SEED, "eintraege": []}
    for name in EMOTIONEN:
        emo = cfg["emotionen"][name]
        torch.manual_seed(SEED)
        t = time.time()
        a = anweisung(fig, emo)
        if typ == "custom":
            wavs, sr = m.generate_custom_voice(text=emo["text"], language="German", speaker=fig["stimme"]["sprecher"], instruct=a)
        else:
            wavs, sr = m.generate_voice_design(text=emo["text"], language="German", instruct=a)
        wav = out / f"{rolle}_{name}.wav"
        sf.write(str(wav), wavs[0], sr)
        mp3 = out / f"{rolle}_{name}.mp3"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(wav), "-codec:a", "libmp3lame", "-b:a", "160k", str(mp3)], check=True)
        wav.unlink()
        info["eintraege"].append({"rolle": rolle, "emotion": name, "datei": f"stimme/bank/{mp3.name}",
                                  "sha256": hashlib.sha256(mp3.read_bytes()).hexdigest(), "text": emo["text"], "anweisung": a,
                                  "dauer_s": round(len(wavs[0]) / sr, 2), "synth_s": round(time.time() - t, 1)})
        (out / f"bank_{rolle}.json").write_text(json.dumps(info, ensure_ascii=False, indent=1))
    return info


# ---------- Laufzeit: Bank aus dem Branch laden ----------
_BANK = None


def bank(root: Path) -> dict:
    """{(rolle, emotion): eintrag} aus stimme/bank/manifest.json im Branch nexus-stimme (leer, wenn nicht vorhanden)."""
    global _BANK
    if _BANK is None:
        _BANK = {}
        try:
            subprocess.run(["git", "-C", str(root), "fetch", "-q", "--depth", "1", "origin", "nexus-stimme"], check=True,
                           capture_output=True, timeout=120)
            raw = subprocess.run(["git", "-C", str(root), "show", "FETCH_HEAD:stimme/bank/manifest.json"], check=True,
                                 capture_output=True).stdout
            sha = subprocess.run(["git", "-C", str(root), "rev-parse", "FETCH_HEAD"], capture_output=True, text=True).stdout.strip()
            for e in json.loads(raw)["eintraege"]:
                e["commit"] = sha
                _BANK[(e["rolle"], e["emotion"])] = e
        except Exception:  # noqa: BLE001 – ohne Bank greifen die festen Referenzen aus stimme.json
            _BANK = {}
    return _BANK


def referenz(root: Path, rolle: str, emotion: str) -> tuple[Path, str, dict] | None:
    """WAV-Pfad + Referenztext für (rolle, emotion); fällt auf 'neutral' zurück; None wenn nicht in der Bank."""
    b = bank(root)
    e = b.get((rolle, emotion)) or b.get((rolle, "neutral"))
    if not e:   # freigegebene Kandidatenstimme (z. B. Nex = nex_a): genau die gehörten Aufnahmen verwenden
        quelle = ((figuren()["figuren"].get(rolle) or {}).get("stimme") or {}).get("bank_von")
        if quelle:
            e = b.get((quelle, emotion)) or b.get((quelle, "neutral"))
    if not e:
        return None
    ziel = root / "studio_data" / "bank" / f"{e['rolle']}_{e['emotion']}.wav"
    if not ziel.exists():
        ziel.parent.mkdir(parents=True, exist_ok=True)
        mp3 = subprocess.run(["git", "-C", str(root), "show", f"{e['commit']}:{e['datei']}"], check=True, capture_output=True).stdout
        if hashlib.sha256(mp3).hexdigest() != e["sha256"]:
            raise RuntimeError(f"Stimmbank: falsche Prüfsumme für {e['datei']}")
        tmp = ziel.with_suffix(".mp3")
        tmp.write_bytes(mp3)
        try:
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(tmp), "-ac", "1", "-ar", "24000", str(ziel)], check=True)
        except (FileNotFoundError, subprocess.CalledProcessError):
            import soundfile as sf
            x, sr = sf.read(str(tmp), dtype="float32", always_2d=True)
            sf.write(str(ziel), x.mean(axis=1), sr)
        tmp.unlink()
    return ziel, e["text"], e
