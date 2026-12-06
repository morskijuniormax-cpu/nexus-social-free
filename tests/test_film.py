"""Regression tests for the film logic (no Blender needed)."""
import json
import math
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from nexus3d.film import filmlogik as FL  # noqa: E402


def _zeilen(film):
    t, out = 0.45, []
    for z in film["zeilen"]:
        n = len(z["text"].split())
        d = 0.28 * n
        out.append(dict(id=z["id"], sprecher=z["sprecher"], emotion=z.get("emotion"), text=z["text"], t0=t, t1=t + d,
                        woerter=[], mund=[]))
        t += d + 0.32 + z.get("pause_danach", 0)
    return {"zeilen": out, "dauer_s": t + 1.4}


class TestFilmLogik(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        film = json.load(open(os.path.join(ROOT, "nexus3d/film/snowman_alibi.json"), encoding="utf-8"))
        cls.f = FL.Film(film, _zeilen(film))

    def test_kein_teleport_beim_gehen(self):
        # full render v2 showed a 0.36 m jump at the start of the slow-down of every walk
        for k, wege in self.f.wege.items():
            for w in wege:
                t, last = w["t0"], None
                while t < w["t1"] + 0.3:
                    p = self.f.pos(k, t)
                    if last is not None:
                        self.assertLess(math.dist(p, last) * 96, FL.GEH_TEMPO * 1.25, (k, round(t, 2)))
                    last, t = p, t + 1 / 96

    def test_kamera_springt_nicht_innerhalb_eines_shots(self):
        prev = None
        for i in range(int(self.f.dauer * 24)):
            t = i / 24
            pos, _, _ = self.f.kamera(t)
            s = self.f.shot_bei(t)
            if prev and prev[0] is s:
                self.assertLess(math.dist(prev[1], pos), 0.25, (round(t, 2), s["typ"]))
            prev = (s, pos)


if __name__ == "__main__":
    unittest.main()
