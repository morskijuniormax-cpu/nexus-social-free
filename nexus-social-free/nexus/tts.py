"""Deutsche Sprachsynthese – ausschließlich kostenlose, lokal laufende Engines.

Reihenfolge bei engine="auto":
  1. Piper (neuronale Stimme, z. B. de_DE-thorsten-medium) – offline, MIT/GPL, kostenlos
  2. espeak-ng (Fallback, robotischer, aber immer verfügbar)
engine="test" erzeugt nur ein leises Tonsignal passender Länge (für Pipeline-Tests).
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path


class TTSError(RuntimeError):
    pass


def _run(cmd: list[str], stdin: str | None = None) -> None:
    res = subprocess.run(cmd, input=stdin, text=True, capture_output=True)
    if res.returncode != 0:
        raise TTSError(f"{cmd[0]} fehlgeschlagen ({res.returncode}): {res.stderr[-800:]}")


def _normalize(wav_in: Path, wav_out: Path) -> None:
    """Einheitliches Format: 44.1 kHz, mono, 16 bit."""
    _run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav_in),
          "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", str(wav_out)])


class PiperTTS:
    name = "piper"

    def __init__(self, model: str):
        self.model = model
        self.binary = shutil.which("piper")
        if not self.binary:
            raise TTSError("piper ist nicht installiert")
        if not Path(model).exists():
            raise TTSError(f"Piper-Stimme nicht gefunden: {model}")

    def synth(self, text: str, out: Path) -> None:
        raw = out.with_suffix(".raw.wav")
        # -m / -f werden von piper-tts 1.2 und 1.3 gleichermaßen verstanden; Text über stdin.
        cmd = [self.binary, "-m", self.model, "-f", str(raw)]
        if os.environ.get("NEXUS_LENGTH_SCALE"):  # >1 = langsamer, <1 = schneller
            cmd += ["--length-scale", os.environ["NEXUS_LENGTH_SCALE"]]
        _run(cmd, stdin=text + "\n")
        _normalize(raw, out)
        raw.unlink(missing_ok=True)


class EspeakTTS:
    name = "espeak-ng"

    def __init__(self):
        self.binary = shutil.which("espeak-ng") or shutil.which("espeak")
        if not self.binary:
            raise TTSError("espeak-ng ist nicht installiert")

    def synth(self, text: str, out: Path) -> None:
        raw = out.with_suffix(".raw.wav")
        _run([self.binary, "-v", "de", "-s", "155", "-w", str(raw), text])
        _normalize(raw, out)
        raw.unlink(missing_ok=True)


class TestTTS:
    """Kein echtes Sprechen – nur für lokale Tests der Videokette."""
    name = "test"

    def synth(self, text: str, out: Path) -> None:
        dur = max(1.2, len(text.split()) * 0.38)
        _run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
              "-i", f"sine=frequency=220:duration={dur:.2f}", "-af", "volume=0.05",
              "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", str(out)])


def get_tts(engine: str, piper_model: str | None):
    if engine == "test":
        return TestTTS()
    if engine in ("auto", "piper") and piper_model:
        try:
            return PiperTTS(piper_model)
        except TTSError as e:
            if engine == "piper":
                raise
            print(f"[tts] Piper nicht verfügbar ({e}) – nutze espeak-ng")
    return EspeakTTS()
