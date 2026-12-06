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
