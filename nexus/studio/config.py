"""Zentrale Einstellungen. Alles Veränderliche liegt in JSON-Dateien neben dem Code."""
from __future__ import annotations

import json
import os
from pathlib import Path

PKG = Path(__file__).resolve().parent
ROOT = PKG.parents[1]
DATA = Path(os.environ.get("NEXUS_STUDIO_DATA", ROOT / "studio_data"))
CLIPS = Path(os.environ.get("NEXUS_CLIPS", ROOT / "clips"))
LLM_URL = os.environ.get("NEXUS_LLM_URL", "http://127.0.0.1:8080")

W, H, FPS = 1080, 1920, 30
MIN_SEK = 61.0            # harte Untergrenze: kürzere Videos werden abgelehnt
ZIEL_SEK = (70.0, 90.0)   # Standardlänge
WOERTER = (175, 240)      # Skriptlänge (gemessen: ~2,4 Wörter/s gesprochen)
SATZ_PAUSE = 0.28         # Pause zwischen Sätzen (s)


def stimme() -> dict:
    """Die eine feste Stimme für alle Videos (stimme.json). Wird nie automatisch gewechselt."""
    return json.loads((PKG / "stimme.json").read_text())


def themen() -> dict:
    return json.loads((PKG / "themen.json").read_text())


def ensure_dirs():
    for d in ("warteschlange", "jobs", "fertig", "abgelehnt"):
        (DATA / d).mkdir(parents=True, exist_ok=True)
    return DATA
