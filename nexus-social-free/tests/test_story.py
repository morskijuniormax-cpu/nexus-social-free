import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nexus.story import generate_story  # noqa: E402
from nexus.video import build_ass, _chunks  # noqa: E402


class StoryTest(unittest.TestCase):
    def test_reproducible(self):
        self.assertEqual(generate_story("2026-01-01#1").text, generate_story("2026-01-01#1").text)

    def test_variety_and_length(self):
        texts = {generate_story(f"seed{i}").text for i in range(200)}
        self.assertGreater(len(texts), 150)
        for i in range(200):
            s = generate_story(f"seed{i}")
            words = len(s.text.split())
            self.assertTrue(40 <= words <= 160, (s.title, words))
            self.assertTrue(s.slug)

    def test_subtitles(self):
        s = generate_story("x")
        timings = [(i * 2.0, i * 2.0 + 1.8) for i in range(len(s.sentences))]
        ass = build_ass(s, timings, 20.0)
        self.assertIn("PlayResX: 1080", ass)
        self.assertIn("PlayResY: 1920", ass)
        self.assertTrue(all(len(c.split()) <= 6 for c in _chunks("eins zwei drei vier fünf sechs sieben acht neun zehn elf")))


if __name__ == "__main__":
    unittest.main()
