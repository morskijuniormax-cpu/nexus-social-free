"""Schauplätze: Lage in der Blender-Welt, Kamerabereich und Requisiten-Positionen.

Mehrere Schauplätze liegen in derselben 3D-Welt nebeneinander (Abstand 40 m),
Szenenwechsel = Schnitt zur anderen Kulisse. Raumkoordinaten sind lokal (Ursprung = Raummitte).
"""

LOCATIONS = {
    "kitchen_day": {
        "origin": [0.0, 0.0],
        "label": "Küche, Tag",
        "size": [7.0, 5.2],          # Breite (x), Tiefe (y)
        "front_y": -0.4,
        "props": {"bowl": [-1.05, 1.18, 0.0]},
        "music": "playful",
    },
    "living_evening": {
        "origin": [40.0, 0.0],
        "label": "Wohnzimmer, Abend",
        "size": [8.0, 5.2],
        "front_y": -0.4,
        "props": {"coffee_table": [0.2, 0.6, 0.0], "plate_table": [0.25, 0.6, 0.43]},
        "music": "lounge",
    },
}


def world(loc_id: str, p):
    o = LOCATIONS[loc_id]["origin"]
    if len(p) == 3:
        return [p[0] + o[0], p[1] + o[1], p[2]]
    return [p[0] + o[0], p[1] + o[1]]


def room_for_camera(loc_id: str) -> dict:
    L = LOCATIONS[loc_id]
    return {"origin": L["origin"], "front_y": L["front_y"], "size": L["size"],
            "props": {k: world(loc_id, v) for k, v in L["props"].items()}}
