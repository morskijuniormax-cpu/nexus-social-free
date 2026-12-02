"""NEXUS SOCIAL FREE 0.1 – erzeugt tägliche Hochformat-Storyvideos.

Es wird NICHTS veröffentlicht. Die Videos landen nur im Ausgabeordner
(in GitHub Actions als Artefakt) und warten auf deine manuelle Freigabe.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
import sys
from pathlib import Path

from .story import generate_story
from .tts import get_tts
from .video import render

VERSION = "0.1"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="NEXUS SOCIAL FREE – Videoautomatisierung")
    ap.add_argument("--count", type=int, default=1, help="Anzahl Videos (1–10)")
    ap.add_argument("--out", default="output", help="Ausgabeordner")
    ap.add_argument("--date", default=dt.date.today().isoformat(), help="Seed-Datum YYYY-MM-DD")
    ap.add_argument("--engine", default="auto", choices=["auto", "piper", "espeak", "test"])
    ap.add_argument("--piper-model", default="voices/de_DE-thorsten-medium.onnx")
    a = ap.parse_args(argv)

    count = max(1, min(10, a.count))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    tts = get_tts(a.engine if a.engine != "espeak" else "espeak-only", a.piper_model)
    print(f"[nexus] Version {VERSION} · Stimme: {tts.name} · {count} Video(s) · Datum {a.date}")

    results, used = [], set()
    for i in range(1, count + 1):
        k = 0
        while True:  # keine doppelten Titel am selben Tag
            story = generate_story(f"{a.date}#{i}#{k}")
            if story.title not in used:
                break
            k += 1
        used.add(story.title)
        base = f"{a.date}_{i:02d}_{story.slug}"
        mp4 = out / f"{base}.mp4"
        work = out / ".work" / base
        print(f"[nexus] ({i}/{count}) {story.genre}: {story.title}")
        info = render(story, tts, work, mp4)
        meta = {
            "file": mp4.name, "title": story.title, "genre": story.genre,
            "text": story.text, "hashtags": story.hashtags, "voice": tts.name,
            "status": "ENTWURF – wartet auf manuelle Freigabe", **info,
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
