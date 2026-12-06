"""Sounddesign ohne Fremdmaterial: Geräusche und Hintergrundmusik werden synthetisch erzeugt (numpy),
dann mit der Sprache gemischt (Musik geduckt, Zielwerte aus der Referenzmessung).

Gemessen in den Referenzen: Musik 15–17 dB unter der Sprache, breit im Stereobild, Sprache mittig,
leichtes melodisches Bett (Zupf-/Glockenklänge), viele kurze Geräusche, Lautheit −14 bis −16 LUFS.
Später können CC0-Geräusche (Kenney, Sonniss) die synthetischen ersetzen; die Schnittstelle bleibt gleich.

Aufruf: python3 -m nexus3d.bibliothek.klang --plan plan.json --sprache ton.wav --out mix.wav
"""
import argparse
import json
import math
import subprocess
import wave

import numpy as np

SR = 44100
RNG = np.random.default_rng(7)


def _t(d):
    return np.arange(int(SR * d)) / SR


def _huelle(n, a=0.005, r=0.1):
    t = np.arange(n) / SR
    return np.minimum(1, t / max(a, 1e-4)) * np.exp(-t / max(r, 1e-4))


def _rauschen(n):
    return RNG.standard_normal(n)


def _bandpass_sweep(x, f0, f1):
    """Einfacher wandernder Resonanzfilter (Zustandsvariablen-Filter)."""
    out = np.zeros_like(x)
    lp = bp = 0.0
    q = 0.35
    for i, v in enumerate(x):
        f = f0 + (f1 - f0) * i / len(x)
        g = 2 * math.sin(math.pi * min(f, SR / 6) / SR)
        hp = v - lp - q * bp
        bp += g * hp
        lp += g * bp
        out[i] = bp
    return out


# ---------------------------------------------------------------- Geräusche

def whoosh(d=0.35):
    x = _bandpass_sweep(_rauschen(int(SR * d)), 300, 3500)
    n = len(x)
    env = np.sin(np.linspace(0, math.pi, n)) ** 2
    return 0.6 * x * env / (np.abs(x).max() + 1e-9)


def pop(d=0.09):
    t = _t(d)
    f = 900 * np.exp(-t * 30) + 300
    return 0.8 * np.sin(2 * np.pi * np.cumsum(f) / SR) * _huelle(len(t), 0.001, 0.025)


def boing(d=0.45):
    t = _t(d)
    f = 220 + 140 * np.sin(2 * np.pi * 9 * t) * np.exp(-t * 6)
    return 0.6 * np.sin(2 * np.pi * np.cumsum(f) / SR) * _huelle(len(t), 0.002, 0.18)


def aufprall(d=0.4):
    t = _t(d)
    tief = np.sin(2 * np.pi * np.cumsum(90 * np.exp(-t * 8) + 45) / SR) * _huelle(len(t), 0.001, 0.12)
    klick = _rauschen(len(t)) * _huelle(len(t), 0.0005, 0.012)
    return 0.9 * (tief + 0.4 * klick)


def schock_stich(d=0.5):
    t = _t(d)
    x = sum(np.sin(2 * np.pi * f * t) for f in (740, 1047, 1480)) / 3
    return 0.5 * x * _huelle(len(t), 0.002, 0.2)


def ui_piep(d=0.18):
    t = _t(d)
    x = np.where(t < 0.08, np.sin(2 * np.pi * 1320 * t), np.sin(2 * np.pi * 1760 * t))
    return 0.35 * x * _huelle(len(t), 0.002, 0.08)


def schritte(d=0.6, n=2):
    out = np.zeros(int(SR * d))
    for k in range(n):
        s = int(k * SR * d / n)
        x = aufprall(0.12) * 0.35
        out[s:s + len(x)] += x[:len(out) - s]
    return out


def konfetti(d=0.6):
    out = np.zeros(int(SR * d))
    for _ in range(25):
        x = pop(0.03)
        s = RNG.integers(0, len(out) - len(x))
        out[s:s + len(x)] += x * RNG.uniform(0.1, 0.3)
    return out


def menge_jubel(d=1.2):
    x = _bandpass_sweep(_rauschen(int(SR * d)), 900, 1300)
    t = _t(d)
    mod = 0.7 + 0.3 * np.sin(2 * np.pi * 5.3 * t + RNG.uniform(0, 6))
    return 0.5 * x * mod * np.minimum(1, t / 0.15) * np.minimum(1, (d - t) / 0.4) / (np.abs(x).max() + 1e-9)


def glocke_schule_us(d=1.3):
    """Amerikanische Schulklingel: elektrische Klöppelglocke (~20 Schläge/s auf einer Metallschale), kein Gong."""
    t = _t(d)
    teil = sum(a * np.sin(2 * np.pi * f * t) for f, a in ((2100, 1.0), (3350, 0.55), (5200, 0.3)))
    kloeppel = 0.55 + 0.45 * (np.sin(2 * np.pi * 20 * t) > 0)
    return 0.3 * teil / 1.85 * kloeppel * np.minimum(1, t / 0.01) * np.minimum(1, (d - t) / 0.15)


GERAEUSCHE = {"whoosh": whoosh, "pop": pop, "boing": boing, "aufprall": aufprall, "schock_stich": schock_stich,
              "ui_piep": ui_piep, "schritte": schritte, "konfetti": konfetti, "menge_jubel": menge_jubel,
              "menge_lachen": menge_jubel, "tuer": aufprall, "rumpeln": aufprall, "glocke_schule": glocke_schule_us,
              "glocke_schule_us": glocke_schule_us}


# ---------------------------------------------------------------- Musik

def _zupf(f, d, hell=0.5):
    """Karplus-Strong-Zupfton (marimba-/pizzicatoartig)."""
    n = int(SR * d)
    p = max(2, int(SR / f))
    buf = RNG.uniform(-1, 1, p)
    out = np.zeros(n)
    for i in range(n):
        out[i] = buf[i % p]
        buf[i % p] = (1 - hell * 0.5) * 0.5 * (buf[i % p] + buf[(i + 1) % p]) + hell * 0.25 * buf[i % p]
    return out * np.exp(-np.arange(n) / SR * 3.5)


def _glocke(f, d):
    t = _t(d)
    return (np.sin(2 * np.pi * f * t) + 0.3 * np.sin(2 * np.pi * f * 2.76 * t)) * np.exp(-t * 4)


AKKORDE = {"verspielt": [(60, 64, 67), (67, 71, 74), (69, 72, 76), (65, 69, 72)],   # C G Am F
           "spannung": [(57, 60, 64), (57, 60, 65), (55, 59, 62), (56, 59, 64)],
           "triumph": [(60, 64, 67), (65, 69, 72), (67, 71, 74), (60, 64, 67)],
           "traurig": [(57, 60, 64), (53, 57, 60), (48, 52, 55), (55, 59, 62)],
           "winter": [(62, 66, 69), (67, 71, 74), (64, 67, 71), (69, 73, 76)]}   # D G Em A – festive, playful
TEMPO = {"verspielt": 118, "spannung": 92, "triumph": 120, "traurig": 76, "winter": 112}


def _hz(m):
    return 440 * 2 ** ((m - 69) / 12)


def _schelle(d):
    """Sleigh-bell-like burst: bright band-limited noise with fast decay and a few metallic partials."""
    t = _t(d)
    rng = np.random.default_rng(int(d * 1000))
    rausch = rng.standard_normal(len(t))
    rausch = np.diff(np.r_[0, rausch])          # crude high-pass
    teil = sum(np.sin(2 * np.pi * f * t) for f in (5200, 6900, 8300)) / 3
    return (0.6 * rausch / 3 + 0.4 * teil) * np.exp(-t / (d * 0.35))


def musik(stil, dauer):
    """Stereo-Musikbett (n, 2) für die angegebene Dauer, vierteltaktiges Zupfmuster + Bass + Glocke."""
    bpm = TEMPO.get(stil, 118)
    akk = AKKORDE.get(stil, AKKORDE["verspielt"])
    achtel = 60 / bpm / 2
    n = int(SR * dauer)
    L = np.zeros(n + SR)
    R = np.zeros(n + SR)
    muster = [0, 2, 1, 2, 0, 2, 1, 2]
    takt = 0
    t = 0.0
    while t < dauer:
        ch = akk[takt % len(akk)]
        for i, stufe in enumerate(muster):
            s = int((t + i * achtel) * SR)
            if s >= n:
                break
            ton = _zupf(_hz(ch[stufe] + 12), achtel * 2, 0.6) * 0.25
            pan = 0.12 + 0.76 * (i % 2)
            L[s:s + len(ton)] += ton * (1 - pan)
            R[s:s + len(ton)] += ton * pan
            if i % 4 == 0:
                b = _zupf(_hz(ch[0] - 12), achtel * 3, 0.2) * 0.35
                L[s:s + len(b)] += b
                R[s:s + len(b)] += b
        if takt % 2 == 1:
            s = int((t + 6 * achtel) * SR)
            g = _glocke(_hz(ch[2] + 24), 0.6) * 0.06
            L[s:s + len(g)] -= 0.5 * g[:max(0, len(L) - s)]
            R[s:s + len(g)] += g[:max(0, len(R) - s)]
        if stil == "winter":   # sleigh-bell shaker on every quarter (filtered noise bursts, original synthesis)
            for q in range(4):
                s = int((t + q * 2 * achtel) * SR)
                if s >= n:
                    break
                L[s:s + 1] += 0
                jb = _schelle(0.09 if q % 2 else 0.14) * (0.05 if q % 2 else 0.07)
                L[s:s + len(jb)] += jb[:max(0, len(L) - s)] * 0.8
                R[s:s + len(jb)] += jb[:max(0, len(R) - s)]
        t += 8 * achtel
        takt += 1
    d = int(SR * 0.012)  # Breite: rechter Kanal leicht verzögert (Haas-Effekt), Sprache bleibt mittig
    R = np.r_[np.zeros(d), R[:-d]]
    x = np.stack([L[:n], R[:n]], axis=1)
    return x / (np.abs(x).max() + 1e-9) * 0.8


# ---------------------------------------------------------------- Mischung

def lese_wav(pfad):
    with wave.open(pfad, "rb") as w:
        sr, ch, n = w.getframerate(), w.getnchannels(), w.getnframes()
        a = np.frombuffer(w.readframes(n), dtype=np.int16).astype(np.float64) / 32768
    a = a.reshape(-1, ch).mean(axis=1)
    if sr != SR:
        a = np.interp(np.arange(int(len(a) * SR / sr)) * sr / SR, np.arange(len(a)), a)
    return a


def schreibe_wav(pfad, x):
    x = np.clip(x, -1, 1)
    if x.ndim == 1:
        x = np.stack([x, x], axis=1)
    with wave.open(pfad, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((x * 32767).astype(np.int16).tobytes())


def _rms_db(x):
    return 20 * math.log10(math.sqrt(float((x ** 2).mean())) + 1e-12)


def mischen(sprache, plan, katalog_ton, musik_unter_db=16.0):
    """Sprache (mono) + Musikbett (geduckt) + Geräusche nach Plan -> Stereo-Mix."""
    n = len(sprache)
    dauer = n / SR
    bett = musik(plan.get("musikbett", "verspielt"), dauer)
    # Ducking: Hüllkurve der Sprache, Musik bei Sprache auf Zielabstand, in Pausen 6 dB lauter
    hop = int(SR * 0.02)
    env = np.sqrt(np.convolve(sprache ** 2, np.ones(hop) / hop, "same"))
    spricht = env > (env.max() * 0.03)
    glatt = np.convolve(spricht.astype(float), np.ones(int(SR * 0.25)) / int(SR * 0.25), "same")
    sprach_db = _rms_db(sprache[spricht]) if spricht.any() else -20
    bett_db = _rms_db(bett)
    grund = 10 ** ((sprach_db - musik_unter_db - bett_db) / 20)
    gain = grund * (1 + (10 ** (6 / 20) - 1) * (1 - glatt))
    if spricht.any():  # nachregeln: Abstand genau während der Sprache treffen
        ist = sprach_db - _rms_db((bett * gain[:, None])[spricht])
        gain *= 10 ** ((ist - musik_unter_db) / 20)
    mix = bett * gain[:, None]
    mix += np.stack([sprache, sprache], axis=1)
    pegel = {k: v.get("pegel_db", -20) for k, v in katalog_ton["geraeusche"].items()}
    gesetzt = 0
    for g in plan.get("geraeusche", []):
        fn = GERAEUSCHE.get(g["geraeusch"])
        if not fn:
            continue
        x = fn()
        s = int(max(0, g["t"]) * SR)
        if s >= n:
            continue
        x = x[:n - s] * 10 ** ((pegel.get(g["geraeusch"], -20) - _rms_db(x) - 6 + (sprach_db + 20)) / 20)
        pan = 0.5 + 0.25 * math.sin(s)
        mix[s:s + len(x), 0] += x * (1.2 - pan)
        mix[s:s + len(x), 1] += x * (0.2 + pan)
        gesetzt += 1
    mix /= max(1.0, np.abs(mix).max() / 0.95)
    musik_abstand = sprach_db - _rms_db((bett * gain[:, None])[spricht]) if spricht.any() else None
    return mix, {"geraeusche": gesetzt, "musik_unter_sprache_db": round(musik_abstand, 1) if musik_abstand else None,
                 "musikbett": plan.get("musikbett", "verspielt")}


def lautheit(ein, aus, ziel_lufs=-14.5):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", ein, "-af", f"loudnorm=I={ziel_lufs}:TP=-1.0:LRA=11",
                    "-ar", str(SR), aus], check=True)


def main():
    import os
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--sprache", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    hier = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(hier, "katalog", "ton.json"), encoding="utf-8") as f:
        kt = json.load(f)
    with open(a.plan, encoding="utf-8") as f:
        plan = json.load(f)
    mix, info = mischen(lese_wav(a.sprache), plan, kt, kt["musik"]["pegel_unter_sprache_db"])
    roh = a.out + ".roh.wav"
    schreibe_wav(roh, mix)
    lautheit(roh, a.out, kt["mischung"]["ziel_lufs"])
    os.remove(roh)
    print(json.dumps(info, ensure_ascii=False))


if __name__ == "__main__":
    main()
