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
WOERTER = (190, 260)      # Skriptlänge. Gemessen (Lauf 3, Dialog): 162 Wörter → 53,6 s Sprache ≈ 3,0 Wörter/s
SATZ_PAUSE = 0.2          # Pause, wenn dieselbe Figur die Stimmung wechselt (s); innerhalb eines Beitrags: keine
WECHSEL_PAUSE = 0.32      # Pause bei Sprecherwechsel (schneller, natürlicher Dialog; vorher 0,6 s)


def stimme() -> dict:
    """Die eine feste Stimme für alle Videos (stimme.json). Wird nie automatisch gewechselt."""
    return json.loads((PKG / "stimme.json").read_text())


def themen() -> dict:
    return json.loads((PKG / "themen.json").read_text())


def tagesplan() -> dict:
    """Automatische Tagesplanung (tagesplan.json): wie viele Videos der tägliche Lauf erzeugt."""
    p = PKG / "tagesplan.json"
    d = json.loads(p.read_text()) if p.exists() else {}
    d.setdefault("aktiv", False)
    d["videos_pro_tag"] = max(0, min(20, int(d.get("videos_pro_tag", 3))))
    return d


def ensure_dirs():
    for d in ("warteschlange", "jobs", "fertig", "abgelehnt"):
        (DATA / d).mkdir(parents=True, exist_ok=True)
    return DATA
