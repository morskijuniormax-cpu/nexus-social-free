"""Tests der 3D-Welt (Blockfiguren): Planung, Verteilung, Rendern eines Bildes, Schnittliste."""
import json
import random
from pathlib import Path

import numpy as np

from nexus.welt.orte import ORTE, norm_ort
from nexus.welt.regie import Welt, kamera, plane_einstellungen
from nexus.welt.zeilen import geschaetzt, orte_fuer, plan, verteilen
from nexus.studio.schnitt import welt_shots

SK = {"saetze": ["Wusstest du das schon?", "Nein, erzähl!", "Es ist ganz einfach so."],
      "sprecher": ["erzaehler", "robin", "kiki"], "orte": ["kueche", None, "Garten"]}


def test_orte_und_alias():
    assert norm_ort("Küche") == "kueche" and norm_ort("garten") == "park" and norm_ort("mond") is None
    assert orte_fuer(SK, 1) == ["kueche", "kueche", "park"]


def test_plan_deckt_jede_zeile_ab():
    p = plan(SK, "job-x")
    assert [z["i"] for z in p] == [0, 1, 2]
    for z in p:
        assert z["dauer"] == round(geschaetzt(z["text"]), 3)
        e = z["einstellungen"]
        assert abs(e[0][0]) < 1e-9 and abs(e[-1][1] - z["dauer"]) < 1e-6
        assert all(b[0] == pytest_approx(a[1]) for a, b in zip(e, e[1:]))


def pytest_approx(x):
    class A:
        def __eq__(self, o):
            return abs(o - x) < 1e-9
    return A()


def test_verteilen_vollstaendig_und_ausgeglichen():
    d = [random.Random(i).uniform(2, 9) for i in range(23)]
    f = verteilen(d, 3)
    assert sorted(sum(f, [])) == list(range(23))
    last = [sum(d[i] for i in x) for x in f]
    assert max(last) - min(last) < max(d)


def test_einstellungen_schnell_geschnitten():
    e = plane_einstellungen(9.0, "robin", random.Random(3))
    assert all(b - a <= 3.7 for a, b, *_ in e) and len(e) >= 3


def test_bild_rendert_alle_orte():
    for o in ORTE:
        w = Welt(o, 5, 90, 160)
        img = w.render(kamera(w, "zweier", None, 0.5, 0.5), 1.0, "robin", "sprechen", True)
        assert img.shape == (160, 90, 3) and img.dtype == np.uint8 and img.std() > 10, o


def test_welt_shots(tmp_path: Path):
    p = plan(SK, "job-x")
    saetze = [{"t0": 0.15, "t1": 1.5, "sprecher": "erzaehler"}, {"t0": 2.1, "t1": 3.0, "sprecher": "robin"},
              {"t0": 3.6, "t1": 5.0, "sprecher": "kiki"}]
    assert welt_shots(saetze, 6.0, tmp_path, p) is None          # Clips fehlen → Fallback
    for i in range(3):
        (tmp_path / f"zeile_{i:03d}.mp4").write_bytes(b"x")
    s = welt_shots(saetze, 6.0, tmp_path, p)
    assert [x["dauer"] for x in s] == [2.1, 1.5, 2.4] and abs(sum(x["dauer"] for x in s) - 6.0) < 1e-6


def test_story_parser_und_besetzung():
    from nexus.studio.skript import parse_story, _cta_aufraeumen_story
    from nexus.studio.stimmbank import figuren
    raw = "TITEL: Test\nSTIMMUNG: lustig\nORT: schulhof\nERZAEHLER (neutral): Hook hier.\nJONAS (wuetend): Bruder, was?\nORT: jugendzimmer\nMIA (traurig): Ehrlich jetzt?"
    d = _cta_aufraeumen_story(parse_story(raw, ["jonas", "mia"], figuren()["figuren"]))
    assert d["sprecher"] == ["erzaehler", "jonas", "mia", "erzaehler"]
    assert d["orte"][:3] == ["schulhof", "schulhof", "jugendzimmer"] and d["emotionen"][1] == "wuetend"


def test_welt_mit_drei_figuren_und_stimmung():
    for ort, st in (("schulhof", "drama"), ("jugendzimmer", "emotional")):
        w = Welt(ort, 3, 90, 160, ["jonas", "mia", "lea"], st)
        img = w.render(kamera(w, "nah", "mia", 0.5, 0.5), 1.0, "mia", "traurig", True, "traurig")
        assert img.shape == (160, 90, 3) and img.std() > 10


def test_lippensync_zeitdehnung(tmp_path: Path):
    p = plan(SK, "job-x")
    for i in range(3):
        (tmp_path / f"zeile_{i:03d}.mp4").write_bytes(b"x")
    saetze = [{"t0": 0.15, "t1": 1.5}, {"t0": 2.1, "t1": 3.0}, {"t0": 3.6, "t1": 5.0}]
    for s in welt_shots(saetze, 6.0, tmp_path, p):
        assert 0.6 <= s["tempo"] <= 1.7 and abs(s["quelle_s"] * s["tempo"] - s["dauer"]) < 0.01


def test_story_schleife_erkannt_und_entfernt():
    from nexus.studio.skript import entdoppeln, orte_auffuellen, pruefe_story, wiederholungen
    d = {"titel": "T", "saetze": ["Was ist hier los?", "Kommt, macht mit jetzt!", "Ich gehe vor.", "Kommt, macht mit jetzt!",
                                  "Kommt macht mit jetzt", "Ja.", "Ja.", "Folg NEXUS für mehr Storys."],
         "sprecher": ["lea", "lea", "can", "lea", "lea", "can", "can", "erzaehler"],
         "orte": ["schulhof", None, None, "klassenzimmer", None, None, None, None], "emotionen": ["neutral"] * 8}
    assert wiederholungen(d) == 2
    assert any("Schleife" in f for f in pruefe_story(d, ["lea", "can"], 1))
    assert orte_auffuellen(d["orte"]) == ["schulhof"] * 3 + ["klassenzimmer"] * 5
    e = entdoppeln(dict(d))
    assert e["saetze"] == ["Was ist hier los?", "Kommt, macht mit jetzt!", "Ich gehe vor.", "Ja.", "Ja.", "Folg NEXUS für mehr Storys."]
    assert len(e["sprecher"]) == len(e["orte"]) == len(e["emotionen"]) == 6
    assert wiederholungen(e) == 0


def _story(zeilen):
    return {"titel": "T", "saetze": [t for _, t in zeilen], "sprecher": [r for r, _ in zeilen],
            "orte": ["schulhof"] * len(zeilen), "emotionen": ["neutral"] * len(zeilen), "besetzung": ["lea", "can"]}


def test_bewertung_modell_kann_sich_nicht_selbst_freigeben():
    from nexus.studio.bewertung import auswerten
    alle9 = {k: 9 for k in ("hook", "logik", "figuren", "konflikt", "dialog", "wendung", "ende", "straffheit")}
    gut = {"noten": alle9, "urteil": "freigeben", "maengel": [{"zeilen": "03", "kriterium": "dialog", "problem": "x", "schwere": "leicht"}],
           "verstaendnis": {"was_ist_passiert": "Can hat das Handy versteckt", "wer_ist_verantwortlich": "Can",
                            "motiv": "Er wollte Lea überraschen", "offene_fragen": []}}
    assert auswerten(gut, [], [])["bestanden"]
    # schwerer Logik-Mangel deckelt Logik auf 5 → keine Freigabe, obwohl das Modell 9 vergibt
    b = auswerten({**gut, "maengel": [{"zeilen": "10", "kriterium": "logik", "problem": "Widerspruch", "schwere": "schwer"}]}, [], [])
    assert b["noten"]["logik"] == 5 and not b["bestanden"]
    # Bewerter kann nicht sagen, wer es war → Logik 4
    b = auswerten({**gut, "verstaendnis": {**gut["verstaendnis"], "wer_ist_verantwortlich": "unklar"}}, [], [])
    assert b["noten"]["logik"] == 4 and not b["bestanden"]
    # offene Fragen → Logik höchstens 6 → keine Freigabe
    b = auswerten({**gut, "verstaendnis": {**gut["verstaendnis"], "offene_fragen": ["Woher wusste Lea von dem Zettel?"]}}, [], [])
    assert b["noten"]["logik"] == 6 and not b["bestanden"]
    # harte Code-Fehler schlagen jede Modellnote
    assert not auswerten(gut, ["zu kurz: 150 Wörter"], [])["bestanden"]
    # kaputte Noten → 1 → verworfen
    assert auswerten({"noten": {"hook": "x"}}, [], [])["entscheidung"] == "verworfen"


def test_bewertung_streicht_maengel_ohne_woertliches_zitat_und_kombiniert_zwei_richter():
    from nexus.studio.bewertung import auswerten, kombiniere
    d = _story([("lea", "Woher kannst du bitte unsere Choreo?"), ("can", "Ich hab eure Proben gefilmt, schon vergessen?")])
    alle8 = {k: 8 for k in ("hook", "logik", "figuren", "konflikt", "dialog", "wendung", "ende", "straffheit")}
    v = {"was_ist_passiert": "x", "wer_ist_verantwortlich": "Can", "motiv": "Geld", "offene_fragen": []}
    erfunden = {"zeilen": "07-09", "kriterium": "logik", "problem": "unklar, woher er die Choreo kennt", "schwere": "schwer"}
    belegt = {"zeile": 2, "zitat": "eure Proben gefilmt", "kriterium": "dialog", "problem": "etwas steif", "schwere": "mittel"}
    b = auswerten({"noten": alle8, "urteil": "freigeben", "maengel": [erfunden, belegt], "verstaendnis": v}, [], [], d)
    assert b["maengel_unbelegt"] == [erfunden] and b["maengel"] == [belegt]
    assert b["noten"]["logik"] == 8 and b["noten"]["dialog"] == 7 and b["bestanden"]
    # Zitat muss wörtlich im Text stehen und mind. 3 Wörter haben
    for z in ("Proben", "Ich hab eure Videos gefilmt"):
        b = auswerten({"noten": alle8, "urteil": "x", "maengel": [{**erfunden, "zitat": z}], "verstaendnis": v}, [], [], d)
        assert b["noten"]["logik"] == 8
    # zwei Richter: Mittelwert, gleiche Schwelle; ein strenger Richter kann die Freigabe verhindern
    gut = auswerten({"noten": alle8, "urteil": "freigeben", "maengel": [], "verstaendnis": v}, [], [], d)
    streng = auswerten({"noten": {**alle8, "logik": 5}, "urteil": "ueberarbeiten", "maengel": [], "verstaendnis": v}, [], [], d)
    k = kombiniere(gut, streng, [])
    assert k["noten"]["logik"] == 6.5 and not k["bestanden"] and k["kombiniert"]
    assert kombiniere(gut, gut, [])["bestanden"]
    assert not kombiniere(gut, {**gut, "modell_urteil": "verwerfen"}, [])["bestanden"]
    assert not kombiniere(gut, gut, ["zu kurz"])["bestanden"]


def test_harte_pruefungen_finden_fuellzeilen_slang_und_fastwiederholungen():
    from nexus.studio.bewertung import harte_pruefungen
    z = [("erzaehler", "Der Zettel war wieder da.")] + [("lea", "Das ist so wild, Digga!"), ("can", "Ja."), ("lea", "Wild, Digga, echt wild!"),
         ("can", "Sicher."), ("can", "Voll wild heute."), ("lea", "Ich will wissen wer das schreibt"), ("can", "Ich will wissen, wer das schreibt!"), ("can", "Niemand.")]
    _, h = harte_pruefungen(_story(z), ["lea", "can"], 1)
    probleme = " ".join(x["problem"] for x in h)
    assert "Füllzeilen" in probleme and "fast gleiche" in probleme and "„wild“" in probleme


def test_unvollstaendiges_bild_wird_erkannt(tmp_path):
    from nexus.studio.produktion import bild_fehlend
    (tmp_path / "welt").mkdir()
    for i in (0, 2):
        (tmp_path / "welt" / f"zeile_{i:03d}.mp4").write_bytes(b"x" * 2000)
    (tmp_path / "welt" / "zeile_003.mp4").write_bytes(b"")
    assert bild_fehlend(tmp_path, 4) == [1, 3]


def test_drehbuch_format_rundreise():
    from nexus.studio.skript import parse_story
    from nexus.studio.stimmbank import figuren
    from nexus.studio.werkstatt import als_format
    figs = figuren()["figuren"]
    d = _story([("erzaehler", "Der Zettel war wieder da."), ("lea", "Wer schreibt mir „das?"), ("can", "Keine Ahnung, ehrlich.")])
    d.update(stimmung="spannung", schluesselwoerter=["Zettel"], beschreibung="B.", hashtags=["#story"])
    e = parse_story(als_format(d, figs), ["lea", "can"], figs)
    assert e["saetze"] == ["Der Zettel war wieder da.", "Wer schreibt mir das?", "Keine Ahnung, ehrlich."]
    assert e["sprecher"] == d["sprecher"] and e["titel"] == "T" and e["stimmung"] == "spannung"
