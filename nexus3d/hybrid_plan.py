"""NEXUS Hybrid: Schnittplan aus einem fertigen Drehbuch (Zeilen mit Zeiten, Sprecher, Ort, Emotion).

Erzeugt plan.json mit
- zeilen:   Sätze mit t0/t1/Sprecher/Emotion/Ort
- env:      Lautstärke-Hüllkurve der Tonspur (30 Werte/s, je Satz normiert) für die Mundbewegung
- shots:    Kameraeinstellungen mit Zeitbereich, Kamerabewegung (Zoom/Schwenk) und benötigten Figurenbildern
- platten:  benötigte Hintergründe (Welt + Einstellung)
- Verteilung der Shots auf N parallele Runner

Bildraten: Ausgabe 30 Bilder/s. Figuren werden mit 15 Bildern/s gerendert (jedes Figurenbild steht 2 Ausgabebilder
lang), Kamerabewegungen laufen mit vollen 30 Bildern/s, weil sie im Schnitt aus Hintergrund + Figurenebene
berechnet werden.

Aufruf: python3 hybrid_plan.py --sprache sprache.json --skript skript.json --audio ton.wav --dauer 117.6
        --jobs 16 --out plan.json [--probe]
"""
import argparse, json, math, wave
import numpy as np

FPS_OUT = 30
FPS_FIG = 15
CANVAS = (1350, 2400)
OVERSCAN = 1.25


def huellkurve(wav_pfad, dauer, zeilen):
    with wave.open(wav_pfad, "rb") as w:
        sr = w.getframerate(); n = w.getnframes(); ch = w.getnchannels()
        a = np.frombuffer(w.readframes(n), dtype=np.int16).astype(np.float32)
    if ch > 1:
        a = a.reshape(-1, ch).mean(axis=1)
    hop = sr // FPS_OUT
    nfr = int(math.ceil(dauer * FPS_OUT))
    env = np.zeros(nfr, dtype=np.float32)
    win = np.hanning(hop * 2).astype(np.float32)
    freqs = np.fft.rfftfreq(hop * 2, 1 / sr)
    band = (freqs > 250) & (freqs < 3500)
    for i in range(nfr):
        s = i * hop
        seg = a[s:s + hop * 2]
        if len(seg) < hop * 2:
            seg = np.pad(seg, (0, hop * 2 - len(seg)))
        sp = np.abs(np.fft.rfft(seg * win))
        env[i] = math.sqrt(float((sp[band] ** 2).mean()) + 1e-9)
    out = np.zeros_like(env)
    for z in zeilen:
        i0, i1 = int(z["t0"] * FPS_OUT), int(z["t1"] * FPS_OUT) + 1
        if z["sprecher"] == "erzaehler" or i1 <= i0:
            continue
        seg = env[i0:i1]
        ref = np.percentile(seg, 90) + 1e-6
        lo = np.percentile(seg, 20)
        v = np.clip((seg - lo) / (ref - lo + 1e-6), 0, 1)
        # Silben deutlicher: leichte Kompression + Gate
        v = np.where(v < 0.12, 0, v) ** 0.8
        out[i0:i1] = v
    # Attack/Release glätten
    sm = np.zeros_like(out)
    prev = 0.0
    for i, v in enumerate(out):
        k = 0.65 if v > prev else 0.35
        prev = prev + (v - prev) * k
        sm[i] = prev
    return [round(float(x), 3) for x in sm]


def bewegung(art, dauer, rnd):
    """Kamerabewegung im Schnitt: zoom (1 = Nenn-Einstellung) und Verschiebung (Anteil der Reserve, -1..1)."""
    if art == "push":
        return {"art": art, "z0": 1.0, "z1": 1.08 + 0.02 * rnd, "x0": 0, "x1": 0, "y0": 0, "y1": -0.1}
    if art == "pull":
        return {"art": art, "z0": 1.12, "z1": 1.0, "x0": 0, "x1": 0, "y0": -0.1, "y1": 0}
    if art == "pan_l":
        return {"art": art, "z0": 1.06, "z1": 1.06, "x0": 0.55, "x1": -0.35, "y0": 0, "y1": 0}
    if art == "pan_r":
        return {"art": art, "z0": 1.06, "z1": 1.06, "x0": -0.55, "x1": 0.35, "y0": 0, "y1": 0}
    if art == "punch":
        return {"art": art, "z0": 1.0, "z1": 1.2, "x0": 0, "x1": 0, "y0": 0, "y1": -0.15, "dauer_zoom": 0.35}
    if art == "drift":
        return {"art": art, "z0": 1.03, "z1": 1.06, "x0": -0.15, "x1": 0.15, "y0": 0, "y1": 0}
    return {"art": "statisch", "z0": 1.0, "z1": 1.0, "x0": 0, "x1": 0, "y0": 0, "y1": 0}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sprache"); ap.add_argument("--skript"); ap.add_argument("--audio")
    ap.add_argument("--dauer", type=float); ap.add_argument("--jobs", type=int, default=16)
    ap.add_argument("--out", default="plan.json"); ap.add_argument("--probe", action="store_true")
    a = ap.parse_args()
    sp = json.load(open(a.sprache, encoding="utf-8"))
    sk = json.load(open(a.skript, encoding="utf-8"))
    cast = list(sk.get("besetzung") or [])
    if "nex" in cast:
        cast.remove("nex")
    # Reihenfolge im Halbkreis: Nex nahe der Mitte
    cast = cast[:1] + ["nex"] + cast[1:]
    zeilen = []
    for i, s in enumerate(sp["saetze"]):
        zeilen.append({"i": i, "t0": float(s["t0"]), "t1": float(s["t1"]), "sprecher": s["sprecher"],
                       "emotion": s.get("emotion", "neutral"), "ort": s.get("ort", "schulhof"), "text": s["text"]})
    dauer = a.dauer
    env = huellkurve(a.audio, dauer, zeilen)

    # ---- Requisit: Handy wandert laut Drehbuch (Robin hat es, ab "Schaut mal hier" Mia)
    requisit = {"handy": []}
    if any("Handy" in z["text"] for z in zeilen):
        erster = next((z["sprecher"] for z in zeilen if "Handy" in z["text"] and z["sprecher"] in cast), cast[0])
        requisit["handy"].append({"t": 0.0, "wer": erster})
        for z in zeilen:
            if z["sprecher"] in cast and ("Schaut mal hier" in z["text"] or "zeig mal" in z["text"].lower()) and z["sprecher"] != erster:
                requisit["handy"].append({"t": z["t0"], "wer": z["sprecher"]})

    # ---- Shots
    shots = []
    starts = []
    rnd_i = 0
    letzter = {}

    def neu(t0, welt, setup, art):
        nonlocal rnd_i
        rnd_i += 1
        shots.append({"t0": round(t0, 3), "welt": welt, "setup": setup, "bew": bewegung(art, 0, (rnd_i * 37 % 10) / 10)})

    arten = ["push", "drift", "pan_l", "push", "pull", "pan_r"]
    for idx, z in enumerate(zeilen):
        t0 = 0.0 if idx == 0 else max(z["t0"] - 0.12, shots[-1]["t0"] + 0.8)
        welt = z["ort"]
        neue_welt = idx == 0 or zeilen[idx - 1]["ort"] != welt
        sp_ = z["sprecher"]
        d = z["t1"] - z["t0"]
        art = arten[idx % len(arten)]
        if neue_welt:
            neu(t0, welt, "totale", "push")
            if sp_ in cast and d > 2.5:
                neu(t0 + min(2.2, d * 0.45), welt, f"halbnah_{sp_}", "push")
            continue
        if sp_ == "erzaehler":
            if idx >= len(zeilen) - 2:
                neu(t0, welt, f"halbnah_nex" if idx == len(zeilen) - 1 else "gruppe", "pull" if idx == len(zeilen) - 2 else "push")
            else:
                neu(t0, welt, "untersicht", "drift")
            continue
        emph = z["emotion"] in ("wuetend", "provokant") or "Wartet" in z["text"]
        # Zweier, wenn der Sprecher jemanden direkt anspricht und ein Paar existiert
        adr = next((k for k in cast if k != sp_ and k.title() in z["text"]), None)
        paar = None
        for p_ in zip(cast, cast[1:]):
            if sp_ in p_ and (adr in p_ if adr else False):
                paar = p_
        if "Wartet" in z["text"]:
            neu(t0, welt, "untersicht", "punch")
        elif paar and idx % 3 == 0:
            neu(t0, welt, f"zweier_{paar[0]}_{paar[1]}", "drift")
        elif idx % 5 == 4:
            neu(t0, welt, "gruppe", art)
        else:
            neu(t0, welt, f"halbnah_{sp_}", "punch" if emph else art)
        # lange Sätze: Reaktion des Angesprochenen / Zweier
        if d > 4.6:
            tz = z["t0"] + d * 0.58
            if adr:
                neu(tz, welt, f"halbnah_{adr}", "push")
            else:
                pp = [p_ for p_ in zip(cast, cast[1:]) if sp_ in p_]
                neu(tz, welt, f"zweier_{pp[0][0]}_{pp[0][1]}" if pp else "gruppe", "drift")
    for i, s in enumerate(shots):
        s["id"] = i
        s["t1"] = shots[i + 1]["t0"] if i + 1 < len(shots) else dauer
        s["f0"], s["f1"] = int(round(s["t0"] * FPS_OUT)), int(round(s["t1"] * FPS_OUT))
    # ---- Render-Teile: lange Shots werden in Stücke von höchstens TEIL Figurenbildern geteilt (gleiche Kamera,
    #      gleiche Bewegung), damit sich die Arbeit gleichmäßig auf die Runner verteilt
    TEIL = 40
    teile = []
    for s in shots:
        f = s["f0"]
        while f < s["f1"]:
            f_end = min(s["f1"], f + TEIL * 2)
            if s["f1"] - f_end < 12:          # kein winziger Rest
                f_end = s["f1"]
            teile.append({"shot": s["id"], "welt": s["welt"], "setup": s["setup"], "f0": f, "f1": f_end,
                          "figurbilder": sorted({x // 2 for x in range(f, f_end)})})
            f = f_end
    if a.probe:
        keep = []
        for w in sorted({t["welt"] for t in teile}):
            keep += [t for t in teile if t["welt"] == w][1:3]
        teile = keep
        for t in teile:
            t["f1"] = t["f0"] + 16
            t["figurbilder"] = sorted({x // 2 for x in range(t["f0"], t["f1"])})
    for i, t in enumerate(teile):
        t["id"] = i
    # ---- Verteilung: Runner je Welt anteilig nach Bildzahl, dann gierig (größte Teile zuerst)
    welten = sorted({t["welt"] for t in teile})
    gesamt = sum(len(t["figurbilder"]) for t in teile)
    jobs = max(1, min(a.jobs, len(teile)))
    G0 = {"totale": 0.3, "untersicht": 0.45, "gruppe": 0.55}
    def last_von(t):
        return len(t["figurbilder"]) * G0.get(t["setup"].split("_")[0], 1.0)
    gesamt_a = sum(last_von(t) for t in teile)
    zuteilung = {}
    rest = jobs
    for wi, w in enumerate(welten):
        n_w = sum(last_von(t) for t in teile if t["welt"] == w)
        k = rest - (len(welten) - wi - 1) if wi == len(welten) - 1 else max(1, min(rest - (len(welten) - wi - 1), round(jobs * n_w / max(1, gesamt_a))))
        zuteilung[w] = k; rest -= k
    jid = 0
    for w in welten:
        ids = list(range(jid, jid + zuteilung[w])); jid += zuteilung[w]
        last = {j: 0 for j in ids}
        # Aufwand je Einstellung (gemessen in Lauf 3: Halbnah/Zweier ≈ 2× Gruppe, Totale ≈ 0,3×)
        GEWICHT = {"totale": 0.3, "untersicht": 0.45, "gruppe": 0.55}
        def aufwand(t):
            return len(t["figurbilder"]) * GEWICHT.get(t["setup"].split("_")[0], 1.0) + 4
        for t in sorted([t for t in teile if t["welt"] == w], key=lambda t: -aufwand(t)):
            j = min(last, key=last.get)
            t["job"] = j; last[j] += aufwand(t)
    jobs_eff = jid
    platten = sorted({(t["welt"], t["setup"]) for t in teile})
    plan = {"besetzung": cast, "zeilen": zeilen, "env": env, "requisit": requisit, "shots": shots, "teile": teile,
            "platten": [{"welt": w, "setup": s} for w, s in platten], "jobs": jobs_eff,
            "fps_out": FPS_OUT, "fps_figur": FPS_FIG, "canvas": list(CANVAS), "overscan": OVERSCAN, "dauer": dauer, "probe": bool(a.probe),
            "statistik": {"ausgabebilder": int(round(dauer * FPS_OUT)), "figurbilder": gesamt, "shots": len(shots), "teile": len(teile),
                          "platten": len(platten), "jobs": jobs_eff}}
    json.dump(plan, open(a.out, "w"), ensure_ascii=False)
    print(json.dumps(plan["statistik"], ensure_ascii=False))
    for s in shots:
        print(f"{s['id']:3d} {s['t0']:7.2f}-{s['t1']:7.2f} {s['welt']:14s} {s['setup']:22s} {s['bew']['art']:8s}")
    last = {}
    for t in teile:
        last[t["job"]] = last.get(t["job"], 0) + len(t["figurbilder"])
    print("Figurenbilder je Runner:", dict(sorted(last.items())))

if __name__ == "__main__":
    main()
