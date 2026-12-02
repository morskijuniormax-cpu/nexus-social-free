"""Recherche über die öffentliche Wikipedia-API (deutsch). Text dient nur als Faktenbasis, das Skript formuliert neu."""
from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request

API = "https://de.wikipedia.org/w/api.php"
UA = {"User-Agent": "nexus-social-free/0.4 (Wissensvideos; https://github.com/morskijuniormax-cpu/nexus-social-free)"}


def _get(params: dict) -> dict:
    url = API + "?" + urllib.parse.urlencode({**params, "format": "json", "formatversion": "2"})
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return json.loads(r.read().decode())


def recherche(thema: str, max_zeichen: int = 6000) -> dict:
    s = _get({"action": "query", "list": "search", "srsearch": thema, "srlimit": 3})
    hits = s.get("query", {}).get("search", [])
    if not hits:
        raise RuntimeError(f"Kein Wikipedia-Artikel zu '{thema}' gefunden")
    title = hits[0]["title"]
    p = _get({"action": "query", "prop": "extracts|info", "explaintext": 1, "exsectionformat": "plain",
              "redirects": 1, "inprop": "url", "titles": title})
    page = p["query"]["pages"][0]
    text = re.sub(r"\n{2,}", "\n", page.get("extract", "")).strip()
    if len(text) < 800:
        raise RuntimeError(f"Artikel '{title}' zu kurz für ein 70–90-Sekunden-Video ({len(text)} Zeichen)")
    return {"thema": thema, "artikel": title, "url": page.get("fullurl"), "lizenz": "CC BY-SA 4.0 (Wikipedia, nur als Faktenquelle)",
            "text": text[:max_zeichen], "zeichen_gesamt": len(text)}
