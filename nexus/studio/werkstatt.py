"""Drehbuch-Werkstatt: schreibt Story-Drehbücher VOR der Produktion – mit einem größeren lokalen Modell
(Qwen3-14B, Apache 2.0, llama.cpp) in drei Schritten:

  1. Handlung planen (Hook, Konflikt, Eskalation, Wendung, Enthüllung, Ende)
  2. Dialog schreiben (Format wie der Story-Modus, Figuren aus figuren.json)
  3. Lektorat: Logik, Grammatik, Figurenstimmen, Slang, Regeln prüfen und korrigiert neu ausgeben
  4. Unabhängige Bewertung (bewertung.py, fremdes Modell + Code-Regeln); knapp gescheiterte Drehbücher werden einmal
     anhand der Mängel überarbeitet und neu bewertet. Nur freigegebene Drehbücher kommen in die Warteschlange.

Ergebnis: fertige skript.json-Dateien in einer Warteschlange (Branch nexus-drehbuch). Die Produktion nimmt das nächste
unbenutzte Drehbuch und braucht dann gar kein Sprachmodell mehr → schneller und besser. Ist die Warteschlange leer
oder wird eine eigene Idee vorgegeben, schreibt die Produktion wie bisher selbst (Qwen3-4B).
"""
from __future__ import annotations

import hashlib
import json
import re
import time

from .skript import (STORY_AUFGABE, STORY_ERWEITERN, STORY_ORTE, WOERTER_STORY, _cast_text, _chat, _cta_aufraeumen_story, entdoppeln, orte_auffuellen, wiederholungen,
                     parse_story, pruefe_story)
from .stimmbank import figuren

SYSTEM = ("/no_think Du bist Head-Autor eines erfolgreichen deutschen TikTok-Kanals für animierte Kurzgeschichten mit festen "
          "Figuren. Du schreibst eigene, originelle Geschichten mit starkem Hook, klarem Spannungsbogen und überraschender "
          "Wendung, in natürlicher, moderner Jugendsprache und korrektem Deutsch. Alle Figuren sind 16 bis 18 Jahre alt. "
          "Nichts Sexuelles, keine Küsse oder Romantik-Details, keine Gewaltbeschreibung, keine jüngeren Kinder, keine "
          "echten Personen oder Marken.")

PLAN_SYSTEM = SYSTEM.replace("/no_think ", "")   # Planung MIT Nachdenken (Qwen3-Thinking): Logik entsteht hier

PLAN = """Idee: {idee}
Genre: {kategorie}
Figuren (16 bis 18 Jahre): {namen}

Plane eine Kurzgeschichte für ein 75-Sekunden-Video. Denke zuerst gründlich nach:
- Gibt es eine verborgene WAHRHEIT, die am Ende vollständig aufgelöst wird (wer, was, warum)?
- Handelt jede Figur nach einem klaren Motiv? Würde ein Zuschauer jede Entscheidung verstehen?
- Ist die Wendung überraschend, aber durch frühe Hinweise im Rückblick logisch?
- Versteht man alles nur aus dem Dialog, ohne Zusatzwissen?
Verwirf deinen ersten Einfall, wenn er vorhersehbar ist. Keine Zufälle, keine übernatürlichen Erklärungen, außer das Genre verlangt es.

Antworte dann nur in diesem Format:
WAHRHEIT: <was wirklich passiert ist und warum – die Erklärung, die am Ende im Dialog aufgedeckt wird>
MOTIVE: <je Figur: was will sie, was verbirgt sie>
HOOK: <erste Zeile, höchstens 12 Wörter, schockierend oder rätselhaft, macht sofort neugierig>
KONFLIKT: <wer will was, was steht persönlich auf dem Spiel>
HINWEISE: <zwei kleine Hinweise auf die Wahrheit, die früh im Dialog fallen, ohne sie zu verraten>
FALSCHE_FAEHRTE: <wen oder was man zuerst verdächtigt und warum>
ESKALATION: <wie es schlimmer wird>
WENDUNG: <die Überraschung>
AUFLOESUNG: <in welcher Zeile wer was erklärt>
ENDE: <Pointe oder Entscheidung, die nachwirkt; die Hauptfrage ist beantwortet, ein kleiner Cliffhanger ist erlaubt>
STIMMUNG: <drama|lustig|emotional|spannung>
ORTE: <zwei aus: {orte}>"""

IDEE = """Erfinde EINE neue, originelle Story-Idee für einen deutschen TikTok-Kanal mit animierten Kurzgeschichten
(Figuren 16 bis 18 Jahre, Alltag rund um Schule, Freunde, Familie, Handy, Nebenjob, Social Media).
Genre: {kategorie}
Sie braucht ein konkretes Geheimnis oder einen Konflikt, eine logische Auflösung und eine überraschende Wendung.
Familienfreundlich, nichts Sexuelles, keine Gewalt, keine echten Personen oder Marken.
Nicht ähnlich zu diesen bereits verwendeten Ideen:
{belegt}
Antworte nur mit der Idee in 1 bis 2 Sätzen (höchstens 40 Wörter), ohne Einleitung."""

LEKTORAT = """Du bist jetzt ein strenger Lektor. Prüfe das Drehbuch oben Zeile für Zeile:
- Logik: Jede Zeile reagiert sinnvoll auf die vorige, keine Widersprüche, die Handlung ist ohne Vorwissen verständlich.
  Die Auflösung muss im Dialog klar sagen: wer, was, warum. Halte dich an die WAHRHEIT aus dem Plan.
- Figuren: jede Entscheidung folgt aus ihrem Motiv; jede Figur klingt wie in ihrer Beschreibung.
- Sprache: korrektes Deutsch (Umgangssprache ja, Grammatikfehler nein), keine gestelzten oder übersetzt klingenden Sätze.
  Slang sparsam: höchstens in jeder dritten Zeile, nie dasselbe Slangwort mehr als zweimal.
- Spannung: Hook in Zeile 1, Eskalation, Wendung, starkes Ende. Streiche Füllzeilen („Ja.“, „Sicher.“, „Niemand.“) und
  Wiederholungen; jede Zeile muss die Handlung voranbringen.
- Regeln: alle Figuren 16 bis 18, nichts Sexuelles, keine Küsse, keine jüngeren Kinder, keine echten Personen/Marken.
- Länge: {wmin} bis {wmax} Wörter.
Gib das VOLLSTÄNDIGE, korrigierte Drehbuch im exakt gleichen Format aus (TITEL, STIMMUNG, ORT, Zeilen, STICHWORTE,
BESCHREIBUNG, HASHTAGS). Keine Kommentare."""

UEBERARBEITUNG = """Ein unabhängiger Story-Editor hat dein Drehbuch bewertet ({gesamt}/10, freigegeben wird erst ab {schwelle}).
Seine Mängel:
{maengel}
Seine Anweisungen:
{anweisungen}
Automatische Prüfung:
{code}

Schreibe das Drehbuch vollständig neu und besser: Behebe JEDEN Mangel, behalte, was gut ist. Die Auflösung muss im Dialog
klar sagen, wer was warum getan hat. Länge {wmin} bis {wmax} Wörter. Exakt gleiches Format, keine Kommentare."""


def _ohne_denken(t: str) -> str:
    return re.sub(r"<think>.*?(</think>|$)", "", t or "", flags=re.S).strip()


def erfinde_idee(kategorie: str, belegt: list[str]) -> str:
    raw = _chat([{"role": "system", "content": SYSTEM},
                 {"role": "user", "content": IDEE.format(kategorie=kategorie, belegt="\n".join(f"- {b}" for b in belegt[-40:]) or "-")}],
                max_tokens=200, temperature=1.0, json_modus=False, timeout=900)
    return re.sub(r"\s+", " ", _ohne_denken(raw)).strip(' "„“')[:300]


def plane(idee: str, kategorie: str, besetzung: list[str], figs: dict) -> str:
    msg = PLAN.format(idee=idee, kategorie=kategorie, orte=", ".join(STORY_ORTE),
                      namen=", ".join(f"{figs[r]['name']} ({figs[r]['persoenlichkeit']})" for r in besetzung))
    plan = _ohne_denken(_chat([{"role": "system", "content": PLAN_SYSTEM}, {"role": "user", "content": msg}],
                              max_tokens=5000, temperature=0.8, json_modus=False, timeout=3000))
    if "WAHRHEIT" not in plan:   # Denken hat das Token-Budget aufgebraucht → ohne Denken planen
        plan = _ohne_denken(_chat([{"role": "system", "content": SYSTEM}, {"role": "user", "content": msg}],
                                  max_tokens=900, temperature=0.8, json_modus=False, timeout=1800))
    return plan


def _aufgabe(d: dict, figs: dict) -> list[dict]:
    wmin, wmax = WOERTER_STORY
    a = STORY_AUFGABE.format(idee=d["idee"], kategorie=d["kategorie"], cast=_cast_text(d["besetzung"], figs),
                             orte=", ".join(STORY_ORTE), wmin=wmin + 15, wmax=wmax,
                             zusatz="Halte dich an diesen Handlungsplan:\n" + (d.get("plan") or "").strip())
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": a}]


def als_format(d: dict, figs: dict) -> str:
    """Drehbuch zurück ins Schreibformat (für Überarbeitung mit frischem Modellkontext)."""
    z = [f"TITEL: {d.get('titel', '')}", f"STIMMUNG: {d.get('stimmung', 'drama')}"]
    ort = None
    for t, r, o, e in zip(d["saetze"], d["sprecher"], orte_auffuellen(d["orte"]), d["emotionen"]):
        if o and o != ort:
            z.append(f"ORT: {o}")
            ort = o
        name = "ERZAEHLER" if r == "erzaehler" else figs.get(r, {}).get("name", r).upper()
        z.append(f"{name} ({e}): {t}")
    z += [f"STICHWORTE: {', '.join(d.get('schluesselwoerter') or [])}", f"BESCHREIBUNG: {d.get('beschreibung', '')}",
          f"HASHTAGS: {' '.join(d.get('hashtags') or [])}"]
    return "\n".join(z)


def _nachbearbeiten(d: dict, besetzung: list[str], figs: dict, msgs: list[dict], letzte: str, zeiten: dict) -> dict:
    wmin, wmax = WOERTER_STORY
    w = sum(len(x.split()) for x in d["saetze"])
    if d["saetze"] and w < wmin:
        extra = parse_story(_chat(msgs + [{"role": "assistant", "content": letzte},
                                          {"role": "user", "content": STORY_ERWEITERN.format(w=w, n=max(4, round((wmin + 15 - w) / 8)))}],
                                  max_tokens=600, temperature=0.8, json_modus=False, timeout=1800), besetzung, figs)
        for k in ("saetze", "sprecher", "orte", "emotionen"):
            d[k] = d[k][:-1] + extra[k] + d[k][-1:]
        d["orte"] = orte_auffuellen(d["orte"])
        d = entdoppeln(d)
        zeiten["erweitert"] = True
    d = _cta_aufraeumen_story(d)
    d["orte"] = orte_auffuellen(d["orte"])
    d.update(pruef_fehler=pruefe_story(d, besetzung, wmin), woerter=sum(len(s.split()) for s in d["saetze"]))
    d.setdefault("stimmung", "drama")
    return d


def schreibe_drehbuch(idee: str, kategorie: str, besetzung: list[str], modell: str = "", belegt: list[str] | None = None) -> dict:
    figs = figuren()["figuren"]
    wmin, wmax = WOERTER_STORY
    t0 = time.time()
    zeiten = {}
    if not idee:     # Ideen-Pool erschöpft → neue Prämisse erfinden lassen
        t = time.time()
        idee = erfinde_idee(kategorie, belegt or [])
        zeiten["idee_s"] = round(time.time() - t, 1)
        if not besetzung:
            from .produktion import besetzung_fuer
            besetzung = besetzung_fuer(idee, int(hashlib.sha1(idee.encode()).hexdigest()[:6], 16))
    besetzung = [r for r in besetzung if r in figs] or ["jonas", "mia"]
    haupt = [r for r, f in figs.items() if f.get("hauptfigur") and r not in besetzung]
    besetzung = haupt + besetzung   # Hauptfigur (Nex) immer dabei
    t = time.time()
    plan = plane(idee, kategorie, besetzung, figs)
    zeiten["plan_s"] = round(time.time() - t, 1)
    d0 = {"idee": idee, "kategorie": kategorie, "besetzung": besetzung, "plan": plan}
    msgs = _aufgabe(d0, figs)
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
    d = _nachbearbeiten(entdoppeln(d), besetzung, figs, msgs, final, zeiten)
    d.update(modus="story", besetzung=besetzung, idee=idee, kategorie=kategorie, plan=plan.strip(), versuch=1,
             dauer_s=round(time.time() - t0, 1), werkstatt={"modell": modell, **zeiten})
    d.setdefault("titel", idee[:60])
    d["id"] = hashlib.sha1(idee.lower().encode()).hexdigest()[:10]
    return d


def ueberarbeite(d: dict, modell: str = "") -> dict:
    """Überarbeitung durch den Autor (Qwen3-14B) anhand der Mängel des fremden Bewerters. Neuer Modellkontext."""
    from .bewertung import FREIGABE_GESAMT
    figs = figuren()["figuren"]
    wmin, wmax = WOERTER_STORY
    b = d.get("bewertung") or {}
    msgs = _aufgabe(d, figs)
    mae = "\n".join(f"- Zeile {m.get('zeilen')}: {m.get('problem')} ({m.get('schwere')})" for m in b.get("maengel") or []) or "-"
    code = "\n".join([f"- {f}" for f in b.get("code_fehler") or []] + [f"- {h['problem']}" for h in b.get("code_hinweise") or []]) or "-"
    t = time.time()
    raw = _chat(msgs + [{"role": "assistant", "content": als_format(d, figs)},
                        {"role": "user", "content": UEBERARBEITUNG.format(
                            gesamt=b.get("gesamt"), schwelle=FREIGABE_GESAMT, maengel=mae,
                            anweisungen="\n".join(f"- {a}" for a in b.get("anweisungen") or []) or "-",
                            code=code, wmin=wmin + 10, wmax=wmax)}],
                max_tokens=1700, temperature=0.6, json_modus=False, timeout=2400)
    neu = parse_story(raw, d["besetzung"], figs)
    if len(neu["saetze"]) < 8:
        d.setdefault("werkstatt", {})["ueberarbeitung_unbrauchbar"] = True
        return d
    zeiten = d.get("werkstatt") or {}
    neu = _nachbearbeiten(entdoppeln(neu), d["besetzung"], figs, msgs, raw, zeiten)
    for k in ("titel", "stimmung", "beschreibung", "hashtags", "schluesselwoerter"):
        if not neu.get(k) and d.get(k):
            neu[k] = d[k]
    for k in ("modus", "besetzung", "idee", "kategorie", "plan", "id", "bewertungen", "dauer_s"):
        if k in d:
            neu[k] = d[k]
    neu["versuch"] = d.get("versuch", 1) + 1
    neu["werkstatt"] = {**zeiten, "ueberarbeitung_s": round(time.time() - t, 1), "ueberarbeitet_von": modell}
    neu.pop("bewertung", None)    # muss neu bewertet werden
    return neu


def als_text(d: dict) -> str:
    """Lesbare Fassung für die Durchsicht durch den Nutzer (README im Branch nexus-drehbuch)."""
    figs = figuren()["figuren"]
    z = [f"## {d.get('titel')}", "", f"*Idee:* {d.get('idee')}  ", f"*Genre:* {d.get('kategorie')} · *Stimmung:* {d.get('stimmung')}"
         f" · *{d.get('woerter')} Wörter* · *Prüfung:* {'ok' if not d.get('pruef_fehler') else '; '.join(d['pruef_fehler'])}"
         f" · *Fassung:* {d.get('versuch', 1)}", ""]
    if d.get("bewertung"):
        from .bewertung import als_text as bew_text
        z += [bew_text(d["bewertung"]), ""]
    ort = None
    for s, r, o, e in zip(d["saetze"], d["sprecher"], orte_auffuellen(d["orte"]), d["emotionen"]):
        if o != ort:
            z.append(f"*— {o} —*")
            ort = o
        name = "Erzähler" if r == "erzaehler" else figs.get(r, {}).get("name", r)
        z.append(f"**{name}** ({e}): {s}  ")
    return "\n".join(z) + "\n"
