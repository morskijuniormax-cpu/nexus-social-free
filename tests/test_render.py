import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nexus.story_kurz import generate_short_story
from nexus.tts import TestTTS
from nexus.video import render


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg/ffprobe not installed")
class RenderSmokeTest(unittest.TestCase):
    def test_creates_vertical_mp4_with_scenes(self):
        # Kurze Story, damit der Test schnell bleibt – nutzt dieselbe Szenen-Pipeline
        story = generate_short_story("nexus-render-smoke-test")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / "smoke.mp4"
            info = render(story, TestTTS(), root / "work", out)
            self.assertTrue(out.exists())
            self.assertEqual(info["width"], 1080)
            self.assertEqual(info["height"], 1920)
            self.assertGreater(info["duration_s"], 5)
            self.assertEqual([s["abschnitt"] for s in info["scenes"]],
                             ["hook", "aufbau", "spannung", "wendung", "abschluss"])


if __name__ == "__main__":
    unittest.main()
