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
Schauplätze (wähle die zwei, die am besten zur Geschichte passen): "stadt" (Straße mit Häusern), "park" (Wiese, Bäume, Spielplatz),
"hochhaus" (Skyline mit Kran), "wohnzimmer", "kueche", "klassenzimmer" (Tafel, Bücher), "nacht" (Straße bei Nacht)."""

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
ORTE = ("stadt", "park", "hochhaus", "wohnzimmer", "kueche", "klassenzimmer", "nacht")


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


def _chat(messages, max_tokens=1400, temperature=0.7, timeout=600, json_modus=True) -> str:
    body = {"messages": messages, "temperature": temperature, "top_p": 0.9, "max_tokens": max_tokens, "cache_prompt": True}
    if json_modus:
        body["response_format"] = {"type": "json_object"}
    body = json.dumps(body).encode()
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


ERWEITERN = """Das Drehbuch ist mit {w} Wörtern zu kurz für 70 Sekunden. Schreibe {n} ZUSÄTZLICHE Dialogzeilen
(Robin und Kiki abwechselnd, gern ein weiterer überraschender Fakt aus dem Quelltext und eine witzige Pointe),
die VOR der letzten Erzähler-Zeile eingefügt werden. Gleiche Regeln wie oben, keine neuen Zahlen ohne Quelle.
Antworte nur als JSON: {{"zeilen": [{{"sprecher": "robin", "ort": "wohnzimmer", "text": "..."}}]}}"""

CTA = re.compile(r"folg\w*\s+nexus", re.I)


def _cta_aufraeumen(d: dict) -> dict:
    """Aufruf nur einmal ganz am Ende (vom Erzähler)."""
    idx = [i for i, t in enumerate(d["saetze"]) if CTA.search(t)]
    weg = set(idx[:-1]) if idx else set()
    for k in ("saetze", "sprecher", "orte"):
        d[k] = [x for i, x in enumerate(d.get(k) or []) if i not in weg]
    if not d["saetze"] or not CTA.search(d["saetze"][-1]):
        d["saetze"].append("Folg NEXUS für mehr solche Geschichten.")
        d["sprecher"].append("erzaehler")
        d["orte"].append(d["orte"][-1] if d.get("orte") else None)
    else:
        d["sprecher"][-1] = "erzaehler"
    return d


def _parse(raw: str) -> dict:
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", raw, re.S)
        return json.loads(m.group(0)) if m else {}


def schreibe(thema: str, kategorie: str, rech: dict, versuche: int = 2, mehr_woerter: int = 0) -> dict:
    """Ein Hauptaufruf; ist das Ergebnis nur zu kurz, wird es per Folgeaufruf ERWEITERT (llama.cpp nutzt den
    Prompt-Cache, daher viel schneller als ein kompletter Neuversuch). Andere Fehler → ein Neuversuch."""
    zusatz, letzte = "", None
    wmin, wmax = WOERTER[0] + 20 + mehr_woerter, WOERTER[1] + mehr_woerter
    t0, aufrufe = time.time(), 0
    for i in range(versuche):
        prompt = AUFGABE.format(thema=thema, kategorie=kategorie, quelle=rech["text"], wmin=wmin, wmax=wmax, zusatz=zusatz,
                                figuren=FIGUREN)
        msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]
        raw = _chat(msgs, max_tokens=1600)
        aufrufe += 1
        d = _cta_aufraeumen(_normalisiere(_parse(raw)))
        for _ in range(2):  # Erweitern statt neu schreiben
            w = sum(len(x.split()) for x in d["saetze"])
            if w >= WOERTER[0] or not d["saetze"]:
                break
            n = max(4, min(12, round((WOERTER[0] + 15 - w) / 11)))
            extra = _normalisiere(_parse(_chat(msgs + [{"role": "assistant", "content": raw},
                                                      {"role": "user", "content": ERWEITERN.format(w=w, n=n)}],
                                                     max_tokens=900)))
            aufrufe += 1
            for k in ("saetze", "sprecher", "orte"):
                d[k] = d[k][:-1] + extra[k] + d[k][-1:]
            d = _cta_aufraeumen(d)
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
    letzte["llm_aufrufe"] = aufrufe
    letzte["dauer_s"] = round(time.time() - t0, 1)
    letzte["quelle"] = {"artikel": rech["artikel"], "url": rech["url"], "lizenz": rech["lizenz"]}
    return letzte


# =====================================================================================================
# Story-Modus: eigene, fiktive Kurzgeschichten mit festen Figuren (Standard ab 0.7)
# Kompaktes Textformat statt JSON → weniger Tokens → schnelleres lokales LLM; kein Recherche-Prompt.
# =====================================================================================================

STORY_SYSTEM = ("Du bist Head-Autor eines erfolgreichen deutschen TikTok-Kanals für animierte Kurzgeschichten mit festen "
                "Figuren. Du schreibst eigene, originelle Geschichten (nie Kopien bekannter Videos), so wie Jugendliche heute "
                "wirklich reden: locker, schnell, witzig und emotional. Kein Schulaufsatz, keine Erklärtexte, keine Moralpredigt.")

STORY_ORTE = ("stadt", "park", "schulhof", "klassenzimmer", "jugendzimmer", "wohnzimmer", "kueche", "hochhaus", "nacht")
STIMMUNGEN = ("drama", "lustig", "emotional", "spannung")

STORY_AUFGABE = """Idee: {idee}
Genre: {kategorie}

Figuren in dieser Folge (nur diese, Namen nie ändern):
{cast}
- ERZAEHLER: Off-Stimme. Nur für den Hook am Anfang, kurze Zeitsprünge und die letzte Zeile (höchstens 20 Prozent der Wörter).

Schauplätze (wähle 2, die zur Stimmung passen): {orte}
Emotion je Zeile: neutral, aufgeregt, wuetend, traurig, nervoes

Regeln:
- Länge 70 bis 90 Sekunden: {wmin} bis {wmax} Wörter, 24 bis 36 Zeilen, keine Zeile über 20 Wörter. Kurze, schnelle Zeilen wie im echten Gespräch.
- Zeile 1 ist der HOOK (höchstens 12 Wörter): schockierende Aussage, Streit mitten im Satz oder ein Geheimnis. Kein "Hallo", keine Vorstellung.
- Spannungsbogen: Hook, Konflikt eskaliert, überraschende Wendung oder Enthüllung, starkes Ende (Pointe oder Cliffhanger).
- Jede Figur klingt anders (siehe Sprachstil). Slang sparsam und passend, nie in jedem Satz, nicht übertreiben.
- Zeigen statt erklären: Gefühle über Dialog und Reaktionen.
- Familienfreundlich: keine Gewaltbeschreibung, nichts Sexuelles, keine Küsse oder Romantik-Details, keine Beleidigungen von Gruppen, keine echten Personen oder Marken. Alle Figuren sind 16 bis 18 Jahre alt; keine jüngeren Kinder in der Handlung.
- Die Geschichte muss logisch sein: Jede Zeile antwortet auf die vorige, keine Widersprüche, korrektes Deutsch (Umgangssprache ja, Grammatikfehler nein).
- Etwa ab der Hälfte wechselt die Handlung an den zweiten Schauplatz (neue ORT-Zeile).
- Letzte Zeile: ERZAEHLER mit einer Frage an die Zuschauer und "Folg NEXUS für mehr Storys."
{zusatz}
Antworte GENAU in diesem Format, ohne weitere Zeichen:
TITEL: <neugierig machender Titel, höchstens 8 Wörter>
STIMMUNG: <drama|lustig|emotional|spannung>
ORT: <schauplatz>
ERZAEHLER (neutral): <Hook>
NAME (emotion): <Text>
...
ORT: <zweiter schauplatz>
NAME (emotion): <Text>
...
STICHWORTE: <4 bis 8 wichtige Wörter aus dem Text, durch Komma getrennt>
BESCHREIBUNG: <zwei Sätze für die Videobeschreibung>
HASHTAGS: <#... #... #...>

Beispiel nur für Ton und Format (andere Geschichte, nicht übernehmen):
ERZAEHLER (neutral): Das Geld für die Klassenfahrt ist weg. Und alle schauen Lea an.
LEA (aufgeregt): Leute, das Kuvert ist leer! Komplett leer!
CAN (neutral): Chill. Wer hatte es zuletzt?
LEA (nervoes): Ähm... ich. Aber ich schwöre, ich hab nichts gemacht!"""

_ZEILE = re.compile(r"^\s*\**\s*([A-Za-zÄÖÜäöüß]+)\s*(?:\(([^)]*)\))?\s*\**\s*:\s*(.+?)\s*$")


def _cast_text(besetzung: list[str], figs: dict) -> str:
    return "\n".join(f"- {figs[r]['name'].upper()}: {figs[r]['persoenlichkeit']}. Sprachstil: {figs[r]['sprachstil']}"
                     for r in besetzung)


def parse_story(raw: str, besetzung: list[str], figs: dict) -> dict:
    namen = {f["name"].lower(): r for r, f in figs.items()}
    namen.update({"erzaehler": "erzaehler", "erzähler": "erzaehler"})
    d = {"saetze": [], "sprecher": [], "orte": [], "emotionen": [], "schluesselwoerter": [], "hashtags": []}
    ort = None
    for zeile in raw.splitlines():
        m = _ZEILE.match(zeile)
        if not m:
            continue
        kopf, emo, text = m.group(1).lower(), (m.group(2) or "").strip().lower(), m.group(3).strip()
        if kopf == "titel":
            d["titel"] = text.strip('"')
        elif kopf == "stimmung":
            d["stimmung"] = next((s for s in STIMMUNGEN if s in text.lower()), "drama")
        elif kopf == "ort":
            o = text.lower().replace("ü", "ue").replace("ä", "ae").strip(" .<>")
            ort = o if o in STORY_ORTE else ort
        elif kopf == "stichworte":
            d["schluesselwoerter"] = [w.strip() for w in text.split(",") if w.strip()][:8]
        elif kopf == "beschreibung":
            d["beschreibung"] = text
        elif kopf == "hashtags":
            d["hashtags"] = [h for h in text.split() if h.startswith("#")][:8]
        elif kopf in namen:
            text = re.sub(r"\s+", " ", text.strip('"„“ '))
            if text.count("„") != text.count("“"):      # unvollständige Anführungszeichen entfernen
                text = text.replace("„", "").replace("“", "")
            if not text or text.startswith("<"):
                continue
            d["saetze"].append(text)
            d["sprecher"].append(namen[kopf])
            d["orte"].append(ort)
            d["emotionen"].append(emo or "neutral")
    return d


def orte_auffuellen(orte: list) -> list:
    """Fehlende Orte mit dem zuletzt bekannten Ort füllen (auch mehrere hintereinander)."""
    out, letzter = [], None
    for o in orte:
        letzter = o or letzter
        out.append(letzter)
    return out


def _schluessel(text: str) -> str:
    return re.sub(r"[^\wäöüß ]", "", text.lower()).strip()


def wiederholungen(d: dict) -> int:
    """Anzahl wörtlich wiederholter Dialogzeilen (ab 3 Wörtern) – typisches Zeichen einer LLM-Schleife."""
    gesehen, n = set(), 0
    for s in d.get("saetze") or []:
        k = _schluessel(s)
        if len(k.split()) < 3:
            continue
        n += k in gesehen
        gesehen.add(k)
    return n


def entdoppeln(d: dict) -> dict:
    """Wörtlich wiederholte Zeilen (ab 3 Wörtern) entfernen; die letzte Zeile (Abschluss) bleibt immer."""
    gesehen, keep = set(), []
    n = len(d.get("saetze") or [])
    for i, s in enumerate(d.get("saetze") or []):
        k = _schluessel(s)
        if i < n - 1 and len(k.split()) >= 3 and k in gesehen:
            continue
        gesehen.add(k)
        keep.append(i)
    for key in ("saetze", "sprecher", "orte", "emotionen"):
        if isinstance(d.get(key), list) and len(d[key]) == n:
            d[key] = [d[key][i] for i in keep]
    return d


def pruefe_story(d: dict, besetzung: list[str], wmin: int) -> list[str]:
    f = []
    s = d.get("saetze") or []
    if not s:
        return ["keine Dialogzeilen im verlangten Format"]
    if wiederholungen(d):
        f.append(f"{wiederholungen(d)} wörtlich wiederholte Zeilen (Schleife)")
    w = sum(len(x.split()) for x in s)
    if w < wmin:
        f.append(f"zu kurz: {w} Wörter, nötig mindestens {wmin}")
    if w > WOERTER_STORY[1] + 30:
        f.append(f"zu lang: {w} Wörter")
    if len(s[0].split()) > 16:
        f.append("Hook (Zeile 1) zu lang, höchstens 12 Wörter")
    sp = d["sprecher"]
    for r in besetzung:
        if sp.count(r) < 3:
            f.append(f"{r} spricht nur {sp.count(r)} Zeilen, nötig mindestens 4")
    erz = sum(len(x.split()) for x, r in zip(s, sp) if r == "erzaehler")
    if w and erz / w > 0.3:
        f.append("Erzähler spricht zu viel, die Figuren sollen die Geschichte tragen")
    if not d.get("titel"):
        f.append("TITEL fehlt")
    return f


STORY_ERWEITERN = """Die Geschichte ist mit {w} Wörtern zu kurz für 70 Sekunden. Schreibe {n} ZUSÄTZLICHE Dialogzeilen
(die Figuren im Wechsel, mehr Konflikt oder eine weitere Wendung), die VOR der letzten ERZAEHLER-Zeile eingefügt werden.
Gleiches Format: NAME (emotion): Text. Nur die neuen Zeilen ausgeben."""

WOERTER_STORY = (215, 285)   # schnellere Dialoge (Beiträge am Stück, kürzere Pausen) → etwas mehr Wörter für 70–90 s


def schreibe_story(idee: str, kategorie: str, besetzung: list[str], versuche: int = 2) -> dict:
    from .stimmbank import figuren
    figs = figuren()["figuren"]
    besetzung = [r for r in besetzung if r in figs] or ["jonas", "mia"]
    wmin, wmax = WOERTER_STORY
    zusatz, letzte, t0, aufrufe = "", None, time.time(), 0
    for i in range(versuche):
        prompt = STORY_AUFGABE.format(idee=idee, kategorie=kategorie, cast=_cast_text(besetzung, figs),
                                      orte=", ".join(STORY_ORTE), wmin=wmin + 10, wmax=wmax, zusatz=zusatz)
        msgs = [{"role": "system", "content": STORY_SYSTEM}, {"role": "user", "content": prompt}]
        raw = _chat(msgs, max_tokens=1300, temperature=0.85, json_modus=False)
        aufrufe += 1
        d = parse_story(raw, besetzung, figs)
        w = sum(len(x.split()) for x in d["saetze"])
        if d["saetze"] and w < wmin:   # einmal erweitern (Prompt-Cache) statt neu schreiben
            n = max(4, min(12, round((wmin + 15 - w) / 8)))
            extra = parse_story(_chat(msgs + [{"role": "assistant", "content": raw},
                                              {"role": "user", "content": STORY_ERWEITERN.format(w=w, n=n)}],
                                      max_tokens=600, temperature=0.85, json_modus=False), besetzung, figs)
            aufrufe += 1
            for k in ("saetze", "sprecher", "orte", "emotionen"):
                d[k] = d[k][:-1] + extra[k] + d[k][-1:]
            d["orte"] = orte_auffuellen(d["orte"])
        d = _cta_aufraeumen_story(entdoppeln(d))
        fehler = pruefe_story(d, besetzung, wmin)
        letzte, d["versuch"] = d, i + 1
        if not fehler:
            break
        zusatz = "WICHTIG, beim letzten Versuch falsch: " + "; ".join(fehler) + ". Korrigiere das."
    letzte["pruef_fehler"] = pruefe_story(letzte, besetzung, wmin)
    letzte["woerter"] = sum(len(s.split()) for s in letzte["saetze"])
    letzte["llm_aufrufe"] = aufrufe
    letzte["dauer_s"] = round(time.time() - t0, 1)
    letzte["modus"] = "story"
    letzte["besetzung"] = besetzung
    letzte["idee"] = idee
    letzte.setdefault("titel", idee[:60])
    letzte.setdefault("stimmung", "drama")
    return letzte


def _cta_aufraeumen_story(d: dict) -> dict:
    idx = [i for i, t in enumerate(d["saetze"]) if CTA.search(t)]
    weg = set(idx[:-1]) if idx else set()
    for k in ("saetze", "sprecher", "orte", "emotionen"):
        d[k] = [x for i, x in enumerate(d.get(k) or []) if i not in weg]
    if not d["saetze"] or not CTA.search(d["saetze"][-1]):
        d["saetze"].append("Was hättet ihr gemacht? Folg NEXUS für mehr Storys.")
        d["sprecher"].append("erzaehler")
        d["orte"].append(d["orte"][-1] if d["orte"] else None)
        d["emotionen"].append("neutral")
    else:
        d["sprecher"][-1] = "erzaehler"
    return d
