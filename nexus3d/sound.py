"""Musik und Soundeffekte – vollständig selbst synthetisiert (numpy), daher lizenzfrei.

Mischung: Dialog (Vordergrund) + Effekte + Musik mit automatischem Ducking unter Sprache.
"""
from __future__ import annotations

import math
import wave
from pathlib import Path

import numpy as np

SR = 44100


def _env(n, a=0.005, r=0.2):
    t = np.arange(n) / SR
    e = np.minimum(1.0, t / max(a, 1e-4)) * np.exp(-t / max(r, 1e-4))
    return e


def _note(freq, dur, kind="pluck", vol=0.3):
    n = int(SR * dur)
    t = np.arange(n) / SR
    if kind == "pluck":       # Marimba/Pizzicato
        w = np.sin(2 * np.pi * freq * t) + 0.35 * np.sin(2 * np.pi * freq * 4 * t) * np.exp(-t * 18)
        return vol * w * _env(n, 0.002, 0.18)
    if kind == "bass":
        w = np.sin(2 * np.pi * freq * t) + 0.2 * np.sin(2 * np.pi * freq * 2 * t)
        return vol * w * _env(n, 0.004, 0.28)
    if kind == "pad":
        w = sum(np.sin(2 * np.pi * freq * m * t + m) / (m * 1.5) for m in (1, 2, 3))
        e = np.minimum(1, t / 0.4) * np.minimum(1, (dur - t) / 0.4).clip(0, 1)
        return vol * w * e
    raise ValueError(kind)


def _midi(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def music(duration: float, mood: str = "playful") -> np.ndarray:
    """Kurze, fröhliche Comedy-Schleife (C–Am–F–G) bzw. ruhige Lounge-Variante."""
    bpm = 112 if mood == "playful" else 84
    beat = 60 / bpm
    n = int(SR * duration) + SR
    out = np.zeros(n)
    chords = [(48, [60, 64, 67]), (45, [57, 60, 64]), (41, [53, 57, 60]), (43, [55, 59, 62])]
    melody = [72, 76, 79, 76, 74, 72, 74, 76, 69, 72, 76, 72, 71, 74, 79, 74]
    t, i = 0.0, 0
    while t < duration:
        root, tri = chords[(i // 4) % 4]
        pos = int(t * SR)
        if mood == "playful":
            b = _note(_midi(root - 12 if i % 2 else root), beat * 0.9, "bass", 0.22)
            out[pos:pos + len(b)] += b[: n - pos]
            if i % 2 == 0:
                m = _note(_midi(melody[(i // 2) % len(melody)]), beat * 1.2, "pluck", 0.12)
                out[pos:pos + len(m)] += m[: n - pos]
            if i % 4 == 2:
                for k, nn in enumerate(tri):
                    c = _note(_midi(nn + 12), beat * 0.5, "pluck", 0.05)
                    p2 = pos + int(k * 0.03 * SR)
                    out[p2:p2 + len(c)] += c[: n - p2]
        else:
            if i % 4 == 0:
                for nn in tri:
                    c = _note(_midi(nn), beat * 4, "pad", 0.05)
                    out[pos:pos + len(c)] += c[: n - pos]
                b = _note(_midi(root - 12), beat * 2, "bass", 0.15)
                out[pos:pos + len(b)] += b[: n - pos]
            if i % 2 == 1:
                m = _note(_midi(melody[(i * 3) % len(melody)] - 12), beat, "pluck", 0.06)
                out[pos:pos + len(m)] += m[: n - pos]
        t += beat
        i += 1
    return out[: int(SR * duration)]


# ------------------------------------------------------------------ Effekte
def sfx(name: str, dur: float = 1.0) -> np.ndarray:
    rng = np.random.default_rng(sum(map(ord, name)))
    if name == "boing":
        n = int(SR * 0.7)
        t = np.arange(n) / SR
        f = 180 + 420 * np.exp(-t * 6) + 25 * np.sin(2 * np.pi * 18 * t)
        ph = 2 * np.pi * np.cumsum(f) / SR
        return 0.5 * np.sin(ph) * np.exp(-t * 4)
    if name == "whoosh":
        n = int(SR * 0.6)
        t = np.arange(n) / SR
        noise = rng.standard_normal(n)
        k = np.exp(-((t - 0.3) / 0.13) ** 2)
        sm = np.convolve(noise, np.ones(30) / 30, mode="same")
        return 0.6 * (noise * 0.3 + sm * 2.5) * k
    if name == "rimshot":
        n = int(SR * 0.9)
        t = np.arange(n) / SR
        out = np.zeros(n)
        for off, amp in ((0.0, 0.5), (0.22, 0.5), (0.45, 0.9)):
            p = int(off * SR)
            m = n - p
            tt = t[:m]
            hit = amp * (0.6 * rng.standard_normal(m) * np.exp(-tt * 35) +
                         0.5 * np.sin(2 * np.pi * 190 * tt) * np.exp(-tt * 20))
            out[p:] += hit
        cym = 0.25 * rng.standard_normal(n) * np.exp(-np.maximum(0, t - 0.45) * 4) * (t > 0.45)
        return out + np.convolve(cym, [1, -1], mode="same")
    if name == "sad_trombone":
        out = []
        for freq, d in ((311, 0.35), (294, 0.35), (277, 0.35), (262, 1.0)):
            n = int(SR * d)
            t = np.arange(n) / SR
            vib = 1 + (0.02 * np.sin(2 * np.pi * 6 * t) if d > 0.5 else 0)
            ph = 2 * np.pi * np.cumsum(freq * vib) / SR
            w = sum(np.sin(ph * m) / m for m in range(1, 6))
            out.append(0.18 * w * np.minimum(1, t / 0.03) * np.minimum(1, (d - t) / 0.08).clip(0, 1))
        return np.concatenate(out)
    if name == "record_scratch":
        n = int(SR * 0.55)
        t = np.arange(n) / SR
        f = 900 * np.abs(np.sin(2 * np.pi * 3.2 * t)) + 120
        ph = 2 * np.pi * np.cumsum(f) / SR
        return 0.35 * (np.sign(np.sin(ph)) * 0.5 + rng.standard_normal(n) * 0.4) * np.exp(-t * 2.5)
    if name in ("footsteps", "laugh_run"):
        n = int(SR * dur)
        out = np.zeros(n)
        step = 0.32 if name == "footsteps" else 0.18
        t0 = 0.05
        while t0 < dur - 0.1:
            p = int(t0 * SR)
            m = int(SR * 0.08)
            tt = np.arange(m) / SR
            thump = 0.35 * np.sin(2 * np.pi * 95 * tt) * np.exp(-tt * 60) + 0.08 * rng.standard_normal(m) * np.exp(-tt * 90)
            out[p:p + m] += thump[: n - p]
            t0 += step
        return out
    if name == "pop":
        n = int(SR * 0.15)
        t = np.arange(n) / SR
        return 0.4 * np.sin(2 * np.pi * (500 + 1500 * t) * t) * np.exp(-t * 40)
    raise ValueError(f"Unbekannter Effekt {name}")


def _write(path: Path, data: np.ndarray):
    data = np.clip(data, -1, 1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((data * 32000).astype(np.int16).tobytes())


def mix(total_s: float, dialogue: list[dict], effects: list[dict], music_parts: list[dict], out: Path):
    """dialogue: [{wav, t}], effects: [{name, t, dur}], music_parts: [{mood, t0, t1}]"""
    from .voice import read_wav
    n = int(SR * total_s)
    voice = np.zeros(n)
    for d in dialogue:
        data, sr = read_wav(Path(d["wav"]))
        if sr != SR:
            raise ValueError("Dialog muss 44,1 kHz haben")
        p = int(d["t"] * SR)
        voice[p:p + len(data)] += data[: max(0, n - p)]
    fx = np.zeros(n)
    for e in effects:
        s = sfx(e["name"], e.get("dur", 1.0)) * e.get("gain", 1.0)
        p = int(e["t"] * SR)
        if p < n:
            fx[p:p + len(s)] += s[: n - p]
    mus = np.zeros(n)
    for m in music_parts:
        p0, p1 = int(m["t0"] * SR), int(m["t1"] * SR)
        seg = music((p1 - p0) / SR + 0.01, m["mood"])[: p1 - p0]
        fade = np.minimum(1, np.minimum(np.arange(len(seg)), np.arange(len(seg))[::-1]) / (0.25 * SR))
        mus[p0:p0 + len(seg)] += seg * fade
    # Ducking: Musik −9 dB unter Sprache
    win = int(0.05 * SR)
    level = np.convolve(np.abs(voice), np.ones(win) / win, mode="same")
    duck = np.where(level > 0.01, 0.35, 1.0)
    duck = np.convolve(duck, np.ones(int(0.25 * SR)) / int(0.25 * SR), mode="same")
    master = voice * 1.0 + fx * 0.55 + mus * 0.45 * duck
    peak = np.max(np.abs(master)) or 1.0
    master = master / peak * 0.89
    _write(out, master)
    return {"peak_before_norm": round(float(peak), 3)}
