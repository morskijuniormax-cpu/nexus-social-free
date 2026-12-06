"""Tests for the NEXUS Universe production library (English only): catalogues consistent, planning
deterministic and close to the style targets; world and season system; diversity control."""
import os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from nexus3d.bibliothek import zusammenstellen as Z

FIGUREN = {
    "nex": {"name": "Nex"}, "robin": {"name": "Robin"}, "mia": {"name": "Mia"}, "jonas": {"name": "Jonas"},
}
ZEILEN = [
    ("erzaehler", "neutral", "schulhof", "Robin found a phone in the schoolyard – and everybody's freaking out!"),
    ("robin", "excited", "schulhof", "Whoa, look what I found! It's got all the answers on it!"),
    ("nex", "neutral", "schulhof", "Bro, that's insane. So what do we do with it now?"),
    ("jonas", "thoughtful", "schulhof", "This could save us, but we gotta be careful, guys."),
    ("mia", "annoyed", "schulhof", "Nope, no way. That's cheating, and you know it."),
    ("robin", "scared", "schulhof", "Maybe somebody lost it? Should I turn the phone in?"),
    ("nex", "proud", "klassenzimmer", "Okay, listen up. We're walking to the teacher right now and handing it in."),
    ("jonas", "surprised", "klassenzimmer", "What? Seriously, bro? We'll never get a chance like this again!"),
    ("mia", "happy", "klassenzimmer", "Thanks, Nex. I knew you'd do the right thing."),
    ("erzaehler", "funny", "klassenzimmer", "But then it turned out: the phone was Jonas's all along. What would you have done?"),
]


def saetze():
    out, t = [], 0.2
    for sp, emo, ort, txt in ZEILEN:
        d = 0.32 * len(txt.split()) + 0.3
        out.append({"text": txt, "sprecher": sp, "emotion": emo, "ort": ort, "t0": round(t, 3), "t1": round(t + d, 3)})
        t += d + 0.15
    return out


class TestKatalog(unittest.TestCase):
    def setUp(self):
        self.k = Z.lade_katalog()

    def test_verweise_stimmen(self):
        k = self.k
        clips = k["animationen"]["clips"]
        for g in list(k["animationen"]["emotion_zu_geste"].values()) + list(k["animationen"]["zuhoerer_reaktion"].values()):
            self.assertIn(g, clips)
        mimik = k["figuren"]["mimik"]
        for m in k["figuren"]["emotion_zu_mimik"].values():
            self.assertIn(m, mimik)
        for name, w in k["welten"]["welten"].items():
            self.assertIn(w["licht"], k["welten"]["licht_presets"], name)
            self.assertIn(name, k["ton"]["atmosphaere"], name)
        for kam in Z.ERLAUBTE_BEWEGUNG:
            self.assertIn(kam, k["kamera"]["einstellungen"])
        for p in k["stil"]["profile"].values():
            self.assertAlmostEqual(sum(p["kamera_anteile"].values()), 1.0, places=2)

    def test_keine_fremdinhalte(self):
        # Die Messdatei darf nur Zahlen/Beschreibungen enthalten, keine Transkripte der Referenz.
        m = self.k["referenz_messung"]
        for v in m["videos"].values():
            self.assertNotIn("text", v["untertitel"])


class TestZusammenstellen(unittest.TestCase):
    def test_deterministisch(self):
        a = Z.zusammenstellen(saetze(), FIGUREN)
        b = Z.zusammenstellen(saetze(), FIGUREN)
        self.assertEqual(a, b)

    def test_zielwerte(self):
        for stil in ("nexus_schnell", "nexus_welt"):
            p = Z.zusammenstellen(saetze(), FIGUREN, stil)
            ziel = Z.lade_katalog()["stil"]["profile"][stil]
            ab = p["abgleich"]
            self.assertLess(abs(ab["einstellung_median_s"] - ziel["einstellung_s"]["median"]) / ziel["einstellung_s"]["median"], 0.35, stil)
            for e in p["einstellungen"]:
                self.assertLessEqual(e["dauer"], ziel["einstellung_s"]["max"] + 0.6, (stil, e["text"]))
            self.assertLessEqual(ab["woerter_pro_untertitel"], ziel["untertitel"]["woerter_pro_einblendung"])

    def test_kamera_wechselt_und_zeit_lueckenlos(self):
        p = Z.zusammenstellen(saetze(), FIGUREN)
        es = p["einstellungen"]
        for a, b in zip(es, es[1:]):
            self.assertNotEqual(a["kamera"], b["kamera"])
            self.assertAlmostEqual(a["t1"], b["t0"], places=3)
        self.assertEqual(es[0]["kamera"] in ("flug_einfuehrung", "totale", "vogel_totale"), True)

    def test_ortswechsel_wird_eingefuehrt(self):
        p = Z.zusammenstellen(saetze(), FIGUREN)
        es = p["einstellungen"]
        erste_klasse = next(e for e in es if e["welt"] == "klassenzimmer")
        self.assertIn(erste_klasse["kamera"], ("flug_einfuehrung", "totale", "vogel_totale"))
        self.assertEqual(erste_klasse["licht"], "innen_hell")

    def test_figuren_regie(self):
        p = Z.zusammenstellen(saetze(), FIGUREN)
        es = p["einstellungen"]
        # Erzähler nennt Robin -> Robin ist Darsteller mit Requisit Handy
        e0 = es[0]
        robin = [f for f in e0["figuren"] if f["figur"] == "robin"]
        self.assertTrue(robin and robin[0]["rolle"] == "darsteller" and robin[0]["requisit"] == "handy")
        # Sprecher bekommen Lippensynchronität, Zuhörer nicht
        for e in es:
            for f in e["figuren"]:
                self.assertEqual(f["lippensync"] == "rhubarb", f["rolle"] == "sprecher")
        # "Nope, no way" -> head shake for Mia
        mia = [f for e in es if e["satz"] == 4 for f in e["figuren"] if f["figur"] == "mia" and f["rolle"] == "sprecher"]
        self.assertTrue(any(f["animation"] == "kopfschuetteln" for f in mia))
        # "We're walking" -> walking appears
        self.assertTrue(any(f["animation"] == "gehen" for e in es if e["satz"] == 6 for f in e["figuren"]))

    def test_ton(self):
        p = Z.zusammenstellen(saetze(), FIGUREN)
        arten = {g["geraeusch"] for g in p["geraeusche"]}
        self.assertIn("whoosh", arten)
        self.assertTrue(all(p["atmosphaere"][w] for w in p["welten"]))
        self.assertEqual(len(p["stimmen"]), len(ZEILEN))
        self.assertEqual(p["stimmen"][1]["instruct"], "super excited, fast, high voice")


if __name__ == "__main__":
    unittest.main()


class TestStimmanalyse(unittest.TestCase):
    def test_grundfrequenz_und_abstand(self):
        import numpy as np
        from nexus3d.bibliothek import stimmanalyse as SA
        sr = SA.SR
        t = np.arange(int(sr * 3)) / sr
        # Silbenartiges Signal: 220 Hz mit Obertönen, 5 Hz Amplitudenmodulation
        sig = sum(np.sin(2 * np.pi * 220 * k * t) / k for k in range(1, 8)) * (0.55 + 0.45 * np.sin(2 * np.pi * 5 * t))
        m = SA.messen(sig)
        self.assertAlmostEqual(m["f0_median"], 220, delta=8)
        self.assertGreater(m["silben_pro_s"], 3.5)
        d0, _ = SA.abstand(m, m)
        self.assertEqual(d0, 0.0)
        hoeher = dict(m, f0_median=m["f0_median"] * 2 ** (4 / 12))
        d1, teile = SA.abstand(hoeher, m)
        self.assertAlmostEqual(teile["f0_median"], 2.0, places=1)
        self.assertGreater(d1, 0)


class TestUntertitelStil(unittest.TestCase):
    def test_ass(self):
        from nexus3d.bibliothek import untertitel_stil as U
        p = Z.zusammenstellen(saetze(), FIGUREN)
        a = U.ass(p["untertitel"])
        zeilen = [z for z in a.splitlines() if z.startswith("Dialogue:")]
        self.assertEqual(len(zeilen), len(p["untertitel"]))
        self.assertIn("PlayResY: 1920", a)
        gelb = [z for z in zeilen if "&H001EEDE8" in z]   # yellow (232,237,30) keyword highlight
        self.assertTrue(0 < len(gelb) < len(zeilen))      # selective, not every cue
        self.assertFalse(any("\\frz" in z for z in zeilen))  # no rotating words in the standard style


class TestPosen(unittest.TestCase):
    def test_alle_clips_im_katalog(self):
        from nexus3d.bibliothek import posen as P
        clips = Z.lade_katalog()["animationen"]["clips"]
        for name in clips:
            self.assertIn(name, P.ALLE, name)

    def test_bewegungen(self):
        from nexus3d.bibliothek import posen as P
        # Gehen: Beine gegenphasig, Vorwärtsweg wächst
        p = P.pose("gehen", 0.275)
        self.assertAlmostEqual(p["beinR_x"], -p["beinL_x"], places=5)
        self.assertGreater(P.pose("gehen", 1.0)["wurzel_vor"], P.pose("gehen", 0.5)["wurzel_vor"])
        # Kein Fußrutschen: Vorwärtsweg pro Zyklus = zwei Schrittlängen (2 * 2 * L * sin(Schwung))
        import math
        for clip, zyklus, schwung in (("gehen", 1.1, 28), ("rennen", 0.7, 45)):
            weg = P.pose(clip, zyklus)["wurzel_vor"]
            self.assertAlmostEqual(weg, 4 * math.sin(math.radians(schwung)), delta=0.1, msg=clip)
        # Springen: Hocke vor dem Sprung, Luftphase hoch
        self.assertLess(P.pose("springen", 0.18)["wurzel_z"], 0)
        self.assertGreater(P.pose("springen", 0.5)["wurzel_z"], 0.4)
        # Jubeln: Arme oben
        self.assertGreater(P.pose("jubeln", 0.4)["armR_x"], 150)
        # Spur: Überblendung ohne Sprung beim Wechsel
        s = P.Spur([(0, "gehen"), (1.0, "jubeln")])
        a, b = s.bei(0.999), s.bei(1.001)
        self.assertLess(abs(a["armR_x"] - b["armR_x"]), 5)


class TestKlang(unittest.TestCase):
    def test_mischung_zielwerte(self):
        import numpy as np
        from nexus3d.bibliothek import klang as K
        for name, fn in K.GERAEUSCHE.items():
            x = fn()
            self.assertTrue(len(x) > 100 and np.isfinite(x).all() and np.abs(x).max() > 0.01, name)
        # 6 s "Sprache": modulierter Ton mit Pausen
        t = np.arange(int(K.SR * 6)) / K.SR
        sprache = 0.3 * np.sin(2 * np.pi * 180 * t) * (np.sin(2 * np.pi * 2 * t) > -0.3)
        plan = {"musikbett": "verspielt", "geraeusche": [{"t": 1.0, "geraeusch": "whoosh"}, {"t": 2.0, "geraeusch": "pop"}]}
        mix, info = K.mischen(sprache, plan, Z.lade_katalog()["ton"], 16.0)
        self.assertEqual(mix.shape[1], 2)
        self.assertEqual(info["geraeusche"], 2)
        self.assertAlmostEqual(info["musik_unter_sprache_db"], 16.0, delta=1.5)
        seite = (mix[:, 0] - mix[:, 1]) / 2
        self.assertGreater(np.abs(seite).max(), 0.001)  # Musik/Geräusche breit, nicht mono


class TestKamerabewegung(unittest.TestCase):
    def test_staerken_und_plan(self):
        from nexus3d.bibliothek import kamera_bewegung as KB
        leicht = KB.kurve("ranfahrt_leicht", 1.5)
        self.assertAlmostEqual(leicht[-1]["zoom"] / leicht[0]["zoom"], 1.08, places=2)
        stark = KB.kurve("ranfahrt_stark", 1.0)
        self.assertGreater(stark[int(0.4 * len(stark))]["zoom"], 1.25)  # schnell am Anfang
        rueck = KB.kurve("rueckfahrt", 1.2)
        self.assertLess(rueck[-1]["zoom"], rueck[0]["zoom"])
        flug = KB.kurve("flug_schwenk", 2.0, nr=1)
        self.assertAlmostEqual(abs(flug[-1]["dx"] - flug[0]["dx"]), 0.18, places=2)
        p = Z.zusammenstellen(saetze(), FIGUREN)
        kurven = KB.plan_kurven(p)
        self.assertEqual(len(kurven), len(p["einstellungen"]))
        gesamt = sum(len(k["bilder"]) for k in kurven)
        self.assertAlmostEqual(gesamt / KB.FPS, p["einstellungen"][-1]["t1"] - p["einstellungen"][0]["t0"], delta=1.0)
        l, o, b, h = KB.ausschnitt(stark[-1], 1080, 1920, 1350, 2400)
        self.assertTrue(0 <= l and l + b <= 1350 and 0 <= o and o + h <= 2400)


class TestEffekte(unittest.TestCase):
    def test_effekte_zeichnen(self):
        from PIL import Image
        from nexus3d.bibliothek import effekte as E
        bg = Image.new("RGB", (540, 960), (74, 144, 217))
        for name, fn in E.EFFEKTE.items():
            im = fn(bg.copy(), 270, 400, 80, 0.3).convert("RGB")
            self.assertNotEqual(im.tobytes(), bg.tobytes(), name)
        mimik = Z.lade_katalog()["figuren"]["mimik"]
        for m, eff in E.MIMIK_EFFEKT.items():
            self.assertIn(m, mimik)
            self.assertIn(eff, E.EFFEKTE)
        self.assertNotEqual(E.speedlines(bg, 1.0).convert("RGB").tobytes(), bg.tobytes())


class TestEnglishOnly(unittest.TestCase):
    """English is the only production language: no German output, no bilingual stage."""

    def test_keine_deutsche_ausgabe(self):
        p = Z.zusammenstellen(saetze(), FIGUREN)
        text = " ".join(u["text"] for u in p["untertitel"]).lower() + " " + \
            " ".join(s["instruct"] for s in p["stimmen"]).lower()
        for wort in (" und ", "digga", "krass", "deutsch", "schule", "ä", "ö", "ü", "ß"):
            self.assertNotIn(wort, text)
        self.assertEqual(p["sprache"], "en")

    def test_keine_zweisprachige_architektur(self):
        import importlib.util
        bib = os.path.join(os.path.dirname(__file__), "..", "nexus3d", "bibliothek")
        self.assertIsNone(importlib.util.find_spec("nexus3d.bibliothek.sprache"))
        self.assertFalse(os.path.exists(os.path.join(bib, "katalog", "sprachen.json")))
        self.assertFalse(os.path.exists(os.path.join(bib, "stimmfix.py")))
        k = Z.lade_katalog()
        for clip in k["animationen"]["clips"].values():
            for w in clip["schluessel"]:
                self.assertFalse(any(c in w for c in "äöüß"), w)

    def test_untertitel_regeln(self):
        p = Z.zusammenstellen(saetze(), FIGUREN)
        cues = p["untertitel"]
        self.assertTrue(all(1 <= len(u["text"].split()) <= 3 for u in cues))
        self.assertGreater(sum(len(u["text"].split()) for u in cues) / len(cues), 1.5)  # not one giant word per cue
        for u in cues[:-1]:
            w = u["text"].lower().split()
            if len(w) >= 2 and w[0] not in ("a", "the", "in", "to", "of", "on", "at"):
                self.assertNotIn(w[-1], ("a", "an", "the"))

    def test_englische_ausloeser(self):
        p = Z.zusammenstellen(saetze(), FIGUREN)
        anims = {f["animation"] for e in p["einstellungen"] for f in e["figuren"] if f["rolle"] != "zuhoerer"}
        self.assertIn("haende_hoch_schock", anims)
        self.assertIn("kopfschuetteln", anims)
        self.assertNotIn("auto", {e["objekt"] for e in p["einstellungen"]})  # "careful" is not "car"

    def test_emotionen_englisch(self):
        self.assertEqual(Z.emotion_id("excited"), "aufgeregt")
        self.assertEqual(Z.emotion_id("Surprised"), "überrascht")

    def test_aussprache_wortfehler(self):
        from nexus3d.bibliothek import aussprache as A
        self.assertEqual(A.wer("I swear, that was insane", "I swear that was insane"), 0.0)
        self.assertAlmostEqual(A.wer("my life is over", "my wife is over"), 0.25)

    def test_stimmabgleich_nur_englisch(self):
        from nexus3d.bibliothek import stimmabgleich as S
        cfg = S.sprach_setup()
        self.assertEqual(cfg["language"], "English")
        self.assertEqual(cfg["custom"], ["Ryan", "Aiden"])
        self.assertTrue(cfg["text"].startswith("At our school"))

    def test_hoervergleich_auswahl(self):
        from nexus3d.bibliothek import hoervergleich_en as H
        k = [{"id": "en_custom_ryan_s11", "seed": 11, "datei": "a.mp3", "stufe": "tempo", "abstand": 1.4},
             {"id": "en_custom_ryan_s37", "seed": 37, "datei": "b.mp3", "stufe": "tempo", "abstand": 1.1},
             {"id": "en_design_teen_us_s11", "seed": 11, "datei": "c.mp3", "stufe": "tempo", "abstand": 0.9},
             {"id": "en_design_teen_us_s11", "seed": 11, "datei": "d.mp3", "stufe": "trocken", "abstand": 0.5}]
        w = H.auswaehlen(k, "tempo")
        self.assertEqual([(x["buchstabe"], x["datei"]) for x in w], [("A", "b.mp3"), ("C", "c.mp3")])


class TestWelt(unittest.TestCase):
    """One persistent city, four seasons, automatic season/weather/time/location choice, diversity."""

    def setUp(self):
        import json
        from nexus3d.welt import welt as W, diversitaet as D
        self.W, self.D = W, D
        with open(os.path.join(os.path.dirname(__file__), "..", "nexus3d", "welt", "beispiele_en.json"), encoding="utf-8") as f:
            self.g = json.load(f)["geschichten"]

    def test_stadt_und_saisons_vollstaendig(self):
        self.assertEqual(self.W.pruefen(), [])
        self.assertGreaterEqual(len(self.W.ORTE), 40)
        kategorien = {o["kategorie"] for o in self.W.ORTE.values()}
        self.assertTrue({"residential", "city", "entertainment", "nature", "travel", "school", "sports"} <= kategorien)
        self.assertEqual(self.W.SAISONEN["reihenfolge"], ["winter", "spring", "summer", "autumn"])

    def test_gleicher_ort_in_allen_saisons(self):
        varianten = [self.W.ort_in_saison("market_square", s) for s in self.W.SAISONEN["reihenfolge"]]
        for v in varianten:  # identity and layout stay
            self.assertEqual((v["id"], v["position"], v["district"]), (varianten[0]["id"], varianten[0]["position"], varianten[0]["district"]))
        self.assertEqual(len({v["vegetation"]["laubbaum"] for v in varianten}), 4)  # the season changes the look

    def test_saison_aus_geschichte(self):
        import datetime as dt
        erwartet = {"The Christmas Market Bet": "winter", "Pool Day Disaster": "summer", "The Haunted Leaf Pile": "autumn",
                    "Allergy Season Date": "spring", "Snow Day Business": "winter"}
        for g in self.g:
            p = self.W.szenenplan(g["saetze"], dt.date.fromisoformat(g["datum"]))
            if g["titel"] in erwartet:
                self.assertEqual(p["saison"], erwartet[g["titel"]], g["titel"])
        p = self.W.szenenplan(self.g[0]["saetze"], dt.date(2026, 12, 12))
        self.assertTrue(p["weihnachten"])
        self.assertIn("Christmas market stalls", p["szenen"][0]["dekoration"])
        p2 = self.W.szenenplan(self.g[6]["saetze"], dt.date(2027, 1, 15))   # winter, after Christmas
        self.assertEqual(p2["saison"], "winter")
        self.assertFalse(p2["weihnachten"])
        self.assertNotIn("Christmas market stalls", p2["szenen"][0]["dekoration"])

    def test_winter_ist_kein_standard(self):
        import datetime as dt
        ohne = [{"text": "I lost my keys again and had to climb through the window."}]
        self.assertEqual(self.W.szenenplan(ohne, dt.date(2026, 7, 1))["saison"], "summer")
        verlauf = [{"saison": "winter"}, {"saison": "winter"}, {"saison": "summer"}]
        self.assertEqual(self.W.waehle_saison(ohne[0]["text"], None, verlauf)[0], "spring")

    def test_orte_ohne_sprunghafte_wechsel(self):
        import datetime as dt
        for g in self.g:
            orte = self.W.szenenplan(g["saetze"], dt.date.fromisoformat(g["datum"]))["orte"]
            self.assertLessEqual(len(set(orte)), 2, g["titel"])

    def test_diversitaet(self):
        import datetime as dt
        verlauf = []
        for g in self.g:
            p = self.W.szenenplan(g["saetze"], dt.date.fromisoformat(g["datum"]), verlauf)
            verlauf.append({"titel": g["titel"], "themen": g["themen"], "orte": p["orte"], "saison": p["saison"],
                            "konflikt": g["konflikt"], "struktur": g["struktur"], "setpiece": g["setpiece"]})
        b = self.D.bericht(verlauf)
        self.assertLessEqual(b["schul_anteil"], self.D.SCHUL_MAX_ANTEIL)
        self.assertEqual(len(b["saisons"]), 4)
        self.assertGreaterEqual(len(b["distrikte"]), 5)
        schule = {"themen": ["school situations"], "orte": ["classroom", "classroom"], "saison": "autumn",
                  "konflikt": "temptation", "struktur": "setup-conflict-moral", "setpiece": "found phone"}
        punkte, gruende = self.D.bewerten(schule, verlauf + [verlauf[-1]])
        self.assertGreater(punkte, 2)
        self.assertTrue(any("school share" in x for x in gruende))
