"""Story-Qualitätsprüfung für Drehbücher aus der Werkstatt.

Drei unabhängige Ebenen, damit kein Modell seine eigenen schwachen Geschichten durchwinkt:
1. Harte Regeln im Code (Länge, Format, Schleifen, Füllzeilen, Fast-Wiederholungen, Slang-Dosierung, Hook-Länge).
2. Ein FREMDES Bewertungsmodell (Mistral-Nemo-12B, andere Modellfamilie als der Autor Qwen3-14B) bekommt nur das,
   was die Zuschauer sehen (keinen Handlungsplan), muss zuerst die Handlung nacherzählen und Verständnisfragen
   beantworten (Wer? Was? Warum?), dann konkrete Mängel mit Zeilennummern nennen und erst danach Noten vergeben.
3. Die Endnote rechnet der Code aus – nicht das Modell: Mängel deckeln Noten, unklare Verständnisantworten deckeln
   die Logik, Code-Befunde ziehen ab. Freigabe nur bei hoher Gesamtnote UND ohne schwache Einzelnote.
"""
from __future__ import annotations

import json
import re

KRITERIEN = {   # Schlüssel: (Bezeichnung, Gewicht)
    "hook": ("Spannender Einstieg", 1.5),
    "logik": ("Logischer Handlungsablauf", 2.0),
    "figuren": ("Nachvollziehbare Charakterentscheidungen", 1.0),
    "konflikt": ("Interessanter Konflikt", 1.0),
    "dialog": ("Natürliche jugendliche Dialoge", 1.0),
    "wendung": ("Passende, überraschende Wendung", 1.5),
    "ende": ("Überzeugender Abschluss", 1.25),
    "straffheit": ("Keine Wiederholungen oder Füllsätze", 1.0),
}
FREIGABE_GESAMT = 7.5     # gewichteter Schnitt
FREIGABE_MIN = 6          # keine Einzelnote darunter
FREIGABE_LOGIK = 7
UEBERARBEITEN_AB = 5.0    # darunter verwerfen statt überarbeiten

SLANG = ["digga", "bruder", "bro", "wallah", "wild", "krank", "cringe", "was geht", "ohne spaß", "ich schwöre",
         "komplett lost", "lost", "safe", "chill", "sus", "lowkey", "ehrenlos", "ehre", "alter", "junge", "bra", "läuft",
         "random", "mies", "flex", "vibe", "goofy", "player", "nice", "krass"]
FUELL = {"ja", "nein", "was", "sicher", "safe", "okay", "ok", "niemand", "hm", "hmm", "äh", "ähm", "echt", "wirklich", "und",
         "genau", "stimmt", "klar", "na", "oh", "ach", "warte", "nichts", "keine ahnung"}


def _woerter(t: str) -> list[str]:
    return re.findall(r"[a-zäöüß]+", t.lower())


def harte_pruefungen(d: dict, besetzung: list[str], wmin: int) -> tuple[list[str], list[dict]]:
    """(fehler, hinweise). fehler = Ausschluss; hinweise = Abzug je Kriterium."""
    from .skript import pruefe_story
    fehler = list(pruefe_story(d, besetzung, wmin))
    hinweise: list[dict] = []
    s, sp = d.get("saetze") or [], d.get("sprecher") or []
    figur = [(t, r) for t, r in zip(s, sp) if r != "erzaehler"]
    if not figur:
        return fehler + ["keine Figurenzeilen"], hinweise
    # Füllzeilen: sehr kurze Zeilen ohne Inhalt („Ja.“, „Niemand.“, „Sicher.“)
    fuell = [t for t, _ in figur if len(_woerter(t)) <= 3 and set(_woerter(t)) <= FUELL]
    if len(fuell) / len(figur) > 0.12:
        hinweise.append({"kriterium": "straffheit", "problem": f"{len(fuell)} Füllzeilen ohne Inhalt: "
                                                               + ", ".join(f"„{t}“" for t in fuell[:5])})
    # Fast-Wiederholungen (gleiche Aussage leicht umformuliert)
    menge = [(i, set(_woerter(t))) for i, t in enumerate(s) if len(_woerter(t)) >= 4]
    paare = [(a, b) for k, (a, x) in enumerate(menge) for b, y in menge[k + 1:] if len(x & y) / len(x | y) >= 0.7]
    if paare:
        hinweise.append({"kriterium": "straffheit", "problem": f"{len(paare)} fast gleiche Zeilen, z. B. "
                                                               f"„{s[paare[0][0]]}“ / „{s[paare[0][1]]}“"})
    # Wiederkehrende Floskeln (gleiches Drei-Wort-Stück in 3+ Zeilen)
    tri: dict[str, set[int]] = {}
    for i, t in enumerate(s):
        w = _woerter(t)
        for k in range(len(w) - 2):
            tri.setdefault(" ".join(w[k:k + 3]), set()).add(i)
    floskeln = [k for k, v in tri.items() if len(v) >= 3]
    if floskeln:
        hinweise.append({"kriterium": "straffheit", "problem": "Floskel wiederholt: " + ", ".join(f"„{f}“" for f in floskeln[:3])})
    # Slang-Dosierung: natürlich = vorhanden, aber nicht in jeder Zeile und nicht immer dasselbe Wort
    treffer: dict[str, int] = {}
    zeilen_mit = 0
    for t, _ in figur:
        tl = " " + " ".join(_woerter(t)) + " "
        hit = [w for w in SLANG if f" {w} " in tl]
        zeilen_mit += bool(hit)
        for w in hit:
            treffer[w] = treffer.get(w, 0) + 1
    if not treffer:
        hinweise.append({"kriterium": "dialog", "problem": "keinerlei Jugendsprache – klingt nicht nach 16- bis 18-Jährigen"})
    elif zeilen_mit / len(figur) > 0.4:
        hinweise.append({"kriterium": "dialog", "problem": f"Slang in {zeilen_mit} von {len(figur)} Zeilen – wirkt aufgesetzt"})
    for w, n in treffer.items():
        if n >= 3 and w not in ("alter", "junge"):
            hinweise.append({"kriterium": "dialog", "problem": f"„{w}“ {n}-mal – wirkt wie Füllwort"})
    # Hook: erste Zeile kurz und nicht bloß Situationsbeschreibung
    if s and len(_woerter(s[0])) > 14:
        hinweise.append({"kriterium": "hook", "problem": f"Hook zu lang ({len(_woerter(s[0]))} Wörter)"})
    return fehler, hinweise


BEWERTUNG = """Du bist ein strenger, unabhängiger Story-Editor für einen deutschen TikTok-Kanal mit animierten Kurzgeschichten
(75 Sekunden, Zielgruppe 14 bis 20 Jahre). Du hast diese Geschichte NICHT geschrieben. Deine Aufgabe ist, schwache
Geschichten zu stoppen. Bewerte NUR, was im Drehbuch steht – die Zuschauer kennen keine Hintergrundinfos.

Figuren:
{figuren}

Drehbuch (Zeilennummer, Figur, Emotion, Text):
{zeilen}

Arbeite in dieser Reihenfolge:
1. "zusammenfassung": Erzähle die Handlung in 3 Sätzen nach.
2. "verstaendnis": Beantworte nur aus dem Text. Wenn der Text es nicht klar sagt, schreibe genau "unklar".
   - "was_ist_passiert": das zentrale Ereignis
   - "wer_ist_verantwortlich": wer hat es getan/ausgelöst
   - "motiv": warum
   - "wendung": die Überraschung (oder "keine")
   - "offene_fragen": Liste von Unklarheiten, die NICHT als bewusster Cliffhanger gemeint sind (leere Liste, wenn keine)
3. "maengel": ALLE Schwächen mit Zeilennummern. Mindestens 3 – auch gute Texte haben Schwächen.
   Jeder Mangel: {{"zeilen": "07-09", "kriterium": eines von {krit}, "problem": "...", "schwere": "leicht|mittel|schwer"}}
   "schwer" = macht die Geschichte unlogisch, langweilig oder peinlich.
4. "noten": je Kriterium eine ganze Zahl 1-10, passend zu deinen Mängeln:
   - hook: 3 = neutrale Beschreibung, 6 = interessant, aber vorhersehbar, 9 = man MUSS weiterschauen
   - logik: 3 = man versteht nicht, was passiert ist, 6 = verständlich mit Lücken, 9 = lückenlos, alles passt zusammen
   - figuren: 3 = handeln grundlos, 6 = meist nachvollziehbar, 9 = jede Entscheidung folgt aus Motiv und Charakter
   - konflikt: 3 = kaum Konflikt, 6 = solider Streit, 9 = packend, persönlich, mit echtem Einsatz
   - dialog: 3 = gestelzt/übersetzt oder Slang in jedem Satz, 6 = ok, 9 = klingt wie echte 16- bis 18-Jährige
   - wendung: 3 = keine oder unlogisch, 6 = vorhersehbar, 9 = überraschend und im Rückblick logisch angedeutet
   - ende: 3 = bricht ab oder bloß "Wer war es?", 6 = ok, 9 = Pointe/Entscheidung, die nachwirkt
   - straffheit: 3 = viele Füllsätze/Wiederholungen, 6 = einige, 9 = jede Zeile treibt die Handlung
   Durchschnittliche Social-Media-Storys bekommen 5-6. 8 oder mehr nur, wenn du die Geschichte selbst weiterempfehlen würdest.
   Ein schwerer Mangel in einem Kriterium bedeutet dort höchstens 5.
5. "urteil": "freigeben", "ueberarbeiten" oder "verwerfen".
6. "anweisungen": 3 bis 6 konkrete Änderungen, mit denen die Geschichte stark würde (welche Zeile, was genau).

Antworte nur mit JSON mit genau diesen Schlüsseln: zusammenfassung, verstaendnis, maengel, noten, urteil, anweisungen."""

_UNKLAR = re.compile(r"\bunklar\b|nicht (klar|erkennbar|ersichtlich|bekannt)|unbekannt|^\s*\?+\s*$|keine angabe", re.I)


def figuren_text(besetzung: list[str], figs: dict) -> str:
    return "\n".join(f"- {figs[r]['name']} ({figs[r].get('alter', 17)}): {figs[r]['persoenlichkeit']}" for r in besetzung if r in figs)


def zeilen_text(d: dict, figs: dict) -> str:
    out = []
    for i, (t, r, e) in enumerate(zip(d["saetze"], d["sprecher"], d.get("emotionen") or ["neutral"] * len(d["saetze"])), 1):
        name = "Erzähler" if r == "erzaehler" else figs.get(r, {}).get("name", r)
        out.append(f"{i:02d} {name} ({e}): {t}")
    return "\n".join(out)


def _json(raw: str) -> dict:
    raw = re.sub(r"<think>.*?</think>", "", raw, flags=re.S).strip()
    m = re.search(r"\{.*\}", raw, re.S)
    return json.loads(m.group(0) if m else raw)


def auswerten(urteil: dict, fehler: list[str], hinweise: list[dict]) -> dict:
    """Endnote aus den Modellantworten + Code-Befunden. Das Modell kann sich die Freigabe nicht selbst geben."""
    roh = urteil.get("noten") or {}
    noten = {}
    for k in KRITERIEN:
        try:
            noten[k] = max(1, min(10, int(round(float(roh.get(k, 1))))))
        except (TypeError, ValueError):
            noten[k] = 1
    gruende = []
    maengel = [m for m in urteil.get("maengel") or [] if isinstance(m, dict)]
    for m in maengel:
        k = str(m.get("kriterium", "")).lower().strip()
        if k not in noten:
            continue
        sw = str(m.get("schwere", "")).lower()
        deckel = 5 if sw.startswith("schwer") else 7 if sw.startswith("mittel") else 10
        if noten[k] > deckel:
            gruende.append(f"{k} auf {deckel} gedeckelt ({sw}er Mangel)")
            noten[k] = deckel
    v = urteil.get("verstaendnis") or {}
    unklar = [f for f in ("was_ist_passiert", "wer_ist_verantwortlich", "motiv")
              if not str(v.get(f, "")).strip() or _UNKLAR.search(str(v.get(f, "")))]
    if unklar and noten["logik"] > 4:
        gruende.append(f"logik auf 4 gedeckelt: Bewerter kann nicht sagen: {', '.join(unklar)}")
        noten["logik"] = 4
    offen = [q for q in (v.get("offene_fragen") or []) if isinstance(q, str) and len(q.strip()) > 5
             and not re.match(r"^\s*(keine|nichts|-)\b", q, re.I)]
    if offen and noten["logik"] > 6:
        gruende.append(f"logik auf 6 gedeckelt: {len(offen)} offene Frage(n)")
        noten["logik"] = 6
    for h in hinweise:
        if h["kriterium"] in noten and noten[h["kriterium"]] > 1:
            noten[h["kriterium"]] -= 1
            gruende.append(f"{h['kriterium']} −1 (Code-Prüfung): {h['problem']}")
    gesamt = round(sum(noten[k] * w for k, (_, w) in KRITERIEN.items()) / sum(w for _, w in KRITERIEN.values()), 2)
    schwer = [m for m in maengel if str(m.get("schwere", "")).lower().startswith("schwer")]
    bestanden = (not fehler and gesamt >= FREIGABE_GESAMT and min(noten.values()) >= FREIGABE_MIN
                 and noten["logik"] >= FREIGABE_LOGIK and not schwer and urteil.get("urteil") != "verwerfen")
    if bestanden:
        entscheidung = "freigegeben"
    elif gesamt >= UEBERARBEITEN_AB and not any("keine Dialogzeilen" in f for f in fehler):
        entscheidung = "ueberarbeiten"
    else:
        entscheidung = "verworfen"
    return {"noten": noten, "gesamt": gesamt, "bestanden": bestanden, "entscheidung": entscheidung,
            "modell_noten": {k: roh.get(k) for k in KRITERIEN}, "modell_urteil": urteil.get("urteil"),
            "abzuege": gruende, "code_fehler": fehler, "code_hinweise": hinweise, "maengel": maengel,
            "verstaendnis": v, "zusammenfassung": urteil.get("zusammenfassung"),
            "anweisungen": [a for a in urteil.get("anweisungen") or [] if isinstance(a, str)]}


def bewerte(d: dict, modell: str = "", versuche: int = 2) -> dict:
    """Vollständige Bewertung (Code + fremdes Modell am LLM-Server). Ergebnis in d['bewertung']."""
    import time
    from .skript import WOERTER_STORY, _chat
    from .stimmbank import figuren
    figs = figuren()["figuren"]
    bes = d.get("besetzung") or sorted({r for r in d["sprecher"] if r != "erzaehler"})
    fehler, hinweise = harte_pruefungen(d, bes, WOERTER_STORY[0])
    prompt = BEWERTUNG.format(figuren=figuren_text(bes, figs), zeilen=zeilen_text(d, figs), krit=", ".join(KRITERIEN))
    t0, urteil, roh = time.time(), None, ""
    for _ in range(versuche):
        try:
            roh = _chat([{"role": "user", "content": prompt}], max_tokens=1800, temperature=0.2, json_modus=True, timeout=2400)
            urteil = _json(roh)
            if isinstance(urteil.get("noten"), dict):
                break
        except Exception:  # noqa: BLE001 – kaputtes JSON → neuer Versuch
            urteil = None
    if not urteil:
        urteil = {"noten": {}, "urteil": "verwerfen", "maengel": [], "zusammenfassung": "Bewertung fehlgeschlagen"}
        fehler = fehler + ["Bewertung fehlgeschlagen (kein gültiges JSON)"]
    b = auswerten(urteil, fehler, hinweise)
    b.update(modell=modell, dauer_s=round(time.time() - t0, 1))
    d.setdefault("bewertungen", []).append(b)
    d["bewertung"] = b
    return d


def als_text(b: dict) -> str:
    """Kurzfassung für die README der Werkstatt."""
    n = b.get("noten", {})
    z = [f"*Bewertung ({b.get('modell', '')}):* **{b.get('gesamt')}** / 10 → **{b.get('entscheidung')}**  ",
         " · ".join(f"{KRITERIEN[k][0]} {n.get(k)}" for k in KRITERIEN) + "  "]
    if b.get("code_fehler"):
        z.append("*Code-Prüfung:* " + "; ".join(b["code_fehler"]) + "  ")
    for m in (b.get("maengel") or [])[:5]:
        z.append(f"- Z. {m.get('zeilen')} ({m.get('schwere')}, {m.get('kriterium')}): {m.get('problem')}")
    for a in (b.get("abzuege") or [])[:6]:
        z.append(f"- Abzug: {a}")
    return "\n".join(z)
