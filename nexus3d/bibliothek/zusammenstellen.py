"""NEXUS Referenzbibliothek: stellt aus einem fertigen Drehbuch automatisch einen Produktionsplan zusammen.

Eingabe: sprache.json (Sätze mit text, sprecher, emotion, ort, t0, t1) und figuren.json (Besetzung).
Ausgabe: plan mit Einstellungen (Welt, Licht, Kamera, Figuren im Bild, Animation und Mimik je Figur),
Untertitel-Einblendungen, Geräuschen, Atmosphäre, Musikbett und Stimm-Anweisungen je Satz.

Alle Entscheidungen kommen aus den Katalogen in katalog/*.json und sind deterministisch
(gleiche Eingabe -> gleicher Plan). Die Messwerte der Referenz dienen als Zielwerte; der Plan
meldet am Ende, wie nah er an diesen Zielwerten liegt.

Sprachen: Deutsch (Standard, unverändert) und Englisch. Mit --lang en entsteht derselbe Film auf Englisch:
gleiche Einstellungen, Figuren, Animationen und Mimik (aus dem deutschen Text abgeleitet), aber englische
Zeiten, Untertitel, Stimm-Anweisungen und sprachgebundene Geräusche. Siehe sprache.py und katalog/sprachen.json.

Aufruf: python3 -m nexus3d.bibliothek.zusammenstellen --sprache sprache.json --figuren figuren.json
        [--stil nexus_schnell] [--lang de|en] --out plan.json
"""
import argparse, hashlib, json, os, re, statistics

try:
    from . import sprache as SP
except ImportError:  # Aufruf als Skript
    import sprache as SP

HIER = os.path.dirname(os.path.abspath(__file__))
KATALOG = os.path.join(HIER, "katalog")


def lade_katalog(pfad=KATALOG):
    k = {}
    for name in ("stil", "kamera", "figuren", "animationen", "welten", "ton", "stimmen", "referenz_messung"):
        with open(os.path.join(pfad, name + ".json"), encoding="utf-8") as f:
            k[name] = json.load(f)
    return k


def _norm(s):
    return s.lower()


def _hash01(*teile):
    h = hashlib.sha1("|".join(str(t) for t in teile).encode()).hexdigest()
    return int(h[:8], 16) / 0xFFFFFFFF


def _laengster_treffer(text, schluessel):
    """Länge des längsten Schlüssels, der am Wortanfang im Text vorkommt (0 = kein Treffer)."""
    t = _norm(text)
    best = 0
    for s in schluessel:
        if s.startswith("~"):  # ganzes Wort mit üblichen Endungen (Englisch: car ≠ careful, phone = phones)
            kern = s[1:].lower()
            if re.search(r"(?<![\w'])" + re.escape(kern) + r"(?:s|es|ed|d|ing|n|'s)?(?![\w])", t):
                best = max(best, len(kern))
        elif re.search(r"(?<![\wäöüß])" + re.escape(s.lower()), t):
            best = max(best, len(s))
    return best


def _treffer(text, schluessel):
    return _laengster_treffer(text, schluessel) > 0


# ---------------------------------------------------------------- Wörter, Zeiten, Takte

def woerter_mit_zeiten(satz):
    """Verteilt die Satzdauer auf die Wörter, gewichtet nach Buchstaben (+ Pause nach Satzzeichen).
    Später ersetzbar durch echte Wortzeiten (faster-whisper/WhisperX)."""
    roh = satz["text"].split()
    if not roh:
        return []
    gew = []
    for w in roh:
        g = len(re.sub(r"\W", "", w)) + 2
        if re.search(r"[.!?…]$", w):
            g += 3
        elif re.search(r"[,;:–-]$", w):
            g += 1.5
        gew.append(g)
    t0, t1 = float(satz["t0"]), float(satz["t1"])
    summe = sum(gew)
    out, t = [], t0
    for w, g in zip(roh, gew):
        d = (t1 - t0) * g / summe
        out.append({"wort": w, "t0": round(t, 3), "t1": round(t + d, 3)})
        t += d
    return out


def takte(woerter, stil):
    """Teilt die Wörter eines Satzes in Bild-Takte: Ziel aus dem Stilprofil, Schnitt bevorzugt an Satzzeichen."""
    wz = stil["woerter_pro_einstellung"]
    ziel_s = stil["einstellung_s"]["median"]
    max_s = stil["einstellung_s"]["max"]
    min_s = stil["einstellung_s"]["min"]
    out, akt = [], []
    for i, w in enumerate(woerter):
        akt.append(w)
        dauer = akt[-1]["t1"] - akt[0]["t0"]
        rest = len(woerter) - i - 1
        satzzeichen = bool(re.search(r"[.!?…,;:–]$", w["wort"]))
        genug = len(akt) >= wz["min"] and dauer >= min_s
        if rest == 0:
            break
        if (genug and satzzeichen and dauer >= ziel_s * 0.6) or (genug and dauer >= ziel_s and len(akt) >= wz["ziel"]) \
                or len(akt) >= wz["max"] or dauer >= max_s:
            if rest < wz["min"] and dauer + (woerter[-1]["t1"] - woerter[i + 1]["t0"]) <= max_s:
                continue  # Rest anhängen statt Mini-Takt
            out.append(akt)
            akt = []
    if akt:
        out.append(akt)
    return out


# ---------------------------------------------------------------- Auswahl-Regeln

def welt_fuer(ort, text, k):
    welten = k["welten"]["welten"]
    if ort in welten:
        return ort
    for name, w in welten.items():
        if _treffer(ort or "", w["schluessel"]) or _treffer(text, w["schluessel"]):
            return name
    return "vorstadt_strasse"


def objekt_im_text(text, k):
    for name, sl in k["welten"]["objekte"].items():
        if name == "hinweis":
            continue
        if _treffer(text, sl):
            return name
    return None


_DE_REGELN = {"ausruf_regex": r"\b(boah|krass|was\?|oh nein|wartet|wallah)\b", "gruppe_regex": r"\b(alle|wir|leute|ihr|uns)\b",
              "gehen_regex": r"\b(geh|ging|lauf|lief|renn|rann|komm|kam)\w*",
              "wendung_regex": r"\b(aber dann|plötzlich|auf einmal|doch|eigentlich)\b", "gross_regex": r"\b(riesig|groß|hoch|turm|hochhaus)\w*"}


def klassifiziere(text, emotion, regeln=None):
    r = regeln or _DE_REGELN
    t = _norm(text)
    merkmale = set()
    if "!" in text or re.search(r["ausruf_regex"], t):
        merkmale.add("ausruf")
    if "?" in text:
        merkmale.add("frage")
    if emotion in ("überrascht", "schockiert", "aufgeregt", "ängstlich"):
        merkmale.add("schock")
    if re.search(r["gruppe_regex"], t):
        merkmale.add("gruppe")
    if re.search(r["gehen_regex"], t):
        merkmale.add("gehen")
    if re.search(r["wendung_regex"], t):
        merkmale.add("wendung")
    if re.search(r["gross_regex"], t):
        merkmale.add("gross")
    return merkmale


def waehle_kamera(ctx, k, stil_name):
    """Regelbasiert mit Gewichten aus dem Stilprofil; nie zweimal dieselbe Einstellung hintereinander."""
    kam = k["kamera"]["einstellungen"]
    anteile = k["stil"]["profile"][stil_name]["kamera_anteile"]
    m = ctx["merkmale"]
    kandidaten = []
    if ctx["ort_neu"]:
        # Neuer Ort wird immer mit einer Einführung gezeigt (Regel aus beiden Referenzen)
        kandidaten = [("flug_einfuehrung", 3.0 + 4 * anteile.get("flug_schwenk", 0)), ("totale", 2.5), ("vogel_totale", 1.2)]
        kandidaten = [(n, g) for n, g in kandidaten if n not in ctx["letzte_kameras"][-1:]]
        r = _hash01(ctx["seed"], ctx["takt_nr"]) * sum(g for _, g in kandidaten)
        for n, g in kandidaten:
            r -= g
            if r <= 0:
                return n
        return kandidaten[-1][0]
    if ctx["letzter"]:
        kandidaten += [("totale", 3.0), ("gruppe", 2.5)]
    if ctx.get("objekt") and ctx["takt_index_im_satz"] > 0:
        kandidaten += [("objekt_insert", 3.2)]
    if "schock" in m or "ausruf" in m:
        kandidaten += [("punch_in", 2.0 + 6 * anteile.get("ranfahrt_stark", 0)), ("nah_gesicht", 1.6)]
    if "gross" in m:
        kandidaten += [("untersicht_held", 2.2), ("gebaeude_untersicht", 1.5)]
    if "gehen" in m:
        kandidaten += [("verfolgung", 2.4)]
    if "wendung" in m:
        kandidaten += [("rueckfahrt_enthuellung", 2.0)]
    if "gruppe" in m and ctx["anzahl_figuren"] > 2:
        kandidaten += [("gruppe", 1.8)]
    if ctx["erzaehler"]:
        kandidaten += [("totale", 1.2), ("vogel_totale", 0.8), ("gruppe", 1.0), ("untersicht_held", 0.7)]
    else:
        if ctx["takt_index_im_satz"] == 0:
            kandidaten += [("halbnah_sprecher", 2.4), ("nah_gesicht", 1.3), ("zweier", 1.0)]
        else:
            kandidaten += [("reaktion_nah", 1.8 if ("frage" in m or "ausruf" in m) else 1.1),
                           ("nah_gesicht", 1.2), ("ueber_schulter", 1.0), ("zweier", 0.9)]
    kandidaten += [("halbnah_sprecher", 0.4), ("totale", 0.3)]
    gew = {}
    for n, g in kandidaten:
        if n in kam:
            gew[n] = gew.get(n, 0) + g
    for n in ctx["letzte_kameras"][-1:]:
        gew.pop(n, None)
    for n in ctx["letzte_kameras"][-3:-1]:
        if n in gew:
            gew[n] *= 0.5
    if not gew:
        gew = {"totale": 1.0}
    r = _hash01(ctx["seed"], ctx["takt_nr"]) * sum(gew.values())
    for n, g in sorted(gew.items()):
        r -= g
        if r <= 0:
            return n
    return sorted(gew)[-1]


NAH = ("statisch", "ranfahrt_leicht", "ranfahrt_stark", "rueckfahrt")
WEIT = NAH + ("flug_schwenk",)
ERLAUBTE_BEWEGUNG = {"flug_einfuehrung": ("flug_schwenk",), "vogel_totale": WEIT, "totale": WEIT, "untersicht_held": WEIT,
                     "gebaeude_untersicht": ("flug_schwenk", "ranfahrt_stark", "ranfahrt_leicht"), "verfolgung": ("flug_schwenk",),
                     "gruppe": WEIT, "rueckfahrt_enthuellung": ("rueckfahrt",), "punch_in": ("ranfahrt_stark",)}


def waehle_bewegung(kamera, standard, bisher, ziel):
    """Kamerabewegung so wählen, dass die Verteilung über das Video den Zielanteilen folgt (größtes Defizit gewinnt)."""
    erlaubt = ERLAUBTE_BEWEGUNG.get(kamera, NAH)
    n = sum(bisher.values()) + 1
    def defizit(b):
        return ziel.get(b, 0) - bisher.get(b, 0) / n
    beste = max(erlaubt, key=lambda b: (round(defizit(b), 4), b == standard))
    return beste if defizit(beste) > 0 else (standard if standard in erlaubt else erlaubt[0])


def figuren_im_bild(kamera, sprecher, adressat, besetzung):
    if kamera in ("halbnah_sprecher", "nah_gesicht", "punch_in"):
        return [sprecher] if sprecher in besetzung else besetzung[:1]
    if kamera == "reaktion_nah":
        return [adressat] if adressat else besetzung[:1]
    if kamera in ("zweier", "ueber_schulter"):
        return [f for f in (sprecher, adressat) if f] or besetzung[:2]
    if kamera in ("objekt_insert", "gebaeude_untersicht"):
        return []
    return list(besetzung)


def animation_fuer(figur, text, emotion, rolle, merkmale, k):
    an = k["animationen"]
    if rolle in ("sprecher", "darsteller"):
        best, best_len = None, 0
        for name, c in an["clips"].items():
            l = _laengster_treffer(text, c["schluessel"]) if c["schluessel"] else 0
            if l > best_len:
                best, best_len = name, l
        if best:
            return best
        return an["emotion_zu_geste"].get(emotion, "stehen_idle" if rolle == "sprecher" else "atmen_wippen")
    if "gehen" in merkmale:
        return "gehen"
    zr = an["zuhoerer_reaktion"]
    if "ausruf" in merkmale:
        return zr["ausruf"]
    if "frage" in merkmale:
        return zr["frage"]
    return zr["standard"] if _hash01(figur, text) > 0.5 else "atmen_wippen"


def mimik_fuer(emotion, rolle, merkmale, k):
    em = k["figuren"]["emotion_zu_mimik"]
    if rolle == "darsteller":
        return em.get(emotion, "neutral")
    if rolle == "zuhoerer" and "ausruf" in merkmale:
        return "schock"
    if rolle == "zuhoerer" and "frage" in merkmale:
        return "skeptisch"
    return em.get(emotion, "neutral")


def musikbett(saetze, k):
    """Bett mit den meisten passenden Sätzen; nur wenn es mindestens 25 % der Sätze trägt, sonst 'verspielt'."""
    betten = k["ton"]["musik"]["betten"]
    zaehl = {}
    for s in saetze:
        for name, b in betten.items():
            if s.get("emotion") in b["stimmung"]:
                zaehl[name] = zaehl.get(name, 0) + 1
    if not zaehl:
        return "verspielt"
    best = max(sorted(zaehl), key=lambda n: zaehl[n])
    return best if zaehl[best] >= 0.25 * len(saetze) else "verspielt"


def genannte_figuren(text, figuren):
    t = _norm(text)
    out = []
    for key, f in figuren.items():
        name = _norm(f.get("name", key)) if isinstance(f, dict) else key
        if re.search(r"(?<![\wäöüß])" + re.escape(name) + r"(?![\wäöüß])", t):
            out.append(key)
    return out


def untertitel(woerter, stil, regeln=None):
    """regeln (aus sprachen.json) nur für weitere Sprachen; ohne regeln gilt das bisherige deutsche Verhalten."""
    n = stil["untertitel"]["woerter_pro_einblendung"]
    betont_ab = regeln["untertitel"]["betont_ab_buchstaben"] if regeln else 11
    klein = set(regeln["untertitel"]["nicht_allein_am_ende"]) if regeln else set()
    out = []
    i = 0
    while i < len(woerter):
        grp = woerter[i:i + n]
        if len(grp) > 1 and re.search(r"[.!?,]$", grp[0]["wort"]):
            grp = grp[:1]
        # Englisch: kleines Funktionswort (a, the, to …) nicht allein am Ende einer Einblendung stehen lassen
        elif klein and len(grp) == n and n > 1 and i + n < len(woerter) and _norm(grp[-1]["wort"]).strip(",") in klein \
                and _norm(grp[0]["wort"]).strip(",") not in klein and not re.search(r"[.!?,]$", grp[-1]["wort"]):
            grp = grp[:-1]
        text = " ".join(w["wort"] for w in grp)
        betont = bool(re.search(r"!$", text)) or len(re.sub(r"\W", "", text)) >= betont_ab
        out.append({"t0": grp[0]["t0"], "t1": grp[-1]["t1"], "text": text.upper() if "Groß" in stil["untertitel"]["schrift"] else text,
                    "betont": betont})
        i += len(grp)
    return out


# ---------------------------------------------------------------- Hauptfunktion

def _an_wortgrenze(t, grenzen):
    """Schnittzeit auf die nächste Wortgrenze der Zielsprache legen (Schnitt nie mitten im Wort)."""
    return min(grenzen, key=lambda g: abs(g - t)) if grenzen else t


def zusammenstellen(saetze, figuren, stil_name=None, katalog=None, seed="nexus", sprache=None):
    """sprache=None: bisheriges Verhalten (deutsches Drehbuch mit text/t0/t1).
    sprache='de'|'en': mehrsprachiges Drehbuch; Bild aus der Inszenierungssprache, Ton/Untertitel aus der Zielsprache."""
    k_basis = katalog or lade_katalog()
    if sprache is not None:
        saetze = SP.fuer_sprache(saetze, sprache)
    ziel_regeln = SP.regeln(sprache) if sprache not in (None, "de") else None
    k = k_basis
    stil_name = stil_name or k["stil"]["standard"]
    stil = k["stil"]["profile"][stil_name]
    figuren_namen = list(figuren.keys())
    sprecher_alle = [s["sprecher"] for s in saetze if s["sprecher"] in figuren_namen]
    besetzung = [f for f in figuren_namen if f in sprecher_alle]
    if "nex" in figuren_namen and "nex" not in besetzung:
        besetzung.insert(0, "nex")

    einstellungen, alle_untertitel, geraeusche, stimmen = [], [], [], []
    letzte_kameras, letzte_welt, letzte_mimik = [], None, {}
    takt_nr = 0
    bew_zaehler = {}
    for si, s in enumerate(saetze):
        # Bildseite: Text und Regeln der Inszenierungssprache; Tonseite: Zielsprache
        m_code = s.get("sprache_inszenierung", "de")
        text_bild = s.get("text_inszenierung", s["text"])
        k = SP.katalog_fuer_sprache(k_basis, m_code) if m_code != "de" else k_basis
        bild_regeln = SP.regeln(m_code) if m_code != "de" else None
        welt = welt_fuer(s.get("ort", ""), text_bild, k)
        w = woerter_mit_zeiten(s)
        alle_untertitel += untertitel(w, stil, ziel_regeln)
        emotion = s.get("emotion", "neutral")
        merkmale = klassifiziere(text_bild, emotion, bild_regeln)
        erzaehler = s["sprecher"] not in figuren_namen
        # Adressat: nächster andere Sprecher, sonst voriger
        adressat = None
        for j in list(range(si + 1, len(saetze))) + list(range(si - 1, -1, -1)):
            if saetze[j]["sprecher"] != s["sprecher"] and saetze[j]["sprecher"] in figuren_namen:
                adressat = saetze[j]["sprecher"]
                break
        rolle_stimme = "erzaehler_kommentar" if erzaehler else "figur_jugendlich"
        eintrag = {"satz": si, "sprecher": s["sprecher"], "profil": rolle_stimme,
                   "instruct": SP.stimm_anweisung(sprache or "de", emotion, k_basis)}
        if sprache is not None:
            eintrag.update({"sprache": sprache, "text": s["text"]})
        stimmen.append(eintrag)
        objekt = objekt_im_text(text_bild, k)
        if text_bild == s["text"]:
            w_bild = w
        else:
            # Takte aus dem Inszenierungstext mit dessen eigenen Zeiten bilden (gleicher Schnitt in jeder Sprache),
            # dann anteilig auf die Dauer der Zielsprache abbilden und Schnitte auf deren Wortgrenzen legen.
            m0, m1 = s.get("t0_inszenierung", s["t0"]), s.get("t1_inszenierung", s["t1"])
            w_bild = woerter_mit_zeiten({"text": text_bild, "t0": m0, "t1": m1})
        alle_takte = takte(w_bild, stil)
        if text_bild != s["text"]:
            grenzen = sorted({x["t0"] for x in w} | {w[-1]["t1"]}) if w else []
            abb = lambda t: s["t0"] + (t - m0) / max(1e-6, m1 - m0) * (s["t1"] - s["t0"])
            starts = [abb(tk[0]["t0"]) for tk in alle_takte]
            for j in range(1, len(starts)):  # auf Wortgrenzen legen, ohne zwei Schnitte zusammenfallen zu lassen
                kand = [g for g in grenzen if starts[j - 1] + 0.05 < g < s["t1"] - 0.05]
                starts[j] = _an_wortgrenze(starts[j], kand) if kand else starts[j]
            starts[0] = s["t0"]
            for j, tk in enumerate(alle_takte):
                ende = starts[j + 1] if j + 1 < len(starts) else s["t1"]
                tk[0] = dict(tk[0], t0=round(starts[j], 3))
                tk[-1] = dict(tk[-1], t1=round(ende, 3))
        for ti, takt in enumerate(alle_takte):
            text_takt = " ".join(x["wort"] for x in takt)
            m_takt = merkmale | klassifiziere(text_takt, emotion)
            ctx = dict(seed=seed, takt_nr=takt_nr, merkmale=m_takt, ort_neu=(welt != letzte_welt),
                       letzter=(si == len(saetze) - 1 and ti == len(alle_takte) - 1),
                       objekt=objekt if objekt and _treffer(text_takt, k["welten"]["objekte"][objekt]) else None,
                       takt_index_im_satz=ti, erzaehler=erzaehler, anzahl_figuren=len(besetzung),
                       letzte_kameras=letzte_kameras)
            kam = waehle_kamera(ctx, k, stil_name)
            kdef = k["kamera"]["einstellungen"][kam]
            bewegung = waehle_bewegung(kam, kdef["bewegung"], bew_zaehler, stil["kamera_anteile"])
            bew_zaehler[bewegung] = bew_zaehler.get(bewegung, 0) + 1
            sprecher = s["sprecher"] if not erzaehler else None
            genannt = genannte_figuren(text_takt, figuren) or genannte_figuren(text_bild, figuren)
            if erzaehler:
                haupt = genannt[0] if genannt else (besetzung[0] if besetzung else None)
                if kam in ("halbnah_sprecher", "nah_gesicht", "punch_in", "reaktion_nah"):
                    im_bild = [haupt] if haupt else []
                elif kam in ("objekt_insert", "gebaeude_untersicht"):
                    im_bild = []
                else:
                    im_bild = list(dict.fromkeys(genannt + besetzung))
            else:
                im_bild = figuren_im_bild(kam, sprecher, adressat, besetzung)
            figs = []
            for f in im_bild:
                if erzaehler:
                    rolle = "darsteller" if (f in genannt or not genannt) else "zuhoerer"
                else:
                    rolle = "sprecher" if f == sprecher else "zuhoerer"
                if erzaehler and rolle == "zuhoerer":
                    mim = k["figuren"]["emotion_zu_mimik"].get(emotion, "neutral")
                    anim = "atmen_wippen" if _hash01(f, takt_nr) > 0.4 else "stehen_idle"
                else:
                    mim = mimik_fuer(emotion, rolle, m_takt, k)
                    anim = animation_fuer(f, text_takt, emotion, rolle, m_takt, k)
                figs.append({"figur": f, "rolle": rolle, "spricht": rolle == "sprecher",
                             "animation": anim, "mimik": mim,
                             "requisit": objekt if (objekt and rolle in ("sprecher", "darsteller")) else None,
                             "lippensync": "rhubarb" if rolle == "sprecher" else None})
                if letzte_mimik.get(f) not in (None, mim):
                    geraeusche.append({"t": takt[0]["t0"], "geraeusch": "pop", "grund": f"mimik {f}"})
                letzte_mimik[f] = mim
            t0, t1 = takt[0]["t0"], takt[-1]["t1"]
            if bewegung in ("ranfahrt_stark", "flug_schwenk"):
                geraeusche.append({"t": round(t0 - 0.08, 3), "geraeusch": "whoosh", "grund": kam})
            if "schock" in m_takt and kam == "punch_in":
                geraeusche.append({"t": t0, "geraeusch": "schock_stich", "grund": "schock"})
            if ctx["objekt"] in ("handy",):
                geraeusche.append({"t": t0, "geraeusch": "ui_piep", "grund": "handy"})
            if any(f["animation"] in ("gehen", "rennen") for f in figs):
                geraeusche.append({"t": t0, "geraeusch": "schritte", "grund": "gehen"})
            einstellungen.append({"nr": takt_nr, "satz": si, "t0": t0, "t1": t1, "dauer": round(t1 - t0, 3),
                                  "text": text_takt if text_bild == s["text"] else " ".join(
                                      x["wort"] for x in w if x["t0"] >= t0 - 1e-6 and x["t0"] < t1 - 1e-6), "welt": welt, "licht": k["welten"]["welten"][welt]["licht"],
                                  "kamera": kam, "objektiv": kdef["objektiv"], "winkel": kdef["winkel"],
                                  "bewegung": bewegung, "objekt": ctx["objekt"], "figuren": figs})
            letzte_kameras.append(kam)
            letzte_welt = welt
            takt_nr += 1
    # Lücken zwischen Sätzen schließen: jede Einstellung läuft bis zum Start der nächsten
    for a, b in zip(einstellungen, einstellungen[1:]):
        a["t1"] = b["t0"]
        a["dauer"] = round(a["t1"] - a["t0"], 3)
    welten = sorted({e["welt"] for e in einstellungen})
    if sprache not in (None, "de"):
        for g in geraeusche:
            g["geraeusch"] = SP.geraeusch_fuer(g["geraeusch"], sprache)
    k = k_basis
    plan = {"stil": stil_name, "besetzung": besetzung, "welten": welten,
            "atmosphaere": {w: k["ton"]["atmosphaere"].get(w) for w in welten},
            "musikbett": musikbett(saetze, k), "einstellungen": einstellungen,
            "untertitel": alle_untertitel, "geraeusche": sorted(geraeusche, key=lambda g: g["t"]),
            "stimmen": stimmen}
    if sprache is not None:
        plan["sprache"] = sprache
        plan["sprache_inszenierung"] = sorted({s.get("sprache_inszenierung", sprache) for s in saetze})
    plan["abgleich"] = abgleich(plan, k)
    return plan


def bildfolge(plan):
    """Sprachunabhängiger Fingerabdruck des Bildes: gleiche Liste = gleicher Film (bis auf Zeiten)."""
    return [(e["satz"], e["welt"], e["kamera"], e["bewegung"], e["objekt"],
             tuple((f["figur"], f["rolle"], f["animation"], f["mimik"], f["requisit"]) for f in e["figuren"]))
            for e in plan["einstellungen"]]


def abgleich(plan, k):
    """Vergleicht den Plan mit den Zielwerten des Stilprofils (aus den Referenzmessungen)."""
    stil = k["stil"]["profile"][plan["stil"]]
    d = [e["dauer"] for e in plan["einstellungen"]]
    gesamt = plan["einstellungen"][-1]["t1"] - plan["einstellungen"][0]["t0"] if d else 0
    bew = {}
    for e in plan["einstellungen"]:
        bew[e["bewegung"]] = bew.get(e["bewegung"], 0) + 1
    n = max(1, len(d))
    wpu = [len(u["text"].split()) for u in plan["untertitel"]]
    return {
        "einstellungen": len(d),
        "einstellung_median_s": round(statistics.median(d), 2) if d else None,
        "ziel_median_s": stil["einstellung_s"]["median"],
        "schnitte_pro_minute": round(60 * len(d) / gesamt, 1) if gesamt else None,
        "kamera_anteile": {kk: round(v / n, 2) for kk, v in sorted(bew.items())},
        "ziel_kamera_anteile": stil["kamera_anteile"],
        "woerter_pro_untertitel": round(sum(wpu) / max(1, len(wpu)), 2),
        "ziel_woerter_pro_untertitel": stil["untertitel"]["woerter_pro_einblendung"],
        "geraeusche_pro_minute": round(60 * len(plan["geraeusche"]) / gesamt, 1) if gesamt else None,
        "ziel_geraeusche_pro_minute": stil["ton"]["sfx_pro_minute"],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sprache", required=True)
    ap.add_argument("--figuren", required=True)
    ap.add_argument("--stil", default=None)
    ap.add_argument("--lang", default=None, help="de oder en (mehrsprachiges Drehbuch); ohne Angabe bisheriges Verhalten")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    with open(a.sprache, encoding="utf-8") as f:
        sp = json.load(f)
    saetze = sp["saetze"] if isinstance(sp, dict) else sp
    with open(a.figuren, encoding="utf-8") as f:
        fg = json.load(f)
    figuren = fg.get("figuren", fg)
    plan = zusammenstellen(saetze, figuren, a.stil, sprache=a.lang)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False, indent=1)
    print(json.dumps(plan["abgleich"], ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
