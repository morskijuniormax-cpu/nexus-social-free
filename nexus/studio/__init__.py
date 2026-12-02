"""NEXUS Studio: automatische Produktion von Wissens-Kurzvideos (Thema → fertiges, geprüftes MP4).

Ablauf je Video: Thema → Recherche (Wikipedia) → Skript (lokales Sprachmodell) → feste Qwen3-Stimme →
Szenenplan aus der vorgerenderten Clip-Bibliothek → Schnitt + Untertitel + Musik (FFmpeg) → Qualitätskontrolle.
Kein 3D-Rendering pro Video. Nichts wird veröffentlicht.
"""
