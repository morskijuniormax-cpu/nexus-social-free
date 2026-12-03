"""Drehbuch-Werkstatt: schreibt Story-Drehbücher VOR der Produktion – mit einem größeren lokalen Modell
(Qwen3-14B, Apache 2.0, llama.cpp) in drei Schritten:

  1. Handlung planen (Hook, Konflikt, Eskalation, Wendung, Enthüllung, Ende)
  2. Dialog schreiben (Format wie der Story-Modus, Figuren aus figuren.json)
  3. Lektorat: Logik, Grammatik, Figurenstimmen, Slang, Regeln prüfen und korrigiert neu ausgeben

Ergebnis: fertige skript.json-Dateien in einer Warteschlange (Branch nexus-drehbuch). Die Produktion nimmt das nächste
unbenutzte Drehbuch und braucht dann gar kein Sprachmodell mehr → schneller und besser. Ist die Warteschlange leer
oder wird eine eigene Idee vorgegeben, schreibt die Produktion wie bisher selbst (Qwen3-4B).
"""
from __future__ import annotations

import hashlib
import json
import time

from .skript import (STORY_AUFGABE, STORY_ERWEITERN, STORY_ORTE, WOERTER_STORY, _cast_text, _chat, _cta_aufraeumen_story, entdoppeln, orte_auffuellen, wiederholungen,
                     parse_story, pruefe_story)
from .stimmbank import figuren

SYSTEM = ("/no_think Du bist Head-Autor eines erfolgreichen deutschen TikTok-Kanals für animierte Kurzgeschichten mit festen "
          "Figuren. Du schreibst eigene, originelle Geschichten mit starkem Hook, klarem Spannungsbogen und überraschender "
          "Wendung, in natürlicher, moderner Jugendsprache und korrektem Deutsch. Alle Figuren sind 16 bis 18 Jahre alt. "
          "Nichts Sexuelles, keine Küsse oder Romantik-Details, keine Gewaltbeschreibung, keine jüngeren Kinder, keine "
          "echten Personen oder Marken.")

PLAN = """Idee: {idee}
Genre: {kategorie}
Figuren: {namen}

Plane eine Kurzgeschichte für ein 75-Sekunden-Video. Antworte nur in diesem Format:
HOOK: <erste Zeile, höchstens 12 Wörter, schockierend oder rätselhaft, macht sofort neugierig>
KONFLIKT: <worum geht es, wer will was>
ESKALATION: <wie es schlimmer wird>
WENDUNG: <überraschende Wendung, die man nicht kommen sieht, aber logisch ist>
ENTHUELLUNG: <was wirklich passiert ist>
ENDE: <starke Pointe oder Cliffhanger>
STIMMUNG: <drama|lustig|emotional|spannung>
ORTE: <zwei aus: {orte}>"""

LEKTORAT = """Du bist jetzt ein strenger Lektor. Prüfe das Drehbuch oben Zeile für Zeile:
- Logik: Jede Zeile reagiert sinnvoll auf die vorige, keine Widersprüche, die Handlung ist ohne Vorwissen verständlich.
- Sprache: korrektes Deutsch (Umgangssprache ja, Grammatikfehler nein), keine gestelzten Sätze.
- Figuren: jede klingt wie in ihrer Beschreibung, Slang sparsam und natürlich.
- Spannung: Hook in Zeile 1, Eskalation, Wendung, starkes Ende. Streiche Füllsätze und Wiederholungen.
- Regeln: alle Figuren 16 bis 18, nichts Sexuelles, keine Küsse, keine jüngeren Kinder, keine echten Personen/Marken.
- Länge: {wmin} bis {wmax} Wörter.
Gib das VOLLSTÄNDIGE, korrigierte Drehbuch im exakt gleichen Format aus (TITEL, STIMMUNG, ORT, Zeilen, STICHWORTE,
BESCHREIBUNG, HASHTAGS). Keine Kommentare."""


def schreibe_drehbuch(idee: str, kategorie: str, besetzung: list[str], modell: str = "") -> dict:
    figs = figuren()["figuren"]
    besetzung = [r for r in besetzung if r in figs] or ["jonas", "mia"]
    wmin, wmax = WOERTER_STORY
    t0 = time.time()
    zeiten = {}
    sys = {"role": "system", "content": SYSTEM}
    t = time.time()
    plan = _chat([sys, {"role": "user", "content": PLAN.format(idee=idee, kategorie=kategorie, orte=", ".join(STORY_ORTE),
                                                               namen=", ".join(figs[r]["name"] for r in besetzung))}],
                 max_tokens=500, temperature=0.9, json_modus=False, timeout=1800)
    zeiten["plan_s"] = round(time.time() - t, 1)
    aufgabe = STORY_AUFGABE.format(idee=idee, kategorie=kategorie, cast=_cast_text(besetzung, figs), orte=", ".join(STORY_ORTE),
                                   wmin=wmin + 15, wmax=wmax, zusatz="Halte dich an diesen Handlungsplan:\n" + plan.strip())
    msgs = [sys, {"role": "user", "content": aufgabe}]
    t = time.time()
    entwurf = _chat(msgs, max_tokens=1500, temperature=0.85, json_modus=False, timeout=2400)
    zeiten["dialog_s"] = round(time.time() - t, 1)
    t = time.time()
    final = _chat(msgs + [{"role": "assistant", "content": entwurf},
                          {"role": "user", "content": LEKTORAT.format(wmin=wmin + 10, wmax=wmax)}],
                  max_tokens=1600, temperature=0.4, json_modus=False, timeout=2400)
    zeiten["lektorat_s"] = round(time.time() - t, 1)
    d = parse_story(final, besetzung, figs)
    roh = parse_story(entwurf, besetzung, figs)
    if len(d["saetze"]) < 8 or wiederholungen(d) > wiederholungen(roh):   # Lektorat unbrauchbar → Entwurf nehmen
        d, zeiten["lektorat_verworfen"] = roh, True
    zeiten["wiederholungen_entfernt"] = wiederholungen(d)
    d = entdoppeln(d)
    w = sum(len(x.split()) for x in d["saetze"])
    if d["saetze"] and w < wmin:
        extra = parse_story(_chat(msgs + [{"role": "assistant", "content": final},
                                          {"role": "user", "content": STORY_ERWEITERN.format(w=w, n=max(4, round((wmin + 15 - w) / 8)))}],
                                  max_tokens=600, temperature=0.8, json_modus=False, timeout=1800), besetzung, figs)
        for k in ("saetze", "sprecher", "orte", "emotionen"):
            d[k] = d[k][:-1] + extra[k] + d[k][-1:]
        d["orte"] = orte_auffuellen(d["orte"])
        d = entdoppeln(d)
    d = _cta_aufraeumen_story(d)
    d.update(pruef_fehler=pruefe_story(d, besetzung, wmin), woerter=sum(len(s.split()) for s in d["saetze"]),
             modus="story", besetzung=besetzung, idee=idee, kategorie=kategorie, plan=plan.strip(), versuch=1,
             llm_aufrufe=3, dauer_s=round(time.time() - t0, 1), werkstatt={"modell": modell, **zeiten})
    d.setdefault("titel", idee[:60])
    d.setdefault("stimmung", "drama")
    d["id"] = hashlib.sha1(idee.lower().encode()).hexdigest()[:10]
    return d


def als_text(d: dict) -> str:
    """Lesbare Fassung für die Durchsicht durch den Nutzer (README im Branch nexus-drehbuch)."""
    figs = figuren()["figuren"]
    z = [f"## {d.get('titel')}", "", f"*Idee:* {d.get('idee')}  ", f"*Genre:* {d.get('kategorie')} · *Stimmung:* {d.get('stimmung')}"
         f" · *{d.get('woerter')} Wörter* · *Prüfung:* {'ok' if not d.get('pruef_fehler') else '; '.join(d['pruef_fehler'])}", ""]
    ort = None
    for s, r, o, e in zip(d["saetze"], d["sprecher"], orte_auffuellen(d["orte"]), d["emotionen"]):
        if o != ort:
            z.append(f"*— {o} —*")
            ort = o
        name = "Erzähler" if r == "erzaehler" else figs.get(r, {}).get("name", r)
        z.append(f"**{name}** ({e}): {s}  ")
    return "\n".join(z) + "\n"
