import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nexus.story import GENRES, SECTIONS, generate_story  # noqa: E402
from nexus.story_kurz import generate_short_story  # noqa: E402
from nexus.video import _chunks, build_ass  # noqa: E402


class StoryTest(unittest.TestCase):
    def test_reproducible(self):
        self.assertEqual(generate_story("2026-01-01#1").text, generate_story("2026-01-01#1").text)

    def test_long_story_structure_and_length(self):
        texts = set()
        for i in range(300):
            s = generate_story(f"seed{i}")
            texts.add(s.text)
            # Hook, Aufbau, Spannung, Wendung, Abschluss – in dieser Reihenfolge
            self.assertEqual([k for k, _ in s.sections], SECTIONS)
            self.assertTrue(all(part for _, part in s.sections))
            # ca. 140–230 Wörter ≈ 60–90 Sekunden Sprechzeit
            self.assertTrue(140 <= s.words <= 230, (s.title, s.words))
            self.assertNotIn("{", s.text)
            self.assertTrue(s.slug)
        self.assertGreater(len(texts), 200)

    def test_all_genres_reachable(self):
        for g in GENRES:
            self.assertEqual(generate_story("g", g).genre, g)

    def test_short_story_still_available(self):
        s = generate_short_story("kurz")
        self.assertTrue(40 <= s.words <= 160)
        self.assertEqual(s.sections[0][0], "hook")

    def test_subtitles(self):
        s = generate_story("x")
        timings = [(i * 2.0, i * 2.0 + 1.8) for i in range(len(s.sentences))]
        ass = build_ass(s, timings, 80.0, [("hook", 0, 5), ("wendung", 5, 80)])
        self.assertIn("PlayResX: 1080", ass)
        self.assertIn("PlayResY: 1920", ass)
        self.assertIn("\\k", ass)          # Karaoke-Hervorhebung Wort für Wort
        self.assertIn(",Big,", ass)         # größere Untertitel in der Wendung
        chunks = _chunks("eins zwei drei vier fünf sechs sieben acht neun zehn elf")
        self.assertTrue(all(len(c.split()) <= 6 for c in chunks))
        self.assertEqual(" ".join(chunks).split(), "eins zwei drei vier fünf sechs sieben acht neun zehn elf".split())


if __name__ == "__main__":
    unittest.main()
