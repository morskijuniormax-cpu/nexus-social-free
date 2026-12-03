import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np

from nexus3d.clips.library import TAKES


def _lib():
    return {f"{t}_{c}": {"datei": f"{t}_{c}.mp4", "take": t, "cam": c, "art": cam["art"], "ort": s["ort"],
                         "start": cam["nutzbar"][0], "nutzbar": list(cam["nutzbar"])}
            for t, s in TAKES.items() for c, cam in s["cams"].items()}


class StudioTest(unittest.TestCase):
    def test_szenen_lueckenlos_und_abwechselnd(self):
        from nexus.studio.szenen import plane
        zeiten, t = [], 0.15
        for i in range(22):
            zeiten.append({"text": "x " * 12, "t0": t, "t1": t + 3.3})
            t += 3.6
        shots = plane(zeiten, t + 0.5, _lib(), 7)
        self.assertAlmostEqual(shots[0]["t0"], 0.0)
        self.assertAlmostEqual(shots[-1]["t1"], round((t + 0.5) * 30) / 30, places=3)
        for a, b in zip(shots, shots[1:]):
            self.assertAlmostEqual(a["t1"], b["t0"], places=3)
            self.assertNotEqual(a["clip"], b["clip"])
        self.assertGreater(len({s["ort"] for s in shots}), 1)

    def test_dialog_skript_und_kamera_folgt_sprecher(self):
        from nexus.studio.skript import _normalisiere, pruefe
        from nexus.studio.szenen import plane
        rollen = ["erzaehler"] + ["robin", "kiki"] * 6 + ["erzaehler"]
        d = _normalisiere({"titel": "T", "zeilen": [{"sprecher": r, "ort": "kueche" if i < 7 else "wohnzimmer",
                                                      "text": "Ein Satz mit genau zwölf Wörtern über das Thema heute hier und dort."}
                                                     for i, r in enumerate(rollen)]})
        self.assertEqual(d["sprecher"], rollen)
        self.assertFalse([f for f in pruefe(d, "") if "spricht nur" in f or "erzaehler" in f])
        zeiten, t = [], 0.15
        for txt, r, o in zip(d["saetze"], d["sprecher"], d["orte"]):
            zeiten.append({"text": txt, "sprecher": r, "ort": o, "t0": t, "t1": t + 4.0})
            t += 4.3
        shots = plane(zeiten, t + 0.5, _lib(), 3)
        for s in shots[1:]:
            if s["sprecher"] == "robin" and s["art"] not in ("mensch", "zweier", "totale"):
                self.fail(s)
            if s["sprecher"] == "kiki" and s["art"] not in ("katze", "zweier", "totale"):
                self.fail(s)
        self.assertEqual(shots[0]["ort"], "Küche")
        self.assertEqual(shots[-1]["ort"], "Wohnzimmer")

    def test_untertitel(self):
        from nexus.studio.untertitel import baue
        ass, n = baue([{"text": "Der Emu-Krieg begann im Jahr 1932 in Australien.", "t0": 0.2, "t1": 3.0}], "Titel", ["Emu-Krieg"])
        self.assertIn("PlayResX: 1080", ass)
        self.assertGreaterEqual(n, 2)
        self.assertIn("&H0000E1FF&", ass)  # Schlüsselwort hervorgehoben

    def test_themenwahl_ohne_wiederholung(self):
        os.environ["NEXUS_STUDIO_DATA"] = tempfile.mkdtemp()
        import importlib
        import nexus.studio.config as C
        importlib.reload(C)
        import nexus.studio.produktion as P
        importlib.reload(P)
        C.ensure_dirs()
        gesehen, kats = set(), []
        for _ in range(12):
            t, k = P.thema_waehlen(gesehen)
            self.assertNotIn(t, gesehen)
            gesehen.add(t)
            P.historie_eintragen(t, k)
            kats.append(k)
        self.assertGreaterEqual(len(set(kats)), 4)

    def test_stimme_konfiguration_fest(self):
        from nexus.studio.config import ROOT, stimme
        c = stimme()
        self.assertEqual(c["engine"], "qwen3-tts")
        self.assertTrue(c["revision"])
        self.assertEqual(len(c["referenz_quelle"]["sha256"]), 64)

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg fehlt")
    def test_ende_zu_ende_mit_testbildern(self):
        """Schnitt + Untertitel + Musik + Export + QC mit Testclips und Test-Audio (ohne LLM/TTS)."""
        d = Path(tempfile.mkdtemp())
        os.environ["NEXUS_STUDIO_DATA"], os.environ["NEXUS_CLIPS"] = str(d / "data"), str(d / "clips")
        import importlib
        import nexus.studio.config as C
        importlib.reload(C)
        import nexus.studio.produktion as P
        importlib.reload(P)
        (d / "clips").mkdir()
        lib = _lib()
        for n, c in lib.items():
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                            f"testsrc2=s=1080x1920:r=30:d={(c['nutzbar'][1] - c['nutzbar'][0]) / 30}", "-c:v", "libx264",
                            "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(d / "clips" / c["datei"])], check=True)
        (d / "clips" / "clips.json").write_text(json.dumps({"clips": lib}))
        jd = P.job_anlegen("Emu-Krieg", "Geschichte")
        saetze = [f"Im Jahr 1932 kämpften Soldaten gegen Emus, das ist Satz Nummer {i}." for i in range(15)]
        (jd / "skript.json").write_text(json.dumps({"titel": "Der Emu-Krieg", "saetze": saetze, "schluesselwoerter": ["Emus"]}))
        res = [(0.1 * np.sin(np.arange(int(len(s) / 14.5 * 44100)) * 0.03)).astype(np.float32) for s in saetze]
        np.savez(jd / "stimme_teil_0.npz", *res)
        (jd / "stimme_teil_0.json").write_text(json.dumps({"teil": 0, "neu_generiert": [], "stimme": "test"}))
        # 3D-Bild wie aus den Welt-Runnern: je Zeile ein Clip + Plan
        (jd / "welt").mkdir()
        plan = []
        for i, s in enumerate(saetze):
            dur = round(len(s) / 14.5 + 0.9, 2)
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"testsrc2=s=720x1280:r=30:d={dur}",
                            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(jd / "welt" / f"zeile_{i:03d}.mp4")],
                           check=True)
            plan.append({"dauer": dur, "ort": "stadt"})
        (jd / "welt_plan.json").write_text(json.dumps(plan))
        # fehlt ein Zeilenclip, darf das Video NICHT als fertig gelten (Lauf 7)
        weg = jd / "welt" / "zeile_005.mp4"
        weg.rename(jd / "zeile_005.bak")
        with self.assertRaisesRegex(RuntimeError, "Bild unvollständig"):
            P.phase_fertig(jd)
        self.assertFalse(list((d / "data").rglob("fertig/*.mp4")))
        (jd / "zeile_005.bak").rename(weg)
        j = P.phase_fertig(jd)
        self.assertEqual(j["zustand"], "fertig", json.dumps(json.loads((jd / "qualitaet.json").read_text()), indent=1))
        self.assertGreaterEqual(j["dauer_video_s"], 61)


if __name__ == "__main__":
    unittest.main()
