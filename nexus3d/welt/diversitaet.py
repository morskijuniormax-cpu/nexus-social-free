"""Content diversity: tracks themes, locations, seasons, cast, conflicts, structures and set pieces of produced
stories and scores a new story against the recent history, so NEXUS does not repeat itself and school does not
dominate (blueprint section 14).

History file: JSON list of entries {"titel", "themen", "orte", "saison", "besetzung", "konflikt", "struktur", "setpiece"}.
"""
import json
import os

from . import welt as W

SCHUL_MAX_ANTEIL = 0.2      # at most every fifth story mainly at school
FENSTER = 10                # recent stories considered


def lade(pfad):
    if pfad and os.path.exists(pfad):
        with open(pfad, encoding="utf-8") as f:
            return json.load(f)
    return []


def speichere(pfad, verlauf):
    with open(pfad, "w", encoding="utf-8") as f:
        json.dump(verlauf, f, ensure_ascii=False, indent=1)


def ist_schulgeschichte(eintrag):
    orte = eintrag.get("orte", [])
    if not orte:
        return False
    schule = sum(1 for o in orte if W.ORTE.get(o, {}).get("kategorie") == "school")
    return schule / len(orte) >= 0.5


def bewerten(neu, verlauf):
    """Penalty points (0 = fresh) and reasons. > 2 means: rewrite or change the setting."""
    jung = verlauf[-FENSTER:]
    gruende, punkte = [], 0.0
    for feld, gewicht in (("themen", 1.0), ("orte", 0.6), ("konflikt", 1.2), ("setpiece", 1.0), ("struktur", 0.4)):
        neu_w = neu.get(feld) or []
        neu_w = neu_w if isinstance(neu_w, list) else [neu_w]
        for w in neu_w:
            n = sum(1 for v in jung if w in (v.get(feld) if isinstance(v.get(feld), list) else [v.get(feld)]))
            if n:
                punkte += gewicht * n / max(1, len(jung)) * 3
                gruende.append(f"{feld} '{w}' used {n}x in the last {len(jung)}")
    if ist_schulgeschichte(neu):
        anteil = (sum(1 for v in jung if ist_schulgeschichte(v)) + 1) / (len(jung) + 1)
        if anteil > SCHUL_MAX_ANTEIL:
            punkte += 2.5
            gruende.append(f"school share would be {anteil:.0%} (max {SCHUL_MAX_ANTEIL:.0%})")
    if jung and neu.get("saison") and all(v.get("saison") == neu["saison"] for v in jung[-4:]) and len(jung) >= 4:
        punkte += 1.0
        gruende.append(f"season '{neu['saison']}' four times in a row")
    return round(punkte, 2), gruende


def bericht(verlauf):
    """Shares of locations, districts, seasons and school stories in the history."""
    n = max(1, len(verlauf))
    orte, distrikte, saisons = {}, {}, {}
    for v in verlauf:
        for o in set(v.get("orte", [])):
            orte[o] = orte.get(o, 0) + 1
            d = W.ORTE.get(o, {}).get("district")
            distrikte[d] = distrikte.get(d, 0) + 1
        saisons[v.get("saison")] = saisons.get(v.get("saison"), 0) + 1
    return {"geschichten": len(verlauf), "schul_anteil": round(sum(map(ist_schulgeschichte, verlauf)) / n, 2),
            "orte": dict(sorted(orte.items(), key=lambda x: -x[1])), "distrikte": distrikte, "saisons": saisons}
