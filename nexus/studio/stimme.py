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

from .config import ROOT, SATZ_PAUSE, WECHSEL_PAUSE, stimme
from .stimmbank import norm_emotion
from .stimmbank import referenz as referenz_bank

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
        if shutil.which("ffmpeg"):
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(tmp), "-ac", "1", "-ar", "24000", str(ref)], check=True)
        else:  # Runner ohne ffmpeg: MP3 direkt mit libsndfile (soundfile) dekodieren
            import soundfile as sf
            x, sr = sf.read(str(tmp), dtype="float32", always_2d=True)
            _write(ref, x.mean(axis=1), sr)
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
        self.prompts = {}
        self.quellen = {}
        self.load_s = 0.0
        if self.engine == "qwen3-tts":
            self._load_qwen()
        elif self.engine == "test":
            if not shutil.which("espeak-ng"):
                raise RuntimeError("Test-Stimme braucht espeak-ng")
        else:
            raise RuntimeError(f"Unbekannte Stimm-Engine: {self.engine}")

    def rolle_cfg(self, rolle: str) -> dict:
        r = self.cfg.get("rollen", {}).get(rolle)
        if r is None:
            if rolle != "erzaehler" and not referenz_bank(ROOT, rolle, "neutral"):
                raise RuntimeError(f"Unbekannte Sprecherrolle ohne Stimmbank-Eintrag: {rolle}")
            return self.cfg
        return r

    def _prompt(self, rolle: str, emotion: str = "neutral"):
        """Clone-Prompt je (Rolle, Emotion), einmal pro Prozess berechnet. Quelle: Stimmbank (Branch nexus-stimme,
        stimme/bank/) – sonst die feste Referenz der Rolle aus stimme.json (Erzähler immer daraus)."""
        key = (rolle, emotion)
        if key not in self.prompts:
            ref = None if rolle == "erzaehler" else referenz_bank(ROOT, rolle, emotion)
            if ref:
                pfad, text, e = ref
                self.quellen[f"{rolle}/{emotion}"] = f"bank:{e['rolle']}_{e['emotion']}@{e['commit'][:7]}"
            else:
                r = self.rolle_cfg(rolle)
                pfad, text = referenz_holen(r), r["referenz_text"]
                self.quellen[f"{rolle}/{emotion}"] = "fest:" + r.get("referenz_quelle", {}).get("datei", "?")
            self.prompts[key] = self.model.create_voice_clone_prompt(ref_audio=str(pfad), ref_text=text)
        return self.prompts[key]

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
            self._prompt("erzaehler")
        self.load_s = round(time.time() - t, 1)

    def _gen(self, texts: list[str], seed: int, rolle: str = "erzaehler", emotion: str = "neutral"):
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
                                                      voice_clone_prompt=self._prompt(rolle, emotion) * len(texts), **gen_kw)
        else:
            wavs, sr = self.model.generate_custom_voice(text=texts, language=[c["sprache"]] * len(texts),
                                                       speaker=[c["sprecher"]] * len(texts),
                                                       instruct=[c.get("anweisung", "")] * len(texts), **gen_kw)
        return [(np.asarray(w, dtype=np.float32), sr) for w in wavs]

    def saetze_erzeugen(self, saetze: list[str], seed_offset: int = 0, fortschritt=None,
                        sprecher: list[str] | None = None, emotionen: list[str] | None = None) -> tuple[list[np.ndarray], list[int]]:
        """Erzeugt die Sprache je SPRECHERBEITRAG (aufeinanderfolgende Sätze derselben Figur in derselben Stimmung)
        in EINEM Durchgang → natürliche Satzmelodie und Übergänge statt aneinandergeklebter Einzelsätze.
        Danach wird der Beitrag an den leisesten Stellen nahe den Satzgrenzen wieder in Sätze geteilt
        (für Untertitel und Schnitt). Seed je Beitrag = seed + globaler Index des ersten Satzes."""
        seed0 = int(self.cfg.get("seed", 1)) + seed_offset
        batch = int(self.cfg.get("batch", 8))
        rms = self.cfg.get("rms_db", -20.0)
        n = len(saetze)
        sprecher = sprecher or ["erzaehler"] * n
        emotionen = [norm_emotion(e) for e in (emotionen or ["neutral"] * n)]
        ids = beitraege(saetze, sprecher, emotionen)
        gruppen = {}
        for i, t in enumerate(ids):
            gruppen.setdefault(t, []).append(i)
        beitr = [gruppen[t] for t in sorted(gruppen)]
        audio = [None] * len(beitr)
        fertig = 0
        for key in dict.fromkeys((sprecher[g[0]], emotionen[g[0]]) for g in beitr):
            sel = [k for k, g in enumerate(beitr) if (sprecher[g[0]], emotionen[g[0]]) == key]
            for j in range(0, len(sel), batch):
                teil = sel[j:j + batch]
                texte = [" ".join(saetze[i] for i in beitr[k]) for k in teil]
                for k, (x, sr) in zip(teil, self._gen(texte, seed0 + beitr[teil[0]][0], *key)):
                    audio[k] = nachbearbeiten(x, sr, rms)
                fertig += sum(len(beitr[k]) for k in teil)
                if fortschritt:
                    fortschritt(fertig, n)
        neu = []
        for k, g in enumerate(beitr):
            text = " ".join(saetze[i] for i in g)
            for versuch in range(2):
                if _plausibel(text, audio[k]):
                    break
                y, sr = self._gen([text], seed0 + 1000 * (versuch + 1) + g[0], sprecher[g[0]], emotionen[g[0]])[0]
                audio[k] = nachbearbeiten(y, sr, rms)
                neu.append(seed_offset + g[0])
        tempo = float(self.cfg.get("tempo", 1.0))
        if tempo != 1.0:
            audio = [_tempo(x, tempo) for x in audio]
        res = [None] * n
        for k, g in enumerate(beitr):
            for i, x in zip(g, teilen(audio[k], [saetze[i] for i in g])):
                res[i] = x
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
    kurz = len(s.split()) <= 2          # Ausrufe wie "Was?!" dürfen sehr kurz sein
    return (0.2 if kurz else 0.45) * e <= len(x) / SR <= 2.4 * e


def beitraege(saetze: list[str], sprecher: list[str], emotionen: list[str] | None = None, max_woerter: int = 48) -> list[int]:
    """Beitrags-Nummer je Satz: gleiche Figur + gleiche Stimmung hintereinander = ein Beitrag (höchstens ~48 Wörter,
    damit das Modell stabil bleibt). Deterministisch → Stimme, Aufteilung und Zusammensetzen sind sich einig."""
    emotionen = [norm_emotion(e) for e in (emotionen or ["neutral"] * len(saetze))]
    ids, t, w = [], -1, 0
    for i, s in enumerate(saetze):
        n = len(s.split())
        if i == 0 or sprecher[i] != sprecher[i - 1] or emotionen[i] != emotionen[i - 1] or w + n > max_woerter:
            t, w = t + 1, 0
        ids.append(t)
        w += n
    return ids


def teilen(x: np.ndarray, texte: list[str]) -> list[np.ndarray]:
    """Beitrag an den leisesten Stellen nahe den (nach Zeichenanteil geschätzten) Satzgrenzen teilen."""
    if len(texte) == 1:
        return [x]
    win = int(0.025 * SR)
    env = np.convolve(np.abs(x), np.ones(win) / win, mode="same")
    anteile = np.cumsum([len(t) + 2 for t in texte])[:-1] / sum(len(t) + 2 for t in texte)
    grenzen, start = [], int(0.3 * SR)
    for a in anteile:
        ziel = int(a * len(x))
        lo, hi = max(start, ziel - int(0.6 * SR)), min(len(x) - int(0.3 * SR), ziel + int(0.6 * SR))
        if hi <= lo:
            g = ziel
        else:   # Mitte der leisesten Stelle (nicht deren Anfang), damit beide Sätze etwas Atem behalten
            seg = env[lo:hi]
            leise = np.where(seg <= seg.min() + 0.15 * (np.median(seg) - seg.min()))[0]
            lauf = np.split(leise, np.where(np.diff(leise) > 1)[0] + 1)
            best = max(lauf, key=len)
            g = lo + int(best[len(best) // 2])
        grenzen.append(g)
        start = g + int(0.3 * SR)
    teile, a = [], 0
    for g in grenzen + [len(x)]:
        teile.append(x[a:g])
        a = g
    return teile


def zusammensetzen(saetze: list[str], res: list[np.ndarray], out: Path, sprecher: list[str] | None = None,
                   emotionen: list[str] | None = None) -> dict:
    """Sätze zu sprache.wav. Innerhalb eines Beitrags keine Zusatzpause (die natürliche Pause steckt schon im Audio),
    kurze Pause bei Stimmungswechsel derselben Figur, etwas längere bei Sprecherwechsel."""
    teile, zeiten, t = [np.zeros(int(0.15 * SR), dtype=np.float32)], [], 0.15
    sprecher = sprecher or ["erzaehler"] * len(saetze)
    ids = beitraege(saetze, sprecher, emotionen)
    # Plausibilität je Sprecherbeitrag (Einheit der Erzeugung): Gesamttext vs. Gesamtdauer
    btext, blen = {}, {}
    for i, b in enumerate(ids):
        btext[b] = (btext.get(b, "") + " " + saetze[i]).strip()
        blen[b] = blen.get(b, 0) + len(res[i])
    bok = {b: _plausibel(btext[b], np.zeros(blen[b], np.float32)) for b in btext}
    for i, (s, x, r) in enumerate(zip(saetze, res, sprecher)):
        zeiten.append({"text": s, "sprecher": r, "emotion": norm_emotion((emotionen or [None] * len(saetze))[i]),
                       "beitrag": ids[i], "t0": round(t, 3), "t1": round(t + len(x) / SR, 3),
                       "ok": bok[ids[i]]})
        if i + 1 >= len(saetze):
            p = 0.0
        elif ids[i + 1] == ids[i]:
            p = 0.0
        elif sprecher[i + 1] != r:
            p = WECHSEL_PAUSE
        else:
            p = SATZ_PAUSE
        teile += [x, np.zeros(int(p * SR), dtype=np.float32)]
        t += len(x) / SR + p
    sprache = np.concatenate(teile)
    _write(out / "sprache.wav", sprache)
    return {"saetze": zeiten, "dauer_s": round(len(sprache) / SR, 2)}


def _tempo(x: np.ndarray, f: float) -> np.ndarray:
    tmp_in, tmp_out = Path("/tmp/_nx_t_in.wav"), Path("/tmp/_nx_t_out.wav")
    _write(tmp_in, x)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(tmp_in), "-filter:a", f"atempo={f}", str(tmp_out)], check=True)
    y, _ = _read(tmp_out)
    return y
