"""Tests für NEXUS 3D (Planer, Animation, Kamera, Untertitel). Brauchen numpy + ffmpeg;
fehlt etwas, werden sie übersprungen (der tägliche 2D-Workflow installiert kein numpy)."""
import importlib.util
import json
import py_compile
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
HAVE = importlib.util.find_spec("numpy") is not None and shutil.which("ffmpeg") is not None


@unittest.skipUnless(HAVE, "numpy/ffmpeg fehlen")
class Nexus3DPlanTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from nexus3d.plan import plan
        cls.tmp = tempfile.TemporaryDirectory()
        cls.tl = plan("die_sosse_am_mund", Path(cls.tmp.name), Path(cls.tmp.name) / "voices", engine="test")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_two_distinct_characters(self):
        ch = self.tl["characters"]
        self.assertEqual(set(ch), {"cat_max", "cat_luna"})
        a, b = ch["cat_max"]["def"], ch["cat_luna"]["def"]
        self.assertNotEqual(a["fur"]["base"], b["fur"]["base"])
        self.assertNotEqual(a["voice"]["voice_id"], b["voice"]["voice_id"])
        self.assertNotEqual(a["voice"]["model"], b["voice"]["model"])

    def test_two_scenes_and_real_dialogue(self):
        self.assertEqual([s["location"] for s in self.tl["scenes"]], ["kitchen_day", "living_evening"])
        speakers = [d["speaker"] for d in self.tl["dialogue"]]
        self.assertGreaterEqual(len(speakers), 6)
        self.assertTrue(any(a != b for a, b in zip(speakers, speakers[1:])))   # echter Wechsel

    def test_channels_complete_and_moving(self):
        n = self.tl["frames"]
        mx = self.tl["characters"]["cat_max"]["channels"]
        for c, vals in mx.items():
            self.assertEqual(len(vals), n, c)
        self.assertGreater(max(mx["x"]) - min(mx["x"]), 2.0)            # Max läuft durch den Raum
        self.assertGreater(max(mx["mouth_open"]), 0.3)                   # Mund bewegt sich beim Sprechen
        self.assertLess(min(mx["eye_open"]), 0.3)                        # Blinzeln
        self.assertGreater(max(mx["brow_angle"]), 15)                    # wütende Brauen

    def test_lipsync_only_while_talking(self):
        d = next(x for x in self.tl["dialogue"] if x["speaker"] == "cat_luna")
        f0 = int(d["t"] * self.tl["fps"])
        mouth = self.tl["characters"]["cat_max"]["channels"]["mouth_open"]
        self.assertLess(max(mouth[f0 + 3:f0 + 20]), 0.05)               # Max schweigt, während Luna spricht

    def test_camera_variety_and_framing(self):
        kinds = {s["kind"] for s in self.tl["shots"]}
        for k in ("establish", "ots", "close", "two", "wide"):
            self.assertIn(k, kinds)
        self.assertEqual(self.tl["warnings"], [])
        self.assertEqual(self.tl["shots"][0]["f0"], 0)

    def test_props_and_subtitles(self):
        self.assertIn([False], [[v for _, v in self.tl["props"]["sauce"]][-1:]])
        ass = (Path(self.tmp.name) / "subs.ass").read_text(encoding="utf-8")
        self.assertIn("MAX", ass)
        self.assertIn("LUNA", ass)
        self.assertIn("\\k", ass)
        self.assertTrue((Path(self.tmp.name) / "mix.wav").stat().st_size > 100000)


class BlenderScriptTest(unittest.TestCase):
    def test_compiles(self):
        py_compile.compile(str(ROOT / "nexus3d" / "blender" / "render_scene.py"), doraise=True)

    def test_story_library_valid(self):
        for p in (ROOT / "nexus3d" / "library").rglob("*.json"):
            json.loads(p.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
