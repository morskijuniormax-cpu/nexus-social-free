"""Ein Video von Thema bis geprüfter MP4. Jede Stufe wird mit echter Dauer protokolliert (job.json).

Stufen: thema → recherche → skript → stimme → szenen → untertitel → audio → render → qualitaet → fertig/abgelehnt
Automatische Korrekturen:
- Sprechdauer < 61 s → Skript einmal mit mehr Wörtern neu schreiben und neu vertonen.
- QC-Fehler beim Render (z. B. Lautheit) → einmal neu rendern.
Ein Video, das die QC nicht besteht, landet in abgelehnt/ und gilt nie als fertig.
"""
from __future__ import annotations

import json
import random
import re
import shutil
import time
from pathlib import Path

from . import config
from .config import DATA, MIN_SEK


class Status:
    def __init__(self, job_dir: Path, job: dict):
        self.dir, self.job = job_dir, job
        self.job.setdefault("stufen", {})
        self.job.setdefault("fortschritt", {})
        self._save()

    def _save(self):
        tmp = self.dir / "job.json.tmp"
        tmp.write_text(json.dumps(self.job, ensure_ascii=False, indent=1))
        tmp.replace(self.dir / "job.json")

    def stufe(self, name):
        self.job["stufe"] = name
        self.job["stufen"][name] = {"start": time.time()}
        self._save()

    def ende(self, name, **info):
        st = self.job["stufen"][name]
        st["dauer_s"] = round(time.time() - st["start"], 1)
        st.update(info)
        self._save()

    def prozent(self, name, wert):
        self.job["fortschritt"][name] = round(100 * wert)
        self._save()


# ---------- Themenwahl ohne Wiederholung ----------

def _historie() -> dict:
    p = DATA / "historie.json"
    return json.loads(p.read_text()) if p.exists() else {"themen": [], "letzte_kategorien": []}


def historie_eintragen(thema: str, kategorie: str):
    h = _historie()
    h["themen"].append(thema.lower())
    h["letzte_kategorien"] = (h["letzte_kategorien"] + [kategorie])[-3:]
    (DATA / "historie.json").write_text(json.dumps(h, ensure_ascii=False, indent=1))


def thema_waehlen(reserviert: set[str] | None = None, seed: int | None = None) -> tuple[str, str]:
    h = _historie()
    belegt = set(h["themen"]) | {r.lower() for r in (reserviert or set())}
    for q in (DATA / "warteschlange").glob("*.json"):
        belegt.add(json.loads(q.read_text()).get("thema", "").lower())
    rnd = random.Random(seed)
    kats = config.themen()["kategorien"]
    reihenfolge = sorted(kats, key=lambda k: (k in h["letzte_kategorien"], rnd.random()))
    for k in reihenfolge:
        frei = [t for t in kats[k] if t.lower() not in belegt]
        if frei:
            return rnd.choice(frei), k
    raise RuntimeError("Alle Themen der Liste sind verbraucht – bitte themen.json ergänzen")


def _storys() -> dict:
    return json.loads((config.PKG / "storys.json").read_text())


def story_waehlen(reserviert: set[str] | None = None, seed: int | None = None) -> tuple[str, str, list[str]]:
    """Nächste unbenutzte Story-Idee; Genre rotiert (nicht dasselbe Genre wie zuletzt)."""
    h = _historie()
    belegt = set(h["themen"]) | {r.lower() for r in (reserviert or set())}
    rnd = random.Random(seed)
    kats = _storys()["kategorien"]
    for k in sorted(kats, key=lambda k: (k in h["letzte_kategorien"], rnd.random())):
        frei = [x for x in kats[k] if x["idee"].lower() not in belegt]
        if frei:
            x = rnd.choice(frei)
            return x["idee"], k, x["besetzung"]
    raise RuntimeError("Alle Story-Ideen sind verbraucht – bitte storys.json ergänzen oder eigene Idee vorgeben")


def besetzung_fuer(idee: str, seed: int | None = None) -> list[str]:
    """Eigene Vorgabe: genannte Figuren übernehmen, sonst 2–3 passende Figuren wählen."""
    from .stimmbank import figuren
    figs = figuren()["figuren"]
    haupt = [r for r, f in figs.items() if f.get("hauptfigur")]   # Hauptfigur (Nex) spielt in jeder Geschichte mit
    for x in (k for ks in _storys()["kategorien"].values() for k in ks):
        if x["idee"].lower() == idee.lower():
            return haupt + [r for r in x["besetzung"] if r not in haupt][:2]
    genannt = [r for r, f in figs.items() if re.search(rf"\b{f['name']}\b", idee, re.I) and r not in haupt]
    rnd = random.Random(seed if seed is not None else idee)
    rest = [r for r in figs if r not in genannt and r not in haupt]
    rnd.shuffle(rest)
    n = 3 if len(idee) > 90 else 2
    return haupt + (genannt + rest)[:max(n - len(haupt), len(genannt), 1)]


def kategorie_von(thema: str) -> str:
    for k, ts in config.themen()["kategorien"].items():
        if thema.lower() in (t.lower() for t in ts):
            return k
    return "Allgemeinwissen"


def _slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")).strip("-")[:40]


# ---------- Produktion (in Phasen; lokal nacheinander, in der Cloud auf mehrere Runner verteilt) ----------

def job_anlegen(thema: str | None = None, kategorie: str | None = None, modus: str = "story",
                besetzung: list[str] | None = None, drehbuch: str | None = None) -> Path:
    """modus "story": eigene Kurzgeschichte mit festen Figuren (Standard). modus "wissen": Wissensvideo (bisheriger Weg)."""
    config.ensure_dirs()
    db = json.loads(Path(drehbuch).read_text()) if drehbuch else None
    if db:   # fertiges Drehbuch aus der Werkstatt
        thema, kategorie, besetzung = db["idee"], db.get("kategorie", "Story"), db.get("besetzung")
    if modus == "story":
        if not thema:
            thema, kategorie, besetzung = story_waehlen()
        besetzung = besetzung or besetzung_fuer(thema)
        kategorie = kategorie or next((k for k, xs in _storys()["kategorien"].items()
                                       if any(x["idee"].lower() == thema.lower() for x in xs)), "Eigene Idee")
    else:
        if not thema:
            thema, kategorie = thema_waehlen()
        kategorie = kategorie or kategorie_von(thema)
    jid = time.strftime("%Y%m%d-%H%M%S") + "-" + _slug(" ".join(thema.split()[:6]))
    jd = DATA / "jobs" / jid
    jd.mkdir(parents=True)
    Status(jd, {"id": jid, "thema": thema, "kategorie": kategorie, "modus": modus, "besetzung": besetzung,
                "start": time.time(), "zustand": "läuft", "drehbuch_id": db.get("id") if db else None})
    if db:
        (jd / "skript.json").write_text(json.dumps(db, ensure_ascii=False, indent=1))
    return jd


def _status(jd: Path) -> Status:
    return Status(jd, json.loads((jd / "job.json").read_text()))


def phase_skript(jd: Path, mehr_woerter: int = 0) -> dict:
    from .recherche import recherche
    from .skript import schreibe, schreibe_story
    st = _status(jd)
    j = st.job
    if j.get("drehbuch_id") and (jd / "skript.json").exists():   # Drehbuch kommt fertig aus der Werkstatt
        st.stufe("skript")
        sk = json.loads((jd / "skript.json").read_text())
        st.ende("skript", woerter=sk.get("woerter"), quelle="werkstatt", drehbuch_id=j["drehbuch_id"],
                werkstatt=sk.get("werkstatt"), pruef_fehler=sk.get("pruef_fehler"))
        return sk
    if j.get("modus", "wissen") == "story":
        st.stufe("skript")
        sk = schreibe_story(j["thema"], j["kategorie"], j.get("besetzung") or besetzung_fuer(j["thema"]))
        (jd / "skript.json").write_text(json.dumps(sk, ensure_ascii=False, indent=1))
        st.ende("skript", woerter=sk["woerter"], versuche=sk["versuch"], pruef_fehler=sk["pruef_fehler"],
                llm_s=sk["dauer_s"], llm_aufrufe=sk["llm_aufrufe"])
        return sk
    if not (jd / "recherche.json").exists():
        st.stufe("recherche")
        rech = recherche(j["thema"], max_zeichen=3500)  # kürzerer Prompt → schnelleres lokales LLM
        (jd / "recherche.json").write_text(json.dumps(rech, ensure_ascii=False))
        st.ende("recherche", artikel=rech["artikel"], url=rech["url"])
    rech = json.loads((jd / "recherche.json").read_text())
    st.stufe("skript")
    sk = schreibe(j["thema"], j["kategorie"], rech, mehr_woerter=mehr_woerter)
    (jd / "skript.json").write_text(json.dumps(sk, ensure_ascii=False, indent=1))
    st.ende("skript", woerter=sk["woerter"], versuche=sk["versuch"], pruef_fehler=sk["pruef_fehler"])
    return sk


def teil_grenzen(saetze, sprecher, emotionen, von: int) -> list[tuple[int, int]]:
    """Aufteilung der Sätze auf `von` Stimm-Runner – nur an Beitragsgrenzen (ein Sprecherbeitrag wird nie geteilt),
    möglichst gleich viele Wörter je Runner."""
    from .stimme import beitraege
    ids = beitraege(saetze, sprecher, emotionen)
    starts = [i for i in range(len(saetze)) if i == 0 or ids[i] != ids[i - 1]] + [len(saetze)]
    w = [0]
    for s in saetze:
        w.append(w[-1] + len(s.split()))
    grenzen, k = [0], 0
    for t in range(1, von):
        ziel = w[-1] * t / von
        c = min(starts, key=lambda i: abs(w[i] - ziel))
        grenzen.append(max(grenzen[-1], c))
    grenzen.append(len(saetze))
    return [(grenzen[t], grenzen[t + 1]) for t in range(von)]


def phase_stimme_teil(jd: Path, teil: int, von: int, stimme_obj=None) -> dict:
    """Vertont den Anteil `teil` (0..von-1) der Sätze → stimme_teil_<teil>.npz. Feste Seeds je Satz."""
    import numpy as np
    from .stimme import Stimme
    sk = json.loads((jd / "skript.json").read_text())
    n = len(sk["saetze"])
    sprecher = sk.get("sprecher") or ["erzaehler"] * n
    emotionen = sk.get("emotionen") or ["neutral"] * n
    a, b = teil_grenzen(sk["saetze"], sprecher, emotionen, von)[teil]
    t0 = time.time()
    s = stimme_obj or Stimme()
    res, neu = (s.saetze_erzeugen(sk["saetze"][a:b], seed_offset=a, sprecher=sprecher[a:b], emotionen=emotionen[a:b])
                if b > a else ([], []))
    np.savez(jd / f"stimme_teil_{teil}.npz", *res)
    info = {"teil": teil, "von": von, "saetze": [a, b], "neu_generiert": neu, "audio_s": round(sum(len(x) for x in res) / 44100, 1),
            "synth_s": round(time.time() - t0, 1), "modell_laden_s": getattr(s, "load_s", 0), "stimme": s.cfg.get("name"),
            "referenzen": getattr(s, "quellen", {})}
    (jd / f"stimme_teil_{teil}.json").write_text(json.dumps(info, ensure_ascii=False))
    return info


def phase_welt_teil(jd: Path, teil: int, von: int) -> dict:
    """3D-Bild: die diesem Runner zugeteilten Dialogzeilen als Clips rendern (läuft parallel zur Stimme)."""
    from nexus.welt.zeilen import rendern
    return rendern(jd, teil, von)


def bild_fehlend(jd: Path, n: int) -> list[int]:
    """Zeilen, deren 3D-Clip fehlt oder leer ist."""
    return [i for i in range(n) if not (jd / "welt" / f"zeile_{i:03d}.mp4").exists()
            or (jd / "welt" / f"zeile_{i:03d}.mp4").stat().st_size < 1000]


def phase_fertig(jd: Path, stopp=None) -> dict:
    """Stimme zusammensetzen → Szenen → Untertitel → Audio → Render → QC → fertig/ oder abgelehnt/."""
    import numpy as np
    from .qualitaet import pruefe
    from .schnitt import audio_mischen, render, welt_shots
    from .stimme import zusammensetzen
    from .untertitel import baue

    def check():
        if stopp and stopp():
            raise InterruptedError("gestoppt")

    st = _status(jd)
    j = st.job
    sk = json.loads((jd / "skript.json").read_text())
    teile = sorted(jd.glob("stimme_teil_*.json"), key=lambda p: int(p.stem.rsplit("_", 1)[1]))
    infos = [json.loads(p.read_text()) for p in teile]
    res = []
    for p in teile:
        z = np.load(p.with_suffix(".npz"))
        res += [z[f"arr_{k}"] for k in range(len(z.files))]
    referenzen = {}
    for i in infos:
        referenzen.update(i.get("referenzen") or {})
    if len(res) != len(sk["saetze"]):
        raise RuntimeError(f"Stimme unvollständig: {len(res)} von {len(sk['saetze'])} Sätzen")
    sp = zusammensetzen(sk["saetze"], res, jd, sk.get("sprecher"), sk.get("emotionen"))
    for z, o in zip(sp["saetze"], sk.get("orte") or []):
        z["ort"] = o
    sp["stimme"] = infos[0].get("stimme") if infos else None
    sp["neu_generiert"] = sum((i["neu_generiert"] for i in infos), [])
    sp["referenzen"] = referenzen
    (jd / "sprache.json").write_text(json.dumps(sp, ensure_ascii=False, indent=1))
    if sp["dauer_s"] + 0.8 < MIN_SEK:
        raise RuntimeError(f"Sprechtext zu kurz ({sp['dauer_s']} s < {MIN_SEK} s) – Video wird nicht exportiert")
    dauer = round(round((sp["dauer_s"] + 0.8) * 30) / 30, 3)
    check()
    st.stufe("szenen")
    bildquelle, clips = "welt", jd / "welt"
    # Kein stiller Ersatz mehr (Lauf 7: fehlender Bildteil → fremde Bibliotheksclips → fälschlich „fertig“).
    # Fehlt auch nur ein Zeilenclip, wird das Video NICHT exportiert und der Job endet als Fehler.
    if not (jd / "welt_plan.json").exists():
        raise RuntimeError("Bild unvollständig: kein 3D-Bild-Plan (alle Bild-Runner ausgefallen) – Video wird nicht exportiert")
    fehlend = bild_fehlend(jd, len(sp["saetze"]))
    if fehlend:
        raise RuntimeError(f"Bild unvollständig: {len(fehlend)} von {len(sp['saetze'])} Zeilenclips fehlen "
                           f"(Zeilen {', '.join(map(str, fehlend[:12]))}) – Video wird nicht exportiert")
    shots = welt_shots(sp["saetze"], dauer, clips, json.loads((jd / "welt_plan.json").read_text()))
    if shots is None:
        raise RuntimeError("Bild unvollständig: 3D-Bild-Plan passt nicht zum Sprechtext – Video wird nicht exportiert")
    (jd / "szenen.json").write_text(json.dumps(shots, ensure_ascii=False, indent=1))
    st.ende("szenen", einstellungen=len(shots), bildquelle=bildquelle,
            verlaengert=sum(1 for s in shots if s.get("loop")) if bildquelle == "welt" else None)
    st.stufe("untertitel")
    ass_text, n = baue(sp["saetze"], sk.get("titel", j["thema"]), sk.get("schluesselwoerter", []))
    ass = jd / "untertitel.ass"
    ass.write_text(ass_text)
    st.ende("untertitel", einblendungen=n)
    st.stufe("audio")
    mix = jd / "mix.wav"
    audio_mischen(jd / "sprache.wav", dauer, mix)
    st.ende("audio")
    check()
    video = jd / "video.mp4"
    for versuch in range(2):
        st.stufe("render")
        r = render(shots, clips, mix, ass, video, dauer, fortschritt=lambda f: st.prozent("render", f))
        st.ende("render", **r)
        st.stufe("qualitaet")
        qc = pruefe(video, sp, ass, shots, clips)
        (jd / "qualitaet.json").write_text(json.dumps(qc, ensure_ascii=False, indent=1))
        st.ende("qualitaet", bestanden=qc["bestanden"], versuch=versuch + 1)
        if qc["bestanden"]:
            break
    ziel = DATA / ("fertig" if qc["bestanden"] else "abgelehnt")
    ziel.mkdir(parents=True, exist_ok=True)
    name = f"{j['id']}.mp4"
    shutil.copy2(video, ziel / name)
    meta = {"thema": j["thema"], "kategorie": j["kategorie"], "titel": sk.get("titel"), "titel_varianten": sk.get("titel_varianten"),
            "beschreibung": sk.get("beschreibung"), "hashtags": sk.get("hashtags"), "quelle": sk.get("quelle"),
            "dauer_s": qc.get("dauer_s"), "stimme": sp.get("stimme"), "qc_bestanden": qc["bestanden"],
            "musik": "selbst synthetisiert (nexus3d.sound), lizenzfrei",
            "bild": ("eigene 3D-Welt (nexus.welt): Blockfiguren und Schauplätze vollständig im Code erzeugt, keine fremden Assets"
                     if bildquelle == "welt" else "Fallback: eigene Renderings aus CC0-Assets (KayKit, Cat Pilot) – siehe Branch nexus-clips/lizenzen")}
    (ziel / f"{j['id']}.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1))
    if qc["bestanden"]:
        historie_eintragen(j["thema"], j["kategorie"])
    st.job.update(zustand="fertig" if qc["bestanden"] else "abgelehnt", datei=str(ziel / name),
                  gesamt_s=round(time.time() - j["start"], 1), dauer_video_s=qc.get("dauer_s"))
    st.job.pop("stufe", None)
    st._save()
    return st.job


def _fehler(jd: Path, e: BaseException) -> dict:
    st = _status(jd)
    if isinstance(e, InterruptedError):
        st.job.update(zustand="gestoppt")
    else:
        st.job.update(zustand="fehler", fehler=f"{type(e).__name__}: {e}"[:800])
    st.job["gesamt_s"] = round(time.time() - st.job["start"], 1)
    st._save()
    return st.job


def produziere(thema: str | None = None, kategorie: str | None = None, stimme_obj=None, stopp=None) -> dict:
    """Komplettes Video auf EINEM Rechner (lokal / UI). stimme_obj: bereits geladene Stimme."""
    jd = job_anlegen(thema, kategorie)
    try:
        phase_skript(jd)
        if stopp and stopp():
            raise InterruptedError("gestoppt")
        st = _status(jd)
        st.stufe("stimme")
        info = phase_stimme_teil(jd, 0, 1, stimme_obj)
        st = _status(jd)
        st.ende("stimme", audio_s=info["audio_s"], neu_generiert=len(info["neu_generiert"]))
        phase_welt_teil(jd, 0, 1)
        return phase_fertig(jd, stopp)
    except BaseException as e:  # noqa: BLE001 – protokollieren, Video gilt nicht als fertig
        if isinstance(e, KeyboardInterrupt):
            raise
        return _fehler(jd, e)
