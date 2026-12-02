"""Figurenstimmen: feste Voice-ID je Figur, Emotionsstil je Satz, kostenlose Engines.

Engines:
  piper  – neuronale Offline-Stimmen (Thorsten-Emotional: 8 Sprechstile; Kerstin), CC0
  espeak – Fallback (de+m3 / de+f2), deutlich robotischer
  test   – synthetisches Silbenmuster für lokale Tests (keine echte Sprache)
Jede Stimme wird zusätzlich in Tonhöhe/Tempo angepasst, damit sich die Figuren klar unterscheiden.
"""
from __future__ import annotations

import json
import math
import shutil
import struct
import subprocess
import wave
from pathlib import Path

SR = 44100


class VoiceError(RuntimeError):
    pass


def _run(cmd, stdin=None):
    r = subprocess.run(cmd, input=stdin, text=True, capture_output=True)
    if r.returncode != 0:
        raise VoiceError(f"{cmd[0]}: {r.stderr[-600:]}")
    return r.stdout


def _shape(raw: Path, out: Path, semitones: float, tempo: float):
    p = 2 ** (semitones / 12)
    at = tempo / p
    chain = []
    while at > 2.0:
        chain.append("atempo=2.0")
        at /= 2.0
    while at < 0.5:
        chain.append("atempo=0.5")
        at /= 0.5
    chain.append(f"atempo={at:.4f}")
    af = (f"aresample={SR},asetrate={SR * p:.1f},aresample={SR},{','.join(chain)},"
          f"highpass=f=70,acompressor=threshold=-18dB:ratio=3:attack=5:release=80,"
          f"silenceremove=start_periods=1:start_threshold=-45dB,areverse,"
          f"silenceremove=start_periods=1:start_threshold=-45dB,areverse")
    _run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-af", af,
          "-ac", "1", "-ar", str(SR), "-c:a", "pcm_s16le", str(out)])


def speaker_id(model_json: Path, style: str) -> int | None:
    try:
        cfg = json.loads(Path(model_json).read_text(encoding="utf-8"))
    except Exception:
        return None
    m = cfg.get("speaker_id_map") or {}
    if not m:
        return None
    return m.get(style, m.get("neutral", next(iter(m.values()))))


class VoiceBank:
    def __init__(self, models_dir: str | Path, engine: str = "auto"):
        self.models = Path(models_dir)
        self.engine = engine
        self.used = {}   # voice_id -> tatsächlich genutzte Engine

    def synth(self, voice: dict, text: str, style: str | None, out: Path) -> str:
        out.parent.mkdir(parents=True, exist_ok=True)
        raw = out.with_suffix(".raw.wav")
        style = style or voice.get("default_style", "neutral")
        engine = self.engine
        used = None
        if engine in ("auto", "piper") and voice.get("engine") == "piper":
            try:
                self._piper(voice, text, style, raw)
                used = f"piper:{voice['model']}:{style}"
            except VoiceError as e:
                if engine == "piper":
                    raise
                print(f"[voice] Piper fehlgeschlagen für {voice['voice_id']}: {e} – nutze espeak-ng")
        if used is None and engine != "test":
            self._espeak(voice, text, raw)
            used = "espeak-ng"
        if used is None:
            self._test(text, raw)
            used = "test"
        _shape(raw, out, voice.get("pitch_semitones", 0), voice.get("tempo", 1.0))
        raw.unlink(missing_ok=True)
        self.used[voice["voice_id"]] = used.split(":")[0]
        return used

    def _piper(self, voice, text, style, raw):
        binary = shutil.which("piper")
        model = self.models / f"{voice['model']}.onnx"
        if not binary or not model.exists():
            raise VoiceError("Piper oder Stimmmodell fehlt")
        cmd = [binary, "-m", str(model), "-f", str(raw)]
        sid = speaker_id(Path(str(model) + ".json"), style)
        if sid is not None:
            cmd += ["-s", str(sid)]
        _run(cmd, stdin=text + "\n")
        if not raw.exists() or raw.stat().st_size < 2000:
            raise VoiceError("Piper hat keine Audiodaten erzeugt")

    def _espeak(self, voice, text, raw):
        binary = shutil.which("espeak-ng") or shutil.which("espeak")
        if not binary:
            raise VoiceError("espeak-ng fehlt")
        variant = "de+f2" if voice.get("pitch_semitones", 0) > 1.5 else "de+m3"
        _run([binary, "-v", variant, "-s", "150", "-w", str(raw), text])

    def _test(self, text, raw):
        """Silbenartiges Brummen mit Pausen – nur für Tests der Pipeline."""
        syll = max(2, sum(1 for ch in text.lower() if ch in "aeiouäöüy"))
        dur = 0.18 * syll + 0.2
        n = int(SR * dur)
        frames = bytearray()
        for i in range(n):
            t = i / SR
            env = max(0.0, math.sin(math.pi * (t / 0.18 % 1.0))) ** 0.6
            v = 0.3 * env * math.sin(2 * math.pi * 180 * t) * (1 + 0.3 * math.sin(2 * math.pi * 5 * t))
            frames += struct.pack("<h", int(max(-1, min(1, v)) * 32000))
        with wave.open(str(raw), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(bytes(frames))


def read_wav(path: Path):
    import numpy as np
    with wave.open(str(path), "rb") as w:
        sr = w.getframerate()
        data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
        if w.getnchannels() > 1:
            data = data.reshape(-1, w.getnchannels()).mean(axis=1)
    return data, sr


def mouth_envelope(path: Path, fps: int) -> list[float]:
    """Mundöffnung pro Frame aus der Lautstärke (keine Phonem-Erkennung)."""
    import numpy as np
    data, sr = read_wav(path)
    hop = sr / fps
    n = int(math.ceil(len(data) / hop))
    rms = np.array([np.sqrt(np.mean(data[int(i * hop):int((i + 1) * hop)] ** 2) + 1e-12) for i in range(n)])
    ref = np.percentile(rms, 92) if n else 1.0
    env = np.clip(rms / (ref + 1e-9), 0, 1.2)
    env = np.where(env < 0.12, 0, env) ** 0.7
    # leichte Glättung + Silbenrhythmus erhalten
    sm = np.convolve(env, [0.25, 0.5, 0.25], mode="same")
    return [round(float(min(1.0, v)), 3) for v in sm]
