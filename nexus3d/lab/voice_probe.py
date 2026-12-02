"""Hörprobe für eine feste deutsche Hauptstimme mit Qwen3-TTS (Apache 2.0), läuft auf CPU im Runner.

Kandidaten:
  A/B  CustomVoice-Modell mit fertigen Sprechern (Ryan, Aiden) auf Deutsch
  C    VoiceDesign-Modell: Stimme aus einer Beschreibung entworfen
  D    Base-Modell: Stimme C als feste Referenz wiederverwendet (zweiter, anderer Text) –
       so würde die Stimme später in jedem Video identisch erzeugt.
Kein Nachbau von Roger: weder Name noch Aufnahmen von Roger werden verwendet.
"""
from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

TEXT_A = ("Hallo und willkommen bei NEXUS. Heute erzähle ich euch, was passiert, wenn zwei Katzen "
          "sich um das letzte Stück Pizza streiten. Kleiner Spoiler: Am Ende gewinnt keiner. Außer der Pizza.")
TEXT_B = ("Und genau in diesem Moment wurde allen klar: Das hier wird kein gewöhnlicher Montag. "
          "Bleibt dran, denn die Wendung kommt schneller, als ihr denkt.")
STYLE = ("Calm, relaxed and resonant male narrator voice, casual and slightly ironic, warm, "
         "clear standard German pronunciation, medium pace.")
DESIGN = ("Deutscher Erzähler, männlich, etwa 35 Jahre, tiefe, resonante und entspannte Stimme, "
          "locker und leicht ironisch, klare hochdeutsche Aussprache, mittleres Tempo.")
SEED = 20261202
MODELS = {
    "custom": "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice",
    "design": "Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign",
    "base": "Qwen/Qwen3-TTS-12Hz-1.7B-Base",
}


def _save(wav, sr, out: Path, name: str) -> dict:
    import soundfile as sf
    p = out / f"{name}.wav"
    sf.write(str(p), wav, sr)
    mp3 = out / f"{name}.mp3"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(p), "-codec:a", "libmp3lame", "-b:a", "160k", str(mp3)])
    return {"wav": p.name, "mp3": mp3.name if mp3.exists() else None, "sr": sr, "duration_s": round(len(wav) / sr, 2)}


def _load(repo: str):
    import torch
    from huggingface_hub import snapshot_download
    from qwen_tts import Qwen3TTSModel
    t = time.time()
    path = snapshot_download(repo)
    m = Qwen3TTSModel.from_pretrained(path, device_map="cpu", dtype=torch.float32)
    return m, {"repo": repo, "revision": Path(path).name, "load_s": round(time.time() - t, 1)}


def _purge(meta: dict):
    """Modell nach Gebrauch aus dem Cache löschen (Runner-Speicherplatz)."""
    import gc
    import shutil
    gc.collect()
    try:
        from huggingface_hub.constants import HF_HUB_CACHE
        shutil.rmtree(Path(HF_HUB_CACHE) / ("models--" + meta["repo"].replace("/", "--")), ignore_errors=True)
    except Exception:  # noqa: BLE001
        pass


def run(out: Path) -> dict:
    import torch
    out.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(max(1, torch.get_num_threads()))
    rep = {"engine": "qwen3-tts", "license": "Apache-2.0", "device": "cpu", "seed": SEED, "texts": {"A": TEXT_A, "B": TEXT_B},
           "kandidaten": [], "hinweis": "Hörprobe, nichts ist als Hauptstimme festgelegt, bis du sie freigibst."}

    def gen(fn, label, cfg, **kw):
        torch.manual_seed(SEED)
        t = time.time()
        try:
            wavs, sr = fn(**kw)
            info = _save(wavs[0], sr, out, label)
            info.update(cfg, synth_s=round(time.time() - t, 1))
            info["echtzeitfaktor"] = round(info["synth_s"] / max(0.1, info["duration_s"]), 2)
            info["ok"] = True
        except Exception as e:  # noqa: BLE001
            info = dict(cfg, ok=False, error=str(e)[:500])
        rep["kandidaten"].append(info)
        (out / "voice_probe.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1))
        return info

    try:
        m, meta = _load(MODELS["custom"])
        rep["speakers"] = m.get_supported_speakers()
        rep["languages"] = m.get_supported_languages()
        for spk in ("Ryan", "Aiden"):
            gen(m.generate_custom_voice, f"A_customvoice_{spk.lower()}",
                {"id": f"qwen3-customvoice-{spk.lower()}", "model": meta, "speaker": spk, "instruct": STYLE, "text": "A"},
                text=TEXT_A, language="German", speaker=spk, instruct=STYLE)
        del m
        _purge(meta)
    except Exception as e:  # noqa: BLE001
        rep["custom_error"] = str(e)[:500]
    ref = None
    try:
        m, meta = _load(MODELS["design"])
        info = gen(m.generate_voice_design, "C_voicedesign_erzaehler",
                   {"id": "qwen3-voicedesign-erzaehler", "model": meta, "instruct": DESIGN, "text": "A"},
                   text=TEXT_A, language="German", instruct=DESIGN)
        if info.get("ok"):
            ref = out / info["wav"]
        del m
        _purge(meta)
    except Exception as e:  # noqa: BLE001
        rep["design_error"] = str(e)[:500]
    if ref:
        try:
            m, meta = _load(MODELS["base"])
            gen(m.generate_voice_clone, "D_feste_stimme_aus_C",
                {"id": "qwen3-base-fixiert-aus-C", "model": meta, "reference": ref.name, "text": "B",
                 "erklaerung": "Stimme C als feste Referenz; so entsteht jedes spätere Video mit derselben Stimme."},
                text=TEXT_B, language="German", ref_audio=str(ref), ref_text=TEXT_A)
        except Exception as e:  # noqa: BLE001
            rep["base_error"] = str(e)[:500]
    (out / "voice_probe.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1))
    return rep
