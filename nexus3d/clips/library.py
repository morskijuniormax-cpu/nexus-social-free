"""Clip-Bibliothek: Takes (10 s Handlung) × Kameras. Reine Daten, ohne Blender nutzbar.

"nutzbar" = Bildbereich (Start, Ende) des Takes, in dem die Einstellung gut aussieht (Figuren im Bild, ruhig).
"art" steuert die Auswahl beim Schnitt.
"""
FPS = 30
TAKE_FRAMES = 300

TAKES = {
    "kitchen": {
        "set": "build_kitchen", "human": "HUMAN_KITCHEN", "cat": "CAT_KITCHEN", "ort": "Küche",
        "cams": {
            "totale": {"pos": (0.0, -4.8, 1.3), "ziel": (0.0, 0.4, 1.55), "mm": 24.0, "nutzbar": (0, 300), "art": "totale"},
            "mensch": {"pos": (0.95, -4.6, 1.35), "ziel": (0.7, -2.2, 1.2), "mm": 30.0, "nutzbar": (110, 300), "art": "mensch"},
            "katze": {"pos": (-0.45, -3.9, 0.75), "ziel": (-0.6, -2.2, 0.6), "mm": 32.0, "nutzbar": (150, 300), "art": "katze"},
            "zweier": {"pos": (0.05, -5.2, 1.3), "ziel": (0.05, -2.2, 1.05), "mm": 24.0, "nutzbar": (150, 300), "art": "zweier"},
        },
    },
    "living": {
        "set": "build_living", "human": "HUMAN_LIVING", "cat": "CAT_LIVING", "ort": "Wohnzimmer",
        "cams": {
            "totale": {"pos": (0.0, -4.8, 1.3), "ziel": (0.0, 0.8, 1.5), "mm": 24.0, "nutzbar": (0, 300), "art": "totale"},
            "mensch": {"pos": (1.1, -3.2, 1.35), "ziel": (0.8, -0.8, 1.2), "mm": 30.0, "nutzbar": (95, 300), "art": "mensch"},
            "katze": {"pos": (-0.6, -2.7, 0.75), "ziel": (-0.8, -1.0, 0.6), "mm": 32.0, "nutzbar": (125, 300), "art": "katze"},
            "zweier": {"pos": (0.05, -3.9, 1.3), "ziel": (0.0, -0.9, 1.05), "mm": 24.0, "nutzbar": (125, 300), "art": "zweier"},
        },
    },
}


def clip_names():
    return [f"{t}_{c}" for t, spec in TAKES.items() for c in spec["cams"]]


def render_jobs(frames_per_job: int, render_all_frames: bool = False):
    """Aufteilung für parallele Render-Jobs. Nur der nutzbare Bereich wird gerendert (spart Zeit)."""
    jobs = []
    for t, spec in TAKES.items():
        for c, cam in spec["cams"].items():
            a, b = (0, TAKE_FRAMES) if render_all_frames else cam["nutzbar"]
            n = b - a
            k = max(1, -(-n // frames_per_job))
            for i in range(k):
                jobs.append({"take": t, "cam": c, "shard": str(i), "frames": f"{a + i}:{b}:{k}"})
    return jobs
