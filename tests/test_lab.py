"""Tests für das Lab (ohne Blender/Netz): Auswertung, Hochrechnung, Link-Erkennung, Skript-Syntax."""
import json
import py_compile
import shutil
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

try:
    import numpy  # noqa: F401
    from PIL import Image
    HAVE_IMG = True
except Exception:  # noqa: BLE001
    HAVE_IMG = False


class LabBasics(unittest.TestCase):
    def test_scripts_compile(self):
        for f in ("scene.py", "bench.py", "assets.py", "voice_probe.py", "__main__.py"):
            py_compile.compile(str(ROOT / "nexus3d" / "lab" / f), doraise=True)

    def test_projection(self):
        from nexus3d.lab.bench import projection
        p = projection(4.0, 60, runners=20)
        self.assertAlmostEqual(p["61s"], round((1830 * 4 / 20 + 60) / 60, 1))
        self.assertGreater(p["75s"], p["61s"])

    def test_oga_links(self):
        from nexus3d.lab.assets import oga_file_links
        html = '<a href="https://opengameart.org/sites/default/files/CatPilot.blend">x</a>' \
               '<a href="/sites/default/files/Animal%20Pack%20Vol.2%20by%20%40Quaternius.zip">y</a>'
        links = oga_file_links(html)
        self.assertIn("CatPilot.blend", links)
        self.assertIn("Animal Pack Vol.2 by @Quaternius.zip", links)

    def test_assets_pinned_and_cc0(self):
        from nexus3d.lab.assets import KAYKIT, OGA
        for spec in KAYKIT.values():
            self.assertEqual(len(spec["commit"]), 40)
            self.assertIn("CC0", spec["license"])
        for spec in OGA.values():
            self.assertIn("CC0", spec["license"])


@unittest.skipUnless(HAVE_IMG and shutil.which("ffmpeg"), "numpy/Pillow/ffmpeg fehlen")
class LabEvaluate(unittest.TestCase):
    def test_evaluate_partial(self):
        from nexus3d.lab.bench import evaluate
        with tempfile.TemporaryDirectory() as td:
            fr = Path(td) / "frames"
            for eng, col in (("CYCLES", (200, 120, 60)), ("EEVEE", (190, 125, 70)), ("WORKBENCH", (150, 150, 150))):
                (fr / eng).mkdir(parents=True)
                times = {}
                for f in (0, 150, 299):
                    Image.new("RGB", (108, 192), col).save(fr / eng / f"f_{f:05d}.jpg")
                    times[str(f)] = 2.0 if f else 5.0
                (fr / f"report_{eng}_0.json").write_text(json.dumps(
                    {"engine": eng, "res": "108x192", "samples": 4, "frames": times, "setup_s": 10, "total_s": 19, "ok": True}))
            rep = evaluate(fr, Path(td) / "out")
            self.assertEqual(rep["engines"]["CYCLES"]["frames_rendered"], 3)
            self.assertEqual(rep["engines"]["EEVEE"]["s_per_frame_steady"]["median"], 2.0)
            self.assertTrue((Path(td) / "out" / "vergleich_renderer.jpg").exists())
            self.assertIn("EEVEE", rep["vergleich"]["ssim_zu_cycles"])
            self.assertNotIn("mp4", rep["engines"]["CYCLES"])  # nur 3 von 300 Bildern


if __name__ == "__main__":
    unittest.main()
