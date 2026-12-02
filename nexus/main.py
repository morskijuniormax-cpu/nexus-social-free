"""NEXUS SOCIAL FREE – erzeugt tägliche Hochformat-Storyvideos.

Es wird NICHTS veröffentlicht. Die Videos landen nur im Ausgabeordner
(in GitHub Actions als Artefakt) und warten auf deine manuelle Freigabe.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import shutil
import sys
from pathlib import Path

from .story import GENRES, generate_story
from .story_kurz import generate_short_story
from .tts import get_tts
from .video import compose, synthesize

VERSION = "0.2"


def _seed_int(text: str) -> int:
    return int(hashlib.sha1(text.encode()).hexdigest()[:8], 16)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="NEXUS SOCIAL FREE – Videoautomatisierung")
    ap.add_argument("--count", type=int, default=1, help="Anzahl Videos (1–10)")
    ap.add_argument("--out", default="output", help="Ausgabeordner")
    ap.add_argument("--date", default=dt.date.today().isoformat(), help="Seed-Datum YYYY-MM-DD")
    ap.add_argument("--engine", default="auto", choices=["auto", "piper", "espeak", "test"])
    ap.add_argument("--piper-model", default="voices/de_DE-thorsten-medium.onnx")
    ap.add_argument("--laenge", default="lang", choices=["lang", "kurz"],
                    help="lang = 60–90 s (Standard), kurz = ca. 25–30 s (Version 0.1)")
    ap.add_argument("--genre", default=None, help=f"optional: {', '.join(GENRES)}")
    ap.add_argument("--min-sek", type=float, default=60.0, help="Mindestlänge (nur lang)")
    ap.add_argument("--max-sek", type=float, default=90.0, help="Höchstlänge (nur lang)")
    a = ap.parse_args(argv)

    count = max(1, min(10, a.count))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    tts = get_tts(a.engine if a.engine != "espeak" else "espeak-only", a.piper_model)
    print(f"[nexus] Version {VERSION} · Stimme: {tts.name} · {count} Video(s) · "
          f"Länge: {a.laenge} · Datum {a.date}")

    genres = [a.genre] if a.genre else None
    results, used = [], set()
    for i in range(1, count + 1):
        best = None  # (abweichung, story, speech, work)
        for attempt in range(8):
            key = f"{a.date}#{i}#{attempt}"
            if a.laenge == "kurz":
                story = generate_short_story(key)
            else:
                # Genres über den Tag verteilen, damit nicht zweimal dasselbe kommt
                g = genres[0] if genres else GENRES[(_seed_int(a.date) + i) % len(GENRES)]
                story = generate_story(key, g if attempt < 4 else None)
            if story.title in used:
                continue
            work = out / ".work" / f"{i:02d}-{attempt}"
            sp = synthesize(story, tts, work)
            if a.laenge == "kurz":
                best = (0, story, sp, work)
                break
            dev = max(0.0, a.min_sek - sp.total, sp.total - a.max_sek)
            print(f"[nexus]   Versuch {attempt + 1}: {story.title} · {sp.total:.1f} s")
            if best is None or dev < best[0]:
                best = (dev, story, sp, work)
            if dev == 0:
                break
        _, story, sp, work = best
        if best[0] > 0:
            print(f"::warning::Video {i}: Länge {sp.total:.1f} s liegt außerhalb "
                  f"{a.min_sek:.0f}–{a.max_sek:.0f} s (bester Versuch wird verwendet)")
        used.add(story.title)
        base = f"{a.date}_{i:02d}_{story.slug}"
        mp4 = out / f"{base}.mp4"
        print(f"[nexus] ({i}/{count}) {story.genre}: {story.title} – rendere Video …")
        info = compose(story, sp, work, mp4, seed=_seed_int(base))
        meta = {
            "file": mp4.name, "title": story.title, "genre": story.genre,
            "text": story.text, "abschnitte": {k: " ".join(v) for k, v in story.sections},
            "words": story.words, "hashtags": story.hashtags, "voice": tts.name,
            "version": VERSION, "status": "ENTWURF – wartet auf manuelle Freigabe", **info,
        }
        (out / f"{base}.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), "utf-8")
        (out / f"{base}.txt").write_text(
            f"{story.title}\n\n{story.text}\n\n{' '.join(story.hashtags)}\n", "utf-8")
        results.append(meta)
        print(f"[nexus]   -> {mp4} ({info['duration_s']} s)")

    shutil.rmtree(out / ".work", ignore_errors=True)
    (out / "uebersicht.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), "utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
