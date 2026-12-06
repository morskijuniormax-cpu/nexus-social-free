"""Sprachumschaltung der Produktionsbibliothek (Deutsch = Bestand, Englisch = zusätzlich).

Ein Drehbuch kann dieselbe Geschichte in mehreren Sprachen tragen. Erlaubte Formen je Satz:
  {"text": "...", "t0":..,"t1":..}                                  # bisher: nur Deutsch
  {"texte": {"de": "...", "en": "..."}, "zeiten": {"de": [t0,t1], "en": [t0,t1]}, ...}
  {"text": "...", "text_en": "...", "t0":..,"t1":.., "t0_en":..,"t1_en":..}

Figuren, Animationen, Welten, Kamera und Bildstil bleiben in jeder Sprache gleich: die Bildentscheidungen
kommen aus der Inszenierungssprache (Standard Deutsch, siehe katalog/sprachen.json), nur Zeiten, Untertitel,
Stimme und sprachgebundene Geräusche folgen der Zielsprache.
"""
import copy
import json
import os
import re

HIER = os.path.dirname(os.path.abspath(__file__))
SPRACHEN_DATEI = os.path.join(HIER, "katalog", "sprachen.json")


def lade_sprachen(pfad=SPRACHEN_DATEI):
    with open(pfad, encoding="utf-8") as f:
        return json.load(f)


def verfuegbar(sp=None):
    return sorted((sp or lade_sprachen())["sprachen"])


def text_von(satz, code):
    """Text des Satzes in der Sprache code oder None, wenn er fehlt."""
    if isinstance(satz.get("texte"), dict) and satz["texte"].get(code):
        return satz["texte"][code]
    if satz.get(f"text_{code}"):
        return satz[f"text_{code}"]
    if code == "de" and satz.get("text"):
        return satz["text"]
    return None


def zeiten_von(satz, code):
    """(t0, t1) des Satzes in der Sprache code; None, wenn für diese Sprache noch keine Aufnahme gemessen ist."""
    z = satz.get("zeiten")
    if isinstance(z, dict) and code in z:
        return float(z[code][0]), float(z[code][1])
    if f"t0_{code}" in satz:
        return float(satz[f"t0_{code}"]), float(satz[f"t1_{code}"])
    if code == "de" and "t0" in satz:
        return float(satz["t0"]), float(satz["t1"])
    return None


def fuer_sprache(saetze, code):
    """Flache Satzliste für eine Sprache: text/t0/t1 der Zielsprache, dazu 'text_inszenierung' (Bildentscheidungen).
    Fehlt die Zielsprache in einem Satz, gibt es einen klaren Fehler statt eines halb übersetzten Videos."""
    sp = lade_sprachen()
    if code not in sp["sprachen"]:
        raise ValueError(f"Sprache '{code}' ist nicht im Katalog (verfügbar: {', '.join(verfuegbar(sp))})")
    master = sp["inszenierung_aus"]
    out, fehlt = [], []
    for i, s in enumerate(saetze):
        t = text_von(s, code)
        z = zeiten_von(s, code)
        if t is None or z is None:
            fehlt.append(i)
            continue
        n = copy.deepcopy(s)
        for k in ("texte", "zeiten"):
            n.pop(k, None)
        n["text"], n["t0"], n["t1"] = t, z[0], z[1]
        n["sprache"] = code
        hat_master = text_von(s, master) is not None
        n["text_inszenierung"] = text_von(s, master) if hat_master else t
        n["sprache_inszenierung"] = master if hat_master else code
        # Takte (Zahl der Einstellungen) werden mit den Zeiten der Inszenierungssprache gebildet, damit der Schnitt
        # in jeder Sprache gleich bleibt; fehlen sie, gelten die Zeiten der Zielsprache.
        zm = zeiten_von(s, master) if hat_master else None
        n["t0_inszenierung"], n["t1_inszenierung"] = zm if zm else z
        out.append(n)
    if fehlt:
        raise ValueError(f"Für Sprache '{code}' fehlen Text oder Zeiten in Satz {fehlt}")
    return out


def uebertragungs_pruefung(saetze, code="en"):
    """Prüft eine Übertragung: gleiche Satzzahl, keine deutschen Reste, keine leeren Sätze.
    Gibt eine Liste von Hinweisen zurück (leer = in Ordnung)."""
    sp = lade_sprachen()
    reste = sp["redewendungen"]["deutsche_reste"] if code != "de" else []
    hinweise = []
    for i, s in enumerate(saetze):
        t = text_von(s, code)
        if not t:
            hinweise.append(f"Satz {i}: kein Text in '{code}'")
            continue
        tl = t.lower()
        for r in reste:
            if (len(r) == 1 and r in tl) or (len(r) > 1 and re.search(r"(?<![a-z])" + re.escape(r) + r"(?![a-z])", tl)):
                hinweise.append(f"Satz {i}: deutscher Rest '{r}' in „{t}“")
    return hinweise


def redewendung_vorschlag(text_de):
    """Schlägt für deutsche Jugendsprache das englische Gegenstück vor (Hilfe beim Übertragen, kein Übersetzer)."""
    tab = lade_sprachen()["redewendungen"]["de_zu_en"]
    t = text_de.lower()
    return {de: en for de, en in sorted(tab.items(), key=lambda x: -len(x[0]))
            if re.search(r"(?<![\wäöüß])" + re.escape(de) + r"(?![\wäöüß])", t)}


def katalog_fuer_sprache(k, code):
    """Kopie des Katalogs, in der die Schlüsselwörter der Auswahl-Regeln in Sprache code stehen.
    Für Deutsch unverändert. Clips, Welten und Objekte selbst bleiben dieselben."""
    if code == "de":
        return k
    sp = lade_sprachen()["sprachen"][code]
    k2 = copy.deepcopy(k)
    # "~" = ganzes Wort (mit Endungen); Satzzeichen-Schlüssel wie "yes!" bleiben Präfix-Treffer
    ganz = (lambda sl: ["~" + x if re.fullmatch(r"[a-z' ]+", x) else x for x in sl]) if sp.get("ganze_woerter") else (lambda sl: sl)
    for clip, sl in sp.get("clip_schluessel", {}).items():
        if clip in k2["animationen"]["clips"]:
            k2["animationen"]["clips"][clip]["schluessel"] = ganz(sl)
    for welt, sl in sp.get("welt_schluessel", {}).items():
        if welt in k2["welten"]["welten"]:
            k2["welten"]["welten"][welt]["schluessel"] = ganz(sl)
    for obj, sl in sp.get("objekt_schluessel", {}).items():
        if obj in k2["welten"]["objekte"]:
            k2["welten"]["objekte"][obj] = ganz(sl)
    return k2


def regeln(code):
    return lade_sprachen()["sprachen"][code]


def stimm_anweisung(code, emotion, k):
    """Stil-Anweisung für die TTS in der Zielsprache."""
    if code == "de":
        return k["stimmen"]["emotion_zu_instruct"].get(emotion, "natürlich und locker")
    st = lade_sprachen()["stimme"][code]
    return st["emotion_zu_instruct"].get(emotion, st["emotion_zu_instruct"]["neutral"])


def geraeusch_fuer(name, code):
    return lade_sprachen()["geraeusche"]["ersatz"].get(code, {}).get(name, name)


def lautmalerei(art, code):
    return lade_sprachen()["geraeusche"]["lautmalerei"].get(code, {}).get(art)
