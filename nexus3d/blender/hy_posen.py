"""Adapter: Bewegungen aus nexus3d/bibliothek/posen.py auf die Blockfiguren aus hy_figur.py anwenden.

Neuer Baustein, ändert hy_anim.py nicht. Achsen von hy_figur: Figur schaut nach -Y, rechte Seite = -X.
  rumpf_x (+ vor)        -> Rumpf.rotation_euler.x = +Winkel   (kippt die Oberseite nach -Y)
  kopf_x  (+ nach unten) -> Nacken.rotation_euler.x = +Winkel
  bein*_x (+ vor)        -> Bein.rotation_euler.x   = -Winkel  (Fuß nach -Y)
  arm*_x / arm*_y        -> Richtung d im Rumpf-Raum, Quaternion von (0,0,-1) nach d
  wurzel_z / wurzel_vor  -> Wurzel um Figurenhöhen-Einheiten (Beinlänge) heben bzw. nach vorn schieben
  knie                   -> Beine etwas kürzer, Wurzel abgesenkt (Hocke/Landung ohne echtes Kniegelenk)
"""
import math
import os
import sys

from mathutils import Vector

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "bibliothek"))
import posen as P  # noqa: E402

LEG_H = 2.0


def arm_richtung(x_grad, y_grad, seite):
    """Richtungsvektor des Arms im Rumpf-Raum. seite 'R' (−X) oder 'L' (+X)."""
    s = -1.0 if seite == "R" else 1.0
    x, y = math.radians(x_grad), math.radians(y_grad)
    return Vector((s * math.sin(y), -math.cos(y) * math.sin(x), -math.cos(y) * math.cos(x)))


class Basis:
    """Merkt sich die Ausgangslage der Wurzel, damit Hüpfen/Vorwärtsweg relativ bleiben."""

    def __init__(self, F):
        self.loc = F["root"].location.copy()
        self.yaw = F["root"].rotation_euler.z
        self.g = F.get("groesse", 0.34)


def anwenden(F, p, basis, mit_vorwaerts=True):
    g = basis.g
    vor = p["wurzel_vor"] * LEG_H * g if mit_vorwaerts else 0.0
    senk = 0.25 * p["knie"] * LEG_H * g
    dz = p["wurzel_z"] * LEG_H * g - senk
    # vorwärts = lokales -Y, gedreht um yaw
    dx = math.sin(basis.yaw) * vor
    dy = -math.cos(basis.yaw) * vor
    F["root"].location = (basis.loc.x + dx, basis.loc.y + dy, basis.loc.z + dz)
    r = math.radians
    F["rumpf"].rotation_euler = (r(p["rumpf_x"]), 0.0, r(p["rumpf_z"]))
    F["kopf"].rotation_euler = (r(p["kopf_x"]), r(p["kopf_y"]), r(p["kopf_z"]))
    kurz = 1.0 - 0.22 * p["knie"]
    for seite in ("R", "L"):
        bein = F["bein" + seite]
        bein.rotation_euler = (-r(p[f"bein{seite}_x"]), 0.0, 0.0)
        bein.scale = (1.0, 1.0, kurz)
        arm = F["arm" + seite]
        arm.rotation_mode = "QUATERNION"
        d = arm_richtung(p[f"arm{seite}_x"], p[f"arm{seite}_y"], seite)
        arm.rotation_quaternion = Vector((0, 0, -1)).rotation_difference(d.normalized())


def spur_anwenden(F, spur, t, basis, mit_vorwaerts=True):
    """spur: posen.Spur; setzt die Pose zur Zeit t."""
    anwenden(F, spur.bei(t), basis, mit_vorwaerts)
