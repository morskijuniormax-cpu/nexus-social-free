"""Die feste Hauptstimme (Qwen3-TTS, Apache 2.0). Konfiguration ausschließlich aus stimme.json.

Modus "clone": eine einmal entworfene Referenzaufnahme (eigene Stimme, kein Fremdklon) wird mit dem Base-Modell
für jeden Satz wiederverwendet → identische Stimme in jedem Video.
Modus "custom": fester Sprecher des CustomVoice-Modells + feste Stil-Anweisung.
Jeder Satz bekommt einen festen Seed. Nachbearbeitung: Stille kappen, Lautstärke angleichen, 44,1 kHz.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import time
import wave
from pathlib import Path

import numpy as np

from .config import ROOT, SATZ_PAUSE, stimme

SR = 44100


def _write(path: Path, data: np.ndarray, sr: int = SR):
    d = np.clip(data, -1, 1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((d * 32767).astype(np.int16).tobytes())


def _read(path: Path):
    with wave.open(str(path), "rb") as w:
        sr = w.getframerate()
        d = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
        if w.getnchannels() > 1:
            d = d.reshape(-1, w.getnchannels()).mean(axis=1)
    return d, sr


def _resample(x: np.ndarray, sr: int) -> np.ndarray:
    if sr == SR:
        return x.astype(np.float32)
    n = int(round(len(x) * SR / sr))
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)


def nachbearbeiten(x: np.ndarray, sr: int, ziel_rms_db: float = -20.0) -> np.ndarray:
    """Stille an den Rändern kappen (20 ms Rest), auf feste Lautheit bringen, nach 44,1 kHz."""
    x = _resample(np.asarray(x, dtype=np.float32).reshape(-1), sr)
    env = np.convolve(np.abs(x), np.ones(441) / 441, mode="same")
    idx = np.where(env > 0.01)[0]
    if len(idx):
        a, b = max(0, idx[0] - 882), min(len(x), idx[-1] + 2646)
        x = x[a:b]
    rms = float(np.sqrt(np.mean(x ** 2))) or 1e-6
    x = x * (10 ** (ziel_rms_db / 20) / rms)
    peak = float(np.max(np.abs(x))) or 1.0
    if peak > 0.97:
        x = x * (0.97 / peak)
    fade = min(len(x) // 4, int(0.01 * SR))
    if fade:
        x[:fade] *= np.linspace(0, 1, fade)
        x[-fade:] *= np.linspace(1, 0, fade)
    return x


def referenz_holen(cfg: dict) -> Path:
    """Die feste Referenzaufnahme liegt unveränderlich im Branch nexus-stimme (Commit in stimme.json festgelegt).
    Fehlt sie lokal, wird sie von dort geholt und nach WAV gewandelt; die Prüfsumme muss passen."""
    import hashlib
    ref = ROOT / cfg["referenz_audio"]
    if not ref.exists():
        q = cfg["referenz_quelle"]
        ref.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "-C", str(ROOT), "fetch", "-q", "--depth", "1", "origin", q["branch"]], check=True)
        mp3 = subprocess.run(["git", "-C", str(ROOT), "show", f"FETCH_HEAD:{q['datei']}"], check=True, capture_output=True).stdout
        if hashlib.sha256(mp3).hexdigest() != q["sha256"]:
            raise RuntimeError("Referenzaufnahme hat falsche Prüfsumme – Stimme wird nicht verwendet")
        tmp = ref.with_suffix(".mp3")
        tmp.write_bytes(mp3)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(tmp), "-ac", "1", "-ar", "24000", str(ref)], check=True)
        tmp.unlink()
    return ref


def erwartete_dauer(text: str) -> float:
    return max(0.8, len(text) / 14.5)


class Stimme:
    """Lädt das Modell einmal und spricht beliebig viele Sätze mit derselben Stimme."""

    def __init__(self, cfg: dict | None = None):
        self.cfg = cfg or stimme()
        self.engine = self.cfg["engine"]
        self.model = None
        self.prompt = None
        self.load_s = 0.0
        if self.engine == "qwen3-tts":
            self._load_qwen()
        elif self.engine == "test":
            if not shutil.which("espeak-ng"):
                raise RuntimeError("Test-Stimme braucht espeak-ng")
        else:
            raise RuntimeError(f"Unbekannte Stimm-Engine: {self.engine}")

    def _load_qwen(self):
        import torch
        from huggingface_hub import snapshot_download
        from qwen_tts import Qwen3TTSModel
        t = time.time()
        torch.set_num_threads(max(1, torch.get_num_threads()))
        path = snapshot_download(self.cfg["modell"], revision=self.cfg.get("revision"))
        self.revision = Path(path).name
        self.model = Qwen3TTSModel.from_pretrained(path, device_map="cpu", dtype=torch.float32)
        if self.cfg["modus"] == "clone":
            ref = referenz_holen(self.cfg)
            self.prompt = self.model.create_voice_clone_prompt(ref_audio=str(ref), ref_text=self.cfg["referenz_text"])
        self.load_s = round(time.time() - t, 1)

    def _gen(self, texts: list[str], seed: int):
        c = self.cfg
        gen_kw = c.get("generierung", {})
        if self.engine == "test":
            out = []
            for t in texts:
                p = Path("/tmp/_nx_test.wav")
                subprocess.run(["espeak-ng", "-v", "de", "-s", "165", "-w", str(p), t], check=True, capture_output=True)
                out.append(_read(p))
            return out
        import torch
        torch.manual_seed(seed)
        if c["modus"] == "clone":
            wavs, sr = self.model.generate_voice_clone(text=texts, language=[c["sprache"]] * len(texts),
                                                      voice_clone_prompt=self.prompt * len(texts), **gen_kw)
        else:
            wavs, sr = self.model.generate_custom_voice(text=texts, language=[c["sprache"]] * len(texts),
                                                       speaker=[c["sprecher"]] * len(texts),
                                                       instruct=[c.get("anweisung", "")] * len(texts), **gen_kw)
        return [(np.asarray(w, dtype=np.float32), sr) for w in wavs]

    def saetze_erzeugen(self, saetze: list[str], seed_offset: int = 0, fortschritt=None) -> tuple[list[np.ndarray], list[int]]:
        """Erzeugt jeden Satz (gebündelt), prüft Plausibilität, generiert Ausreißer gezielt neu. seed_offset = Index
        des ersten Satzes im Gesamtskript → derselbe Satz bekommt immer denselben Seed, egal wie aufgeteilt wird."""
        seed0 = int(self.cfg.get("seed", 1)) + seed_offset
        batch = int(self.cfg.get("batch", 8))
        rms = self.cfg.get("rms_db", -20.0)
        res = [None] * len(saetze)
        for i in range(0, len(saetze), batch):
            part = saetze[i:i + batch]
            for j, (x, sr) in enumerate(self._gen(part, seed0 + i)):
                res[i + j] = nachbearbeiten(x, sr, rms)
            if fortschritt:
                fortschritt(min(len(saetze), i + batch), len(saetze))
        neu = []
        for k, (s, x) in enumerate(zip(saetze, res)):
            for versuch in range(2):
                if _plausibel(s, x):
                    break
                y, sr = self._gen([s], seed0 + 1000 * (versuch + 1) + k)[0]
                x = nachbearbeiten(y, sr, rms)
                neu.append(seed_offset + k)
            res[k] = x
        tempo = float(self.cfg.get("tempo", 1.0))
        if tempo != 1.0:
            res = [_tempo(x, tempo) for x in res]
        return res, neu

    def sprich(self, saetze: list[str], out: Path, fortschritt=None) -> dict:
        out.mkdir(parents=True, exist_ok=True)
        t0 = time.time()
        res, neu = self.saetze_erzeugen(saetze, 0, fortschritt)
        info = zusammensetzen(saetze, res, out)
        info.update({"engine": self.engine, "stimme": self.cfg.get("name"), "modell": self.cfg.get("modell"),
                     "revision": getattr(self, "revision", None), "modus": self.cfg.get("modus"), "neu_generiert": neu,
                     "synth_s": round(time.time() - t0, 1), "modell_laden_s": self.load_s})
        (out / "sprache.json").write_text(json.dumps(info, ensure_ascii=False, indent=1))
        return info


def _plausibel(s: str, x: np.ndarray) -> bool:
    e = erwartete_dauer(s)
    return 0.45 * e <= len(x) / SR <= 2.4 * e


def zusammensetzen(saetze: list[str], res: list[np.ndarray], out: Path) -> dict:
    """Sätze mit fester Pause zu sprache.wav; liefert Satz-Zeitstempel für Schnitt und Untertitel."""
    pause = np.zeros(int(SATZ_PAUSE * SR), dtype=np.float32)
    teile, zeiten, t = [np.zeros(int(0.15 * SR), dtype=np.float32)], [], 0.15
    for s, x in zip(saetze, res):
        zeiten.append({"text": s, "t0": round(t, 3), "t1": round(t + len(x) / SR, 3), "ok": _plausibel(s, x)})
        teile += [x, pause]
        t += len(x) / SR + SATZ_PAUSE
    sprache = np.concatenate(teile)
    _write(out / "sprache.wav", sprache)
    return {"saetze": zeiten, "dauer_s": round(len(sprache) / SR, 2)}


def _tempo(x: np.ndarray, f: float) -> np.ndarray:
    tmp_in, tmp_out = Path("/tmp/_nx_t_in.wav"), Path("/tmp/_nx_t_out.wav")
    _write(tmp_in, x)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(tmp_in), "-filter:a", f"atempo={f}", str(tmp_out)], check=True)
    y, _ = _read(tmp_out)
    return y
