"""NEXUS Universe world system: one persistent city (stadt.json) with four seasonal layers (saisonen.json).

- waehle_saison / waehle_wetter / waehle_tageszeit: chosen from the English story text, otherwise from a date.
  Winter is the first implementation priority, but it is NOT a default: a story without seasonal cues gets the
  season of its date (or the least used season in the diversity history).
- waehle_orte: locations per sentence from the English text (tags), with a penalty for locations that were
  used recently, so the same two or three places do not repeat.
- ort_in_saison: the seasonal version of a location = same id, layout and position + the season's layer.
- pruefen: every location must resolve in all four seasons (shared architecture).
"""
import datetime as _dt
import json
import os
import re

HIER = os.path.dirname(os.path.abspath(__file__))


def _lade(name):
    with open(os.path.join(HIER, name), encoding="utf-8") as f:
        return json.load(f)


STADT = _lade("stadt.json")
SAISONEN = _lade("saisonen.json")
ORTE = {l["id"]: l for l in STADT["locations"]}


def _treffer(text, woerter):
    t = text.lower()
    n = 0
    for w in woerter:
        if re.search(r"(?<![a-z])" + re.escape(w.lower()) + r"(?:s|es)?(?![a-z])", t):
            n += 1
    return n


_ORT_PRAEP = r"\b(?:at|in|into|to|inside|outside|on|across|through|from)\s+(?:the\s+|a\s+|an\s+|my\s+|our\s+|his\s+|her\s+)?(?:\w+\s+)?"


def _dort(text, woerter):
    t = text.lower()
    return any(re.search(_ORT_PRAEP + re.escape(w.lower()) + r"(?:s|es)?(?![a-z])", t) for w in woerter)


def saison_fuer_datum(datum):
    m = datum.month
    for s, d in SAISONEN["saisons"].items():
        if m in d["monate"]:
            return s
    return "winter"


def waehle_saison(text, datum=None, verlauf=None):
    """Season from cues in the text; without cues: from the date; without date: least used in history."""
    punkte = {s: _treffer(text, w) for s, w in SAISONEN["schluessel"].items()}
    best = max(punkte, key=lambda s: punkte[s])
    if punkte[best] > 0:
        return best, "text"
    if datum is not None:
        return saison_fuer_datum(datum), "datum"
    if verlauf:
        zahl = {s: sum(1 for v in verlauf if v.get("saison") == s) for s in SAISONEN["reihenfolge"]}
        return min(SAISONEN["reihenfolge"], key=lambda s: (zahl[s], SAISONEN["reihenfolge"].index(s))), "abwechslung"
    return saison_fuer_datum(_dt.date.today()), "heute"


def ist_weihnachtszeit(datum):
    if datum is None:
        return False
    md = datum.strftime("%m-%d")
    return md >= "11-25" or md <= "01-06"


def waehle_wetter(text, saison):
    opts = SAISONEN["saisons"][saison]["wetter"]
    for w, cues in SAISONEN["wetter_schluessel"].items():
        if _treffer(text, cues) and w in opts:
            return w
    return max(opts, key=opts.get)


def waehle_tageszeit(text):
    punkte = {z: _treffer(text, w) for z, w in SAISONEN["tageszeit_schluessel"].items()}
    best = max(punkte, key=lambda z: punkte[z])
    return best if punkte[best] else "tag"


def waehle_orte(saetze, verlauf=None, fenster=10):
    """One location per sentence. Explicit 'ort' ids win; otherwise best tag match; a sentence without a
    match stays where the previous one was. Recently used locations get a penalty."""
    kuerzlich = {}
    for v in (verlauf or [])[-fenster:]:
        for o in v.get("orte", []):
            kuerzlich[o] = kuerzlich.get(o, 0) + 1
    out, letzter = [], None
    for s in saetze:
        if s.get("ort") in ORTE:
            letzter = s["ort"]
            out.append(letzter)
            continue
        text = s.get("text", "")
        best, best_p = None, 0.0
        for oid, o in ORTE.items():
            p = _treffer(text, o["tags"] + [o["name"]])
            if p == 0:
                continue
            # A place is a setting only if the sentence puts someone there ("at the pool", "into the mall"),
            # names it twice, or it is the first setting. A passing mention ("a doctor", "watching TV") is not.
            dort = _dort(text, o["tags"] + [o["name"]])
            if letzter is not None and oid != letzter and p < 3 and not dort:
                continue
            p = p + (1.0 if dort else 0) - 0.35 * kuerzlich.get(oid, 0) + (0.5 if oid == letzter else 0)
            if p > best_p:
                best, best_p = oid, p
        letzter = best or letzter
        out.append(letzter)
    first = next((o for o in out if o), "market_square")
    return [o or first for o in out]


def ort_in_saison(ort_id, saison, datum=None, wetter=None, tageszeit="tag"):
    """Seasonal version of a location: shared identity + seasonal layer."""
    o = ORTE[ort_id]
    s = SAISONEN["saisons"][saison]
    deko = list(s["dekoration"]["immer"])
    if saison == "winter" and ist_weihnachtszeit(datum):
        deko += s["dekoration"]["weihnachten"]
    return {"id": o["id"], "name": o["name"], "district": o["district"], "position": o["position"], "innen": o["innen"],
            "render_basis": o["render_basis"], "saison": saison, "wetter": wetter or waehle_wetter("", saison),
            "tageszeit": tageszeit, "licht": s["licht"][tageszeit if tageszeit in s["licht"] else "tag"],
            "boden": s["boden"], "vegetation": s["vegetation"], "dekoration": deko,
            "highlight": o["saison_highlights"].get(saison), "atmosphaere": s["atmosphaere"], "effekte": s["effekte"]}


def kleidung(figur, saison):
    k = SAISONEN["saisons"][saison]["kleidung"]
    return k.get(figur, k.get("freunde"))


def szenenplan(saetze, datum=None, verlauf=None):
    """Season, weather, time of day and seasonal location per sentence for one English story."""
    text = " ".join(s.get("text", "") for s in saetze)
    saison, grund = waehle_saison(text, datum, verlauf)
    wetter = waehle_wetter(text, saison)
    zeit = waehle_tageszeit(text)
    orte = waehle_orte(saetze, verlauf)
    return {"saison": saison, "saison_grund": grund, "wetter": wetter, "tageszeit": zeit,
            "weihnachten": saison == "winter" and ist_weihnachtszeit(datum),
            "orte": orte, "szenen": [ort_in_saison(o, saison, datum, wetter, zeit) for o in dict.fromkeys(orte)],
            "kleidung": {f: kleidung(f, saison) for f in ("nex", "freunde")}}


def pruefen():
    """Every location resolves in every season; ids unique; every season defines the same fields."""
    fehler = []
    if len(ORTE) != len(STADT["locations"]):
        fehler.append("duplicate location ids")
    felder = None
    for s, d in SAISONEN["saisons"].items():
        f = set(d)
        if felder is None:
            felder = f
        elif {"boden", "vegetation", "wetter", "licht", "dekoration", "kleidung", "props", "atmosphaere", "effekte"} - f:
            fehler.append(f"season {s} incomplete")
    for oid in ORTE:
        for s in SAISONEN["reihenfolge"]:
            try:
                ort_in_saison(oid, s)
            except Exception as e:  # pragma: no cover
                fehler.append(f"{oid}/{s}: {e}")
    return fehler
