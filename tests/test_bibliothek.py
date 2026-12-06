"""Tests für die Referenzbibliothek (nexus3d/bibliothek): Kataloge stimmig, Zusammenstellung deterministisch
und nah an den Zielwerten der Stilprofile."""
import os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from nexus3d.bibliothek import zusammenstellen as Z

FIGUREN = {
    "nex": {"name": "Nex"}, "robin": {"name": "Robin"}, "mia": {"name": "Mia"}, "jonas": {"name": "Jonas"},
}
ZEILEN = [
    ("erzaehler", "neutral", "schulhof", "Robin hat auf dem Schulhof ein Handy gefunden – und alle drehen durch!"),
    ("robin", "aufgeregt", "schulhof", "Boah, schaut mal, was ich gefunden habe! Da sind alle Lösungen drauf!"),
    ("nex", "neutral", "schulhof", "Digga, das ist ja krass. Was machen wir jetzt damit?"),
    ("jonas", "nachdenklich", "schulhof", "Das könnte uns helfen, aber wir sollten vorsichtig sein, Leute."),
    ("mia", "genervt", "schulhof", "Nein, auf keinen Fall. Das ist Betrug, und das wisst ihr auch."),
    ("robin", "ängstlich", "schulhof", "Vielleicht hat jemand es verloren? Soll ich das Handy abgeben?"),
    ("nex", "stolz", "klassenzimmer", "Okay, hört zu. Wir gehen jetzt zum Lehrer und geben es ab."),
    ("jonas", "überrascht", "klassenzimmer", "Was? Ernsthaft, Bruder? Die Chance kommt nie wieder!"),
    ("mia", "fröhlich", "klassenzimmer", "Danke, Nex. Ich wusste, dass du das Richtige tust."),
    ("erzaehler", "lustig", "klassenzimmer", "Aber dann stellte sich heraus: Das Handy gehörte Jonas selbst. Was hättet ihr getan?"),
]


def saetze():
    out, t = [], 0.2
    for sp, emo, ort, txt in ZEILEN:
        d = 0.36 * len(txt.split()) + 0.3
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
        # "Nein, auf keinen Fall" -> Kopfschütteln bei Mia
        mia = [f for e in es if e["satz"] == 4 for f in e["figuren"] if f["figur"] == "mia" and f["rolle"] == "sprecher"]
        self.assertTrue(any(f["animation"] == "kopfschuetteln" for f in mia))
        # "Wir gehen jetzt" -> Gehen kommt vor
        self.assertTrue(any(f["animation"] == "gehen" for e in es if e["satz"] == 6 for f in e["figuren"]))

    def test_ton(self):
        p = Z.zusammenstellen(saetze(), FIGUREN)
        arten = {g["geraeusch"] for g in p["geraeusche"]}
        self.assertIn("whoosh", arten)
        self.assertTrue(all(p["atmosphaere"][w] for w in p["welten"]))
        self.assertEqual(len(p["stimmen"]), len(ZEILEN))
        self.assertIn("aufgeregt", p["stimmen"][1]["instruct"])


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
        a = U.ass(p["untertitel"], "nexus_schnell")
        zeilen = [z for z in a.splitlines() if z.startswith("Dialogue:")]
        self.assertEqual(len(zeilen), len(p["untertitel"]))
        self.assertIn("PlayResY: 1920", a)
        self.assertTrue(any("\\frz" in z for z in zeilen))  # betonte Wörter schräg
        b = U.ass(p["untertitel"], "nexus_welt")
        self.assertIn("&H001EEDE8", b)  # gelb (232,237,30) als ASS-Farbe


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


class TestSprachen(unittest.TestCase):
    """Sprachumschaltung: Deutsch unverändert, Englisch zusätzlich, gleiches Bild in beiden Sprachen."""

    def setUp(self):
        import json
        from nexus3d.bibliothek import sprache as SP
        self.SP = SP
        pfad = os.path.join(os.path.dirname(__file__), "..", "nexus3d", "bibliothek", "beispiele", "handy_zweisprachig.json")
        with open(pfad, encoding="utf-8") as f:
            self.d = json.load(f)["saetze"]

    def test_deutsch_unveraendert(self):
        alt = Z.zusammenstellen(saetze(), FIGUREN)
        de = Z.zusammenstellen(self.d, FIGUREN, sprache="de")
        self.assertEqual(alt["einstellungen"], de["einstellungen"])
        self.assertEqual(alt["untertitel"], de["untertitel"])

    def test_gleiches_bild_in_beiden_sprachen(self):
        de = Z.zusammenstellen(self.d, FIGUREN, sprache="de")
        en = Z.zusammenstellen(self.d, FIGUREN, sprache="en")
        self.assertEqual(Z.bildfolge(de), Z.bildfolge(en))
        self.assertEqual(de["besetzung"], en["besetzung"])
        self.assertEqual(de["musikbett"], en["musikbett"])
        # Zeiten folgen der englischen Aufnahme, Einstellungen lückenlos und positiv
        for a, b in zip(en["einstellungen"], en["einstellungen"][1:]):
            self.assertAlmostEqual(a["t1"], b["t0"], places=3)
        self.assertGreater(min(e["dauer"] for e in en["einstellungen"]), 0.3)

    def test_englische_untertitel_und_stimme(self):
        en = Z.zusammenstellen(self.d, FIGUREN, sprache="en")
        text = " ".join(u["text"] for u in en["untertitel"]).lower()
        for wort in ("schulhof", "digga", "krass", "handy", "ä", "ö", "ü"):
            self.assertNotIn(wort, text)
        self.assertIn("bro", text)
        self.assertTrue(all(len(u["text"].split()) <= 2 for u in en["untertitel"]))
        # kein Artikel allein am Ende einer Einblendung, wenn noch ein Wort folgt
        for u in en["untertitel"][:-1]:
            w = u["text"].lower().split()
            if len(w) == 2 and w[0] not in ("a", "the", "in", "to"):
                self.assertNotIn(w[-1], ("a", "an", "the"))
        st = en["stimmen"][1]
        self.assertEqual(st["sprache"], "en")
        self.assertEqual(st["instruct"], "super excited, fast, high voice")
        self.assertEqual(self.SP.uebertragungs_pruefung(self.d, "en"), [])

    def test_fehlende_sprache_meldet_fehler(self):
        nur_de = [dict(s, texte={"de": s["texte"]["de"]}) for s in self.d]
        with self.assertRaises(ValueError):
            Z.zusammenstellen(nur_de, FIGUREN, sprache="en")
        with self.assertRaises(ValueError):
            Z.zusammenstellen(self.d, FIGUREN, sprache="fr")

    def test_englisch_ohne_deutsches_vorbild(self):
        nur_en = [{"text_en": s["texte"]["en"], "t0_en": s["zeiten"]["en"][0], "t1_en": s["zeiten"]["en"][1],
                   "sprecher": s["sprecher"], "emotion": s["emotion"], "ort": s["ort"]} for s in self.d]
        p = Z.zusammenstellen(nur_en, FIGUREN, sprache="en")
        anims = {f["animation"] for e in p["einstellungen"] for f in e["figuren"] if f["rolle"] != "zuhoerer"}
        self.assertIn("haende_hoch_schock", anims)   # "Whoa", "insane"
        self.assertIn("kopfschuetteln", anims)       # "Nope, no way"
        objekte = {e["objekt"] for e in p["einstellungen"]}
        self.assertIn("handy", objekte)
        self.assertNotIn("auto", objekte)            # "careful" darf nicht als "car" zählen

    def test_pruefung_und_redewendungen(self):
        schlecht = [{"texte": {"en": "Digga, that's krass."}}]
        self.assertTrue(any("digga" in h for h in self.SP.uebertragungs_pruefung(schlecht, "en")))
        v = self.SP.redewendung_vorschlag("Digga, das ist krass. Ich so: Wie bitte?!")
        self.assertEqual(v["digga"], "bro")
        self.assertEqual(v["ich so:"], "and I'm like:")

    def test_sprachgebundene_geraeusche(self):
        from nexus3d.bibliothek import klang as K
        self.assertEqual(self.SP.geraeusch_fuer("glocke_schule", "en"), "glocke_schule_us")
        self.assertEqual(self.SP.geraeusch_fuer("glocke_schule", "de"), "glocke_schule")
        self.assertIn("glocke_schule_us", K.GERAEUSCHE)
        self.assertEqual(self.SP.lautmalerei("aufprall", "en"), "BAM")

    def test_aussprache_wortfehler(self):
        from nexus3d.bibliothek import aussprache as A
        self.assertEqual(A.wer("I swear, that was insane", "I swear that was insane"), 0.0)
        self.assertAlmostEqual(A.wer("my life is over", "my wife is over"), 0.25)

    def test_stimmabgleich_englisch(self):
        from nexus3d.bibliothek import stimmabgleich as S
        cfg = S.sprach_setup("en")
        self.assertEqual(cfg["language"], "English")
        self.assertEqual(cfg["custom"], ["Ryan", "Aiden"])
        self.assertEqual(S.sprach_setup("de")["text"], S.TEXT)
