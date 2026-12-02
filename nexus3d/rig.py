"""Proportionen des Katzen-Rigs – gemeinsam genutzt von Blender-Szenenbau, Kamera und Qualitätsprüfung.

Alle Werte in Metern für eine Figur der Größe 1.0; skaliert mit body.height (s) und body.girth (g).
Front der Figur = lokale -Y-Achse, Rücken = +Y.
"""

JOINTS = {
    # name: (parent, (x, y, z) relativ zum Parent in Ruheposition)
    "root":   (None,    lambda s, g: (0, 0, 0)),
    "hips":   ("root",  lambda s, g: (0, 0, 0.34 * s)),
    "spine":  ("hips",  lambda s, g: (0, 0, 0.08 * s)),
    "head":   ("spine", lambda s, g: (0, 0, 0.34 * s)),
    "ear_L":  ("head",  lambda s, g: (0.115 * s, 0.03 * s, 0.30 * s)),
    "ear_R":  ("head",  lambda s, g: (-0.115 * s, 0.03 * s, 0.30 * s)),
    "eye_L":  ("head",  lambda s, g: (0.085 * s, -0.19 * s, 0.155 * s)),
    "eye_R":  ("head",  lambda s, g: (-0.085 * s, -0.19 * s, 0.155 * s)),
    "pupil_L": ("eye_L", lambda s, g: (0, -0.045 * s, 0)),
    "pupil_R": ("eye_R", lambda s, g: (0, -0.045 * s, 0)),
    "brow_L": ("head",  lambda s, g: (0.085 * s, -0.195 * s, 0.245 * s)),
    "brow_R": ("head",  lambda s, g: (-0.085 * s, -0.195 * s, 0.245 * s)),
    "mouth":  ("head",  lambda s, g: (0, -0.252 * s, 0.0)),
    "mouth_L": ("head", lambda s, g: (0.0, -0.268 * s, 0.045 * s)),
    "mouth_R": ("head", lambda s, g: (0.0, -0.268 * s, 0.045 * s)),
    "sh_L":   ("spine", lambda s, g: (0.17 * s * g, 0, 0.25 * s)),
    "sh_R":   ("spine", lambda s, g: (-0.17 * s * g, 0, 0.25 * s)),
    "el_L":   ("sh_L",  lambda s, g: (0, 0, -0.17 * s)),
    "el_R":   ("sh_R",  lambda s, g: (0, 0, -0.17 * s)),
    "leg_L":  ("hips",  lambda s, g: (0.10 * s * g, 0, 0.02 * s)),
    "leg_R":  ("hips",  lambda s, g: (-0.10 * s * g, 0, 0.02 * s)),
    "tail1":  ("hips",  lambda s, g: (0, 0.17 * s * g, 0.02 * s)),
    "tail2":  ("tail1", lambda s, g: (0, 0, 0.14 * s)),
    "tail3":  ("tail2", lambda s, g: (0, 0, 0.13 * s)),
}


def head_height(s: float) -> float:
    """Höhe der Kopfmitte über dem Boden (stehend)."""
    return (0.34 + 0.08 + 0.34 + 0.13) * s


def total_height(s: float, ear: float = 1.0) -> float:
    return (0.34 + 0.08 + 0.34 + 0.30 + 0.12 * ear) * s
