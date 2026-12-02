"""Skript mit einem lokalen, kostenlosen Sprachmodell (llama.cpp-Server, OpenAI-kompatible API).

Modell: Qwen3-4B-Instruct-2507 (Apache 2.0) als GGUF. Kein bezahlter Dienst.
Prüfungen: Länge (Wörter), Satzlänge, Fakten-Check der Zahlen gegen den Quelltext. Bei Verstoß Neuversuch mit Hinweis.
"""
from __future__ import annotations

import json
import re
import time
import urllib.request

from .config import LLM_URL, WOERTER

SYSTEM = ("Du schreibst Drehbücher für deutschsprachige Wissens-Kurzvideos (TikTok, Reels, Shorts) mit festen Figuren. "
          "Alle Fakten stammen ausschließlich aus dem gelieferten Quelltext; du erfindest keine Fakten, Zahlen oder Namen. "
          "Du schreibst lebendig, witzig und auf Deutsch. Antworte nur mit gültigem JSON.")

FIGUREN = """Feste Figuren (immer gleich, nie umbenennen):
- "erzaehler": ruhige, leicht ironische Erzählstimme. Eröffnet mit einem Haken, führt durch die Geschichte, schließt ab.
- "robin": neugieriger Mensch, stellt Fragen, staunt, zieht falsche Schlüsse, die dann aufgeklärt werden.
- "kiki": freche Katzen-Pilotin mit Fliegerbrille, weiß erstaunlich viel, antwortet trocken und witzig.
Schauplätze: "kueche" und "wohnzimmer" (die Figuren reden dort über das Thema)."""

AUFGABE = """Thema: {thema} (Kategorie: {kategorie})

Quelltext (Wikipedia, nur als Faktenbasis, nicht abschreiben):
\"\"\"{quelle}\"\"\"

{figuren}

Schreibe das Drehbuch für ein Hochkant-Video von 70 bis 90 Sekunden als kleine Geschichte mit Dialog.
Regeln:
- {wmin} bis {wmax} Wörter insgesamt, 18 bis 30 Zeilen, keine Zeile länger als 22 Wörter.
- Zeile 1: "erzaehler" mit einem starken Einstieg (überraschende Aussage oder Frage).
- Robin und Kiki sprechen jeweils mindestens 5 Zeilen; der Erzähler höchstens 40 Prozent der Wörter.
- Spannungsbogen: Einstieg, Robins Frage, Kikis überraschende Fakten, Wendung, Pointe.
- Die ersten Zeilen spielen an einem Schauplatz, etwa ab der Hälfte wechselt die Handlung an den anderen ("ort").
- Letzte Zeile: "erzaehler" mit kurzem Aufruf wie "Folg NEXUS für mehr solche Geschichten."
- Nur Fakten, Namen, Zahlen und Jahreszahlen aus dem Quelltext. Keine Emojis, keine Regieanweisungen im Text.
- Jahreszahlen als Ziffern, sonstige Zahlen bis zwölf als Wort.
{zusatz}
Antworte als JSON-Objekt:
{{"titel": "kurzer, neugierig machender Titel", "titel_varianten": ["...", "...", "..."],
  "zeilen": [{{"sprecher": "erzaehler", "ort": "kueche", "text": "..."}}, {{"sprecher": "robin", "ort": "kueche", "text": "..."}}],
  "schluesselwoerter": ["4 bis 8 wichtige Einzelwörter aus dem Text"],
  "beschreibung": "zwei Sätze für die Videobeschreibung", "hashtags": ["#...", "#..."]}}"""

ROLLEN = ("erzaehler", "robin", "kiki")
ORTE = ("kueche", "wohnzimmer")


def _normalisiere(d: dict) -> dict:
    """zeilen → saetze/sprecher/orte (parallele Listen, wie sie Stimme, Schnitt und Untertitel verwenden)."""
    saetze, sprecher, orte = [], [], []
    for z in d.get("zeilen", []) or []:
        if not isinstance(z, dict) or not isinstance(z.get("text"), str) or not z["text"].strip():
            continue
        r = str(z.get("sprecher", "erzaehler")).lower().replace("ä", "ae").strip()
        r = r if r in ROLLEN else "erzaehler"
        o = str(z.get("ort", "")).lower().replace("ü", "ue").strip()
        saetze.append(re.sub(r"\s+", " ", re.sub(r"^\s*\w+\s*:\s*", "", z["text"])).strip())
        sprecher.append(r)
        orte.append(o if o in ORTE else None)
    if not saetze and d.get("saetze"):   # altes Format (nur Erzähler)
        saetze = [re.sub(r"\s+", " ", x).strip() for x in d["saetze"] if isinstance(x, str) and x.strip()]
        sprecher, orte = ["erzaehler"] * len(saetze), [None] * len(saetze)
    d["saetze"], d["sprecher"], d["orte"] = saetze, sprecher, orte
    return d


def _chat(messages, max_tokens=1400, temperature=0.7, timeout=600) -> str:
    body = json.dumps({"messages": messages, "temperature": temperature, "top_p": 0.9, "max_tokens": max_tokens,
                       "response_format": {"type": "json_object"}}).encode()
    req = urllib.request.Request(LLM_URL + "/v1/chat/completions", data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        out = json.loads(r.read().decode())
    return out["choices"][0]["message"]["content"]


def llm_bereit(timeout=5) -> bool:
    try:
        with urllib.request.urlopen(LLM_URL + "/health", timeout=timeout) as r:
            return r.status == 200
    except Exception:  # noqa: BLE001
        return False


def zahlen_ohne_quelle(saetze: list[str], quelle: str) -> list[str]:
    """Zahlen im Skript, die im Quelltext nicht vorkommen (einfacher, strenger Fakten-Check)."""
    q = re.sub(r"(?<=\d)[.  ](?=\d{3}\b)", "", quelle)
    fehlt = []
    for z in re.findall(r"\d[\d.,]*", " ".join(saetze)):
        n = re.sub(r"(?<=\d)\.(?=\d{3}\b)", "", z.rstrip(".,"))
        if n and n not in q:
            fehlt.append(z)
    return sorted(set(fehlt))


def pruefe(d: dict, quelle: str) -> list[str]:
    fehler = []
    saetze = [s.strip() for s in d.get("saetze", []) if isinstance(s, str) and s.strip()]
    if not saetze:
        return ["keine Sätze"]
    w = sum(len(s.split()) for s in saetze)
    if w < WOERTER[0]:
        fehler.append(f"zu kurz: {w} Wörter, nötig mindestens {WOERTER[0]}")
    if w > WOERTER[1] + 25:
        fehler.append(f"zu lang: {w} Wörter, höchstens {WOERTER[1]}")
    lang = [s for s in saetze if len(s.split()) > 26]
    if lang:
        fehler.append(f"{len(lang)} Sätze länger als 26 Wörter")
    z = zahlen_ohne_quelle(saetze, quelle)
    if z:
        fehler.append("Zahlen ohne Beleg im Quelltext: " + ", ".join(z))
    if not d.get("titel"):
        fehler.append("Titel fehlt")
    sp = d.get("sprecher") or []
    if sp:
        for r in ("robin", "kiki"):
            if sp.count(r) < 4:
                fehler.append(f"{r} spricht nur {sp.count(r)} Zeilen, nötig mindestens 5")
        if sp[0] != "erzaehler" or sp[-1] != "erzaehler":
            fehler.append("erste und letzte Zeile müssen vom erzaehler sein")
    return fehler


def schreibe(thema: str, kategorie: str, rech: dict, versuche: int = 2, mehr_woerter: int = 0) -> dict:
    zusatz, letzte = "", None
    wmin, wmax = WOERTER[0] + 30 + mehr_woerter, WOERTER[1] + mehr_woerter  # Ziel im Prompt etwas höher als die Untergrenze
    t0 = time.time()
    for i in range(versuche):
        prompt = AUFGABE.format(thema=thema, kategorie=kategorie, quelle=rech["text"], wmin=wmin, wmax=wmax, zusatz=zusatz,
                                figuren=FIGUREN)
        raw = _chat([{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}], max_tokens=1500)
        try:
            d = json.loads(raw)
        except json.JSONDecodeError:
            m = re.search(r"\{.*\}", raw, re.S)
            d = json.loads(m.group(0)) if m else {}
        d = _normalisiere(d)
        fehler = pruefe(d, rech["text"])
        letzte = d
        d["versuch"] = i + 1
        if not fehler:
            break
        zusatz = "WICHTIG, beim letzten Versuch falsch: " + "; ".join(fehler) + ". Korrigiere das."
    # Fehlerkorrektur ohne weiteren LLM-Durchlauf: Zeilen mit unbelegten Zahlen entfernen (nie die erste/letzte)
    falsch = set(zahlen_ohne_quelle(letzte["saetze"], rech["text"]))
    if falsch:
        keep = [i for i, t in enumerate(letzte["saetze"])
                if i in (0, len(letzte["saetze"]) - 1) or not (set(zahlen_ohne_quelle([t], rech["text"])) & falsch)]
        for k in ("saetze", "sprecher", "orte"):
            if letzte.get(k):
                letzte[k] = [letzte[k][i] for i in keep]
        letzte["entfernt_wegen_zahlen"] = sorted(falsch)
    letzte["pruef_fehler"] = pruefe(letzte, rech["text"])
    letzte["woerter"] = sum(len(s.split()) for s in letzte["saetze"])
    letzte["dauer_s"] = round(time.time() - t0, 1)
    letzte["quelle"] = {"artikel": rech["artikel"], "url": rech["url"], "lizenz": rech["lizenz"]}
    return letzte
