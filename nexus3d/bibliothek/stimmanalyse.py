"""Stimm-Messung für den Abgleich mit der Referenz (nur numpy/scipy).

Misst Klangfarbe (Formanten F1/F2, spektraler Schwerpunkt), Stimmlage (Grundfrequenz und Spanne),
Tempo (Silben pro Sekunde, Pausen), Betonung (Anteil hoher Tonhöhenspitzen) und Dynamik.
Dieselbe Messung lief auf den Referenzvideos; die Zielwerte stehen in katalog/stimmen.json.
"""
import json
import math
import sys

import numpy as np
import scipy.io.wavfile as W
import scipy.signal as S

SR = 16000


def lade(pfad):
    sr, y = W.read(pfad)
    y = y.astype(np.float64)
    if y.dtype.kind != "f" or np.abs(y).max() > 2:
        y = y / 32768.0
    if y.ndim > 1:
        y = y.mean(axis=1)
    if sr != SR:
        g = math.gcd(sr, SR)
        y = S.resample_poly(y, SR // g, sr // g)
    return y


def _lpc(x, ordnung):
    r = np.correlate(x, x, "full")[len(x) - 1:len(x) + ordnung]
    a = np.zeros(ordnung + 1)
    a[0] = 1.0
    e = r[0] + 1e-12
    for i in range(1, ordnung + 1):
        k = -(r[i] + np.dot(a[1:i], r[i - 1:0:-1])) / e
        a[1:i + 1] = a[1:i + 1] + k * np.r_[a[i - 1:0:-1], 1]
        e *= 1 - k * k
    return a


def messen(y):
    """Gibt ein dict mit allen Stimmwerten zurück. y: Mono-Signal mit 16 kHz."""
    y = y / (np.abs(y).max() + 1e-9) * 0.9
    fl, hp = int(0.03 * SR), int(0.01 * SR)
    b, a = S.butter(4, [70, 900], btype="band", fs=SR)
    yb = S.filtfilt(b, a, y)
    pre = np.r_[y[0], y[1:] - 0.97 * y[:-1]]
    f1, f2, cen, f0, pegel = [], [], [], [], []
    fq = np.fft.rfftfreq(fl, 1 / SR)
    for i in range(0, len(y) - fl, hp):
        s = y[i:i + fl]
        r = math.sqrt(float((s ** 2).mean()))
        pegel.append(r)
        if r < 0.03:
            continue
        sb = yb[i:i + fl]
        c = np.correlate(sb, sb, "full")[fl - 1:]
        c /= c[0] + 1e-9
        lo, hi = int(SR / 450), int(SR / 70)
        k = lo + int(np.argmax(c[lo:hi]))
        if c[k] < 0.6:
            continue
        f0.append(SR / k)
        seg = pre[i:i + fl] * np.hamming(fl)
        wurzeln = np.roots(_lpc(seg, 14))
        wurzeln = wurzeln[np.imag(wurzeln) > 0]
        formanten = sorted(f for f, bw in zip(np.angle(wurzeln) * SR / (2 * np.pi),
                                               [-SR / np.pi * math.log(abs(w) + 1e-12) for w in wurzeln])
                           if 200 < f < 4000 and bw < 400)
        if len(formanten) >= 2:
            f1.append(formanten[0])
            f2.append(formanten[1])
        sp = np.abs(np.fft.rfft(s * np.hanning(fl)))
        cen.append(float((sp * fq).sum() / (sp.sum() + 1e-9)))
    pegel_db = 20 * np.log10(np.array(pegel) + 1e-9)
    aktiv = pegel_db > (pegel_db.max() - 40)
    hulle = np.convolve(10 ** (pegel_db / 20), np.ones(5) / 5, "same")
    spitzen, _ = S.find_peaks(hulle, distance=8, prominence=0.01)
    sprech_s = max(0.1, aktiv.sum() / 100)
    # Pausen: zusammenhängende stille Stücke >= 80 ms innerhalb der Sprache
    pausen, lauf = [], 0
    for a_ in aktiv:
        if not a_:
            lauf += 1
        else:
            if lauf >= 8:
                pausen.append(lauf / 100)
            lauf = 0
    f0 = np.array(f0) if f0 else np.array([0.0])
    akt = pegel_db[aktiv]
    return {
        "f0_median": round(float(np.median(f0)), 1),
        "f0_spanne_halbtoene": round(float(12 * math.log2(max(1e-6, np.percentile(f0, 90)) / max(1e-6, np.percentile(f0, 10)))), 1),
        "F1_median": round(float(np.median(f1)) if f1 else 0.0),
        "F2_median": round(float(np.median(f2)) if f2 else 0.0),
        "schwerpunkt_hz": round(float(np.median(cen)) if cen else 0.0),
        "silben_pro_s": round(float(len(spitzen) / sprech_s), 2),
        "pause_median_s": round(float(np.median(pausen)), 2) if pausen else 0.0,
        "pause_max_s": round(float(max(pausen)), 2) if pausen else 0.0,
        "betonung_anteil": round(float((f0 > np.median(f0) * 1.35).mean()), 3),
        "dynamik_db": round(float(np.percentile(akt, 90) - np.percentile(akt, 10)), 1) if len(akt) else 0.0,
        "dauer_s": round(len(y) / SR, 2),
    }


# Toleranz je Merkmal: so viel Abweichung zählt als "1 Einheit" Abstand
TOLERANZ = {"f0_median": ("halbtoene", 2.0), "f0_spanne_halbtoene": ("absolut", 2.5), "F1_median": ("log", 0.10),
            "F2_median": ("log", 0.08), "schwerpunkt_hz": ("log", 0.12), "silben_pro_s": ("log", 0.08),
            "pause_median_s": ("absolut", 0.05), "betonung_anteil": ("absolut", 0.05), "dynamik_db": ("absolut", 3.0)}
GEWICHT = {"f0_median": 1.5, "schwerpunkt_hz": 1.5, "F1_median": 1.0, "F2_median": 1.0, "silben_pro_s": 1.3,
           "f0_spanne_halbtoene": 1.0, "pause_median_s": 0.7, "betonung_anteil": 0.7, "dynamik_db": 0.6}


def abstand(messung, ziel):
    """Gewichteter Abstand (0 = identisch). Je Merkmal auch die Einzelabweichung in Toleranz-Einheiten."""
    teile, summe, gw = {}, 0.0, 0.0
    for k, (art, tol) in TOLERANZ.items():
        if k not in ziel or k not in messung or not messung[k] or not ziel[k]:
            continue
        m, z = float(messung[k]), float(ziel[k])
        if art == "halbtoene":
            d = 12 * math.log2(m / z) / tol
        elif art == "log":
            d = math.log(m / z) / tol
        else:
            d = (m - z) / tol
        teile[k] = round(d, 2)
        summe += GEWICHT[k] * d * d
        gw += GEWICHT[k]
    return round(math.sqrt(summe / max(gw, 1e-9)), 3), teile


if __name__ == "__main__":
    print(json.dumps(messen(lade(sys.argv[1])), indent=1))
