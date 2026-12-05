"""Lädt CC0-Texturen und ein HDRI von Poly Haven (https://polyhaven.com, Lizenz CC0) für den Look-Dev.

Je Platz werden mehrere Kandidaten probiert; der erste verfügbare wird genommen. Was fehlt, ersetzt das
Blender-Skript durch ein prozedurales Material. Ergebnis: <ziel>/<platz>_{diff,nor,rough}.jpg, himmel.hdr, quellen.json
"""
import json, os, sys, urllib.request

ZIEL = sys.argv[1] if len(sys.argv) > 1 else "assets"
RES = "2k"
UA = {"User-Agent": "nexus-social-free-lookdev (github.com/morskijuniormax-cpu/nexus-social-free)"}
PLAETZE = {
    "hoodie": ["knitted_fleece", "jersey_melange", "cotton_jersey", "polar_fleece", "jogging_melange"],
    "jeans": ["denim_fabric", "denim_fabric_03", "denim_fabric_04"],
    "weg": ["cobblestone_floor_08", "cobblestone_floor_04", "cobblestone_floor_01", "grey_cartago", "stone_tiles_02", "pavement_02"],
    "boden": ["forrest_ground_01", "brown_mud_leaves_01", "aerial_grass_rock", "sparse_grass", "rocky_terrain_02"],
    "rinde": ["bark_brown_02", "bark_brown_01", "pine_bark", "bark_willow"],
    "holz": ["weathered_planks", "wood_planks", "brown_planks_03", "wood_table_001", "plank_flooring_02"],
    "putz": ["painted_plaster_wall", "beige_wall_001", "plastered_wall", "white_plaster_02", "worn_plaster_wall"],
    "dach": ["roof_tiles", "clay_roof_tiles", "roof_09", "red_slate_roof_tiles_01", "roof_tiles_14"],
    "fels": ["rock_face", "rocky_trail", "rock_wall_08", "coast_sand_rocks_02", "rock_boulder_dry"],
}
HIMMEL = ["kloofendal_48d_partly_cloudy_puresky", "kloofendal_43d_clear_puresky", "qwantani_puresky"]


def get_json(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return json.load(r)


def lade(url, ziel):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r, open(ziel, "wb") as f:
        f.write(r.read())


os.makedirs(ZIEL, exist_ok=True)
quellen = {"lizenz": "CC0 (Poly Haven)", "plaetze": {}}
for platz, kandidaten in PLAETZE.items():
    for aid in kandidaten:
        try:
            files = get_json(f"https://api.polyhaven.com/files/{aid}")
            karten = {"diff": files.get("Diffuse"), "nor": files.get("nor_gl"), "rough": files.get("Rough")}
            if not karten["diff"]:
                continue
            for k, v in karten.items():
                if v and RES in v and "jpg" in v[RES]:
                    lade(v[RES]["jpg"]["url"], os.path.join(ZIEL, f"{platz}_{k}.jpg"))
            quellen["plaetze"][platz] = aid
            print("ok", platz, aid, flush=True)
            break
        except Exception as e:  # noqa
            print("–", platz, aid, e, flush=True)
for aid in HIMMEL:
    try:
        files = get_json(f"https://api.polyhaven.com/files/{aid}")
        lade(files["hdri"][RES]["hdr"]["url"], os.path.join(ZIEL, "himmel.hdr"))
        quellen["himmel"] = aid
        print("ok himmel", aid)
        break
    except Exception as e:  # noqa
        print("– himmel", aid, e)
json.dump(quellen, open(os.path.join(ZIEL, "quellen.json"), "w"), indent=1)
print(json.dumps(quellen, indent=1))
