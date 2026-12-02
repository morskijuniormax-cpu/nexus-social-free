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

SYSTEM = ("Du schreibst Sprechertexte für deutschsprachige Wissens-Kurzvideos (TikTok, Reels, Shorts). "
          "Du verwendest ausschließlich Fakten aus dem gelieferten Quelltext und erfindest nichts. "
          "Du schreibst lebendig, klar und auf Deutsch. Antworte nur mit gültigem JSON.")

AUFGABE = """Thema: {thema} (Kategorie: {kategorie})

Quelltext (Wikipedia, nur als Faktenbasis, nicht abschreiben):
\"\"\"{quelle}\"\"\"

Schreibe einen Sprechertext für ein Hochkant-Video von 70 bis 90 Sekunden.
Regeln:
- {wmin} bis {wmax} Wörter insgesamt, 14 bis 24 Sätze, kein Satz länger als 22 Wörter.
- Satz 1 ist ein starker Einstieg (überraschende Aussage oder Frage), der sofort neugierig macht.
- Danach klare Dramaturgie: Hintergrund, die spannendsten Fakten, der überraschendste Punkt kurz vor Schluss.
- Natürliches Ende, letzter Satz ein kurzer Aufruf wie "Folg NEXUS für mehr solche Geschichten."
- Nur Fakten, Namen, Zahlen und Jahreszahlen, die im Quelltext stehen. Keine Wiederholungen, keine Emojis.
- Jahreszahlen als Ziffern, sonstige Zahlen bis zwölf als Wort.
{zusatz}
Antworte als JSON-Objekt:
{{"titel": "kurzer, neugierig machender Titel", "titel_varianten": ["...", "...", "..."],
  "saetze": ["Satz 1", "Satz 2", "..."], "schluesselwoerter": ["4 bis 8 wichtige Einzelwörter aus dem Text"],
  "beschreibung": "zwei Sätze für die Videobeschreibung", "hashtags": ["#...", "#..."]}}"""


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
    return fehler


def schreibe(thema: str, kategorie: str, rech: dict, versuche: int = 3, mehr_woerter: int = 0) -> dict:
    zusatz, letzte = "", None
    wmin, wmax = WOERTER[0] + mehr_woerter, WOERTER[1] + mehr_woerter
    t0 = time.time()
    for i in range(versuche):
        prompt = AUFGABE.format(thema=thema, kategorie=kategorie, quelle=rech["text"], wmin=wmin, wmax=wmax, zusatz=zusatz)
        raw = _chat([{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}])
        try:
            d = json.loads(raw)
        except json.JSONDecodeError:
            m = re.search(r"\{.*\}", raw, re.S)
            d = json.loads(m.group(0)) if m else {}
        d["saetze"] = [re.sub(r"\s+", " ", s).strip() for s in d.get("saetze", []) if isinstance(s, str) and s.strip()]
        fehler = pruefe(d, rech["text"])
        letzte = d
        d["versuch"] = i + 1
        if not fehler:
            break
        zusatz = "WICHTIG, beim letzten Versuch falsch: " + "; ".join(fehler) + ". Korrigiere das."
    letzte["pruef_fehler"] = pruefe(letzte, rech["text"])
    letzte["woerter"] = sum(len(s.split()) for s in letzte["saetze"])
    letzte["dauer_s"] = round(time.time() - t0, 1)
    letzte["quelle"] = {"artikel": rech["artikel"], "url": rech["url"], "lizenz": rech["lizenz"]}
    return letzte
