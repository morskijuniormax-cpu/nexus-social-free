"""NEXUS Hybrid: Figurenbaukasten mit Gelenken für Animation.

Jede Figur aus nexus/studio/figuren.json wird im selben Stil wie Nex im Look-Dev gebaut (gerundete
Roblox-artige Proportionen, Stoffe mit CC0-Textur, 3D-Augen). Gelenke (leere Objekte) für Rumpf, Kopf,
Arme, Beine, Augen, Brauen und Mund erlauben Animation per Code (siehe hy_anim.py).
Vorderseite der Figur = -Y. Rechte Körperseite der Figur = -X.
"""
import bpy, math
from mathutils import Vector
from hy_basis import (mat, hexrgb, shade, setin, bsdf_of, link, empty, rbox, sphere, ico, cyl, tube, warn)

LEG_H, TORSO_H, HEAD_H = 2.0, 2.0, 1.05
Z_HIP = LEG_H
Z_SHOULDER = Z_HIP + TORSO_H
FY = -0.53   # Gesichtsfläche (kopf-lokal)


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def haut_material(name, skin, bart):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; b = bsdf_of(m)
    if bart:
        tc = nt.nodes.new("ShaderNodeTexCoord"); sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(tc.outputs["Object"], sep.inputs["Vector"])
        mr = nt.nodes.new("ShaderNodeMapRange"); mr.interpolation_type = "SMOOTHSTEP"
        mr.inputs["From Min"].default_value = -0.06; mr.inputs["From Max"].default_value = -0.26
        nt.links.new(sep.outputs["Z"], mr.inputs["Value"])
        mr2 = nt.nodes.new("ShaderNodeMapRange"); mr2.interpolation_type = "SMOOTHSTEP"
        mr2.inputs["From Min"].default_value = 0.35; mr2.inputs["From Max"].default_value = 0.0
        nt.links.new(sep.outputs["Y"], mr2.inputs["Value"])
        mul = nt.nodes.new("ShaderNodeMath"); mul.operation = "MULTIPLY"
        nt.links.new(mr.outputs["Result"], mul.inputs[0]); nt.links.new(mr2.outputs["Result"], mul.inputs[1])
        nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 320.0
        nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
        st = nt.nodes.new("ShaderNodeMath"); st.operation = "MULTIPLY"
        nt.links.new(mul.outputs[0], st.inputs[0])
        nzr = nt.nodes.new("ShaderNodeMapRange"); nzr.inputs["From Min"].default_value = 0.35; nzr.inputs["To Min"].default_value = 0.72
        nt.links.new(nz.outputs["Fac"], nzr.inputs["Value"]); nt.links.new(nzr.outputs["Result"], st.inputs[1])
        mx = nt.nodes.new("ShaderNodeMix"); mx.data_type = "RGBA"
        mx.inputs[6].default_value = hexrgb(skin); mx.inputs[7].default_value = hexrgb(shade(skin, 0.47))
        nt.links.new(st.outputs[0], mx.inputs["Factor"])
        nt.links.new(mx.outputs[2], b.inputs["Base Color"])
    else:
        setin(b, "Base Color", hexrgb(skin))
    setin(b, "Roughness", 0.48); setin(b, "Subsurface Weight", 0.18)
    setin(b, "Subsurface Radius", (0.4, 0.2, 0.12)); setin(b, "Subsurface Scale", 0.04)
    return m


def baue(key, spec, ort=(0, 0, 0), yaw=0.0, groesse=None):
    look = spec.get("look", {})
    skin = look.get("haut", "#c58e62")
    haar_stil, haar_farbe = (look.get("haar") or ["kurz", "#2e1d12"])[:2]
    shirt = look.get("shirt", "#f07f1d")
    hose = look.get("hose", "#1f2d4a")
    schuhe = look.get("schuhe", "#262a33")
    extras = look.get("extras", [])
    augen = look.get("augen", "#4a2c17")
    hut = look.get("hutfarbe", "#1a1a1a")
    hoodie = "hoodie" in extras
    if groesse is None:
        groesse = 0.32 if int(spec.get("alter", 17)) <= 16 else 0.34
    K = key
    M_SKIN = haut_material(f"Haut_{K}", skin, bool(look.get("bartschatten")))
    M_SKIN_PLAIN = mat(f"HautGlatt_{K}", skin, rough=0.48, sss=0.18)
    M_HAIR = mat(f"Haare_{K}", haar_farbe, rough=0.42, coat=0.35, sheen=0.2, bump_noise=0.25, scale=3.0)
    M_TOP = mat(f"Oberteil_{K}", shirt, rough=0.82, sheen=0.35, slot="hoodie", scale=1.6 if hoodie else 2.6,
                tint=0.8 if hoodie else 0.45, nstr=0.8 if hoodie else 0.5)
    M_RIB = mat(f"Bund_{K}", shade(shirt, 0.82), rough=0.85, sheen=0.3, slot="hoodie", scale=3.2, tint=0.9, nstr=1.0)
    M_PANTS = mat(f"Hose_{K}", hose, rough=0.78, sheen=0.15, slot="jeans", scale=1.4, tint=1.0, nstr=0.9)
    M_SOLE = mat("Sohle", "#f2f0ea", rough=0.55)
    M_SHOE = mat(f"Schuh_{K}", schuhe, rough=0.5, sheen=0.1, bump_noise=0.05)
    M_WHITE = mat("Weiss", "#f6f4ef", rough=0.45)
    M_EYE_W = mat("Augenweiss", "#f4f1ea", rough=0.15, coat=0.6)
    M_IRIS = mat(f"Iris_{K}", augen, rough=0.2, coat=1.0)
    M_PUPIL = mat("Pupille", "#08080a", rough=0.15, coat=1.0)
    M_SHINE = mat("Glanz", "#ffffff", rough=0.1, emit="#ffffff", emit_str=2.5)
    M_BROW = mat(f"Brauen_{K}", shade(haar_farbe, 0.85) if haar_stil != "keins" else shade(skin, 0.55), rough=0.6)
    M_LIP = mat("Mund", "#5a2420", rough=0.4)
    M_MOUTH_IN = mat("Mundinnen", "#2a0c0c", rough=0.6)
    M_TEETH = mat("Zaehne", "#f4f1ea", rough=0.3)
    M_TONGUE = mat("Zunge", "#c45a5a", rough=0.5)
    M_METAL = mat("Metall_hell", "#c9c9c9", rough=0.25, metal=1.0)
    M_HUT = mat(f"Hut_{K}", hut, rough=0.6, sheen=0.2, bump_noise=0.05)

    root = empty(f"Fig_{K}", ort)
    root.rotation_euler = (0, 0, yaw)
    root.scale = (groesse, groesse, groesse)
    F = {"key": K, "root": root, "groesse": groesse}

    # ---- Beine (Gelenk an der Hüfte)
    for side, sx in (("R", -0.5), ("L", 0.5)):
        lp = empty(f"Bein{side}_{K}", (sx, 0, LEG_H), root)
        P = (sx, 0, LEG_H)
        rbox("Bein", (0.96, 0.92, LEG_H - 0.25), _sub((sx, 0, 0.25 + (LEG_H - 0.25) / 2), P), M_PANTS, bevel=0.1, parent=lp)
        rbox("Saum", (0.98, 0.94, 0.12), _sub((sx, 0, 0.33), P), M_PANTS, bevel=0.05, parent=lp)
        rbox("Sohle", (1.0, 1.24, 0.14), _sub((sx, -0.12, 0.07), P), M_SOLE, bevel=0.06, parent=lp)
        rbox("Schuh", (0.94, 1.12, 0.26), _sub((sx, -0.1, 0.24), P), M_SHOE, bevel=0.1, parent=lp)
        for i in range(3):
            rbox("Schnuerung", (0.36, 0.05, 0.035), _sub((sx, -0.52 + i * 0.13, 0.36 + i * 0.015), P), M_WHITE, bevel=0.015,
                 parent=lp, rot=(0.25, 0, 0), subsurf=0)
        F["bein" + side] = lp

    # ---- Rumpf (Gelenk an der Hüfte, kippt für Lehnen/Atmen)
    torso = empty(f"Rumpf_{K}", (0, 0, Z_HIP), root)
    F["rumpf"] = torso
    T0 = (0, 0, Z_HIP)
    rbox("Torso", (2.0, 1.0, TORSO_H - 0.2), _sub((0, 0, Z_HIP + 0.1 + (TORSO_H - 0.2) / 2), T0), M_TOP, bevel=0.16, seg=4, parent=torso)
    if hoodie:
        rbox("Bund", (2.02, 1.02, 0.22), _sub((0, 0, Z_HIP + 0.11), T0), M_RIB, bevel=0.08, parent=torso)
        rbox("Tasche", (1.25, 0.08, 0.55), _sub((0, -0.5, Z_HIP + 0.6), T0), M_TOP, bevel=0.04, parent=torso)
        rbox("Tasche_Naht", (1.28, 0.06, 0.04), _sub((0, -0.53, Z_HIP + 0.88), T0), M_RIB, bevel=0.015, parent=torso, subsurf=0)
        sphere("Kapuze", 1.0, _sub((0, 0.42, Z_SHOULDER - 0.05), T0), M_TOP, parent=torso, scale=(0.82, 0.42, 0.34))
        tube("Kragen", [_sub(p, T0) for p in [(-0.55, -0.05, Z_SHOULDER - 0.02), (0, -0.42, Z_SHOULDER - 0.12), (0.55, -0.05, Z_SHOULDER - 0.02)]],
             0.09, M_RIB, parent=torso)
        for sx in (-0.22, 0.22):
            tube("Kordel", [_sub(p, T0) for p in [(sx, -0.47, Z_SHOULDER - 0.15), (sx * 1.05, -0.53, Z_SHOULDER - 0.55), (sx * 1.1, -0.54, Z_SHOULDER - 0.85)]],
                 0.025, M_WHITE, parent=torso)
            cyl("Aglet", 0.032, 0.032, 0.12, _sub((sx * 1.1, -0.54, Z_SHOULDER - 0.92), T0), M_METAL, parent=torso)
    else:
        # Shirt: Saum, Rundhals-Kragen, leichte Falten-Naht
        rbox("Saum", (2.02, 1.02, 0.12), _sub((0, 0, Z_HIP + 0.1), T0), M_RIB, bevel=0.05, parent=torso)
        tube("Rundhals", [_sub(p, T0) for p in [(-0.42, -0.1, Z_SHOULDER - 0.04), (0, -0.48, Z_SHOULDER - 0.1), (0.42, -0.1, Z_SHOULDER - 0.04)]],
             0.06, M_RIB, parent=torso)
        rbox("Brustnaht", (0.04, 0.05, 0.9), _sub((0.45, -0.5, Z_HIP + 1.2), T0), M_RIB, bevel=0.015, parent=torso, subsurf=0)
    if "guertel" in extras:
        rbox("Guertel", (2.06, 1.06, 0.16), _sub((0, 0, Z_HIP + 0.02), T0), mat("Leder", "#3a2416", rough=0.5, sheen=0.1), bevel=0.04, parent=torso)
        rbox("Schnalle", (0.26, 0.06, 0.18), _sub((0, -0.55, Z_HIP + 0.02), T0), M_METAL, bevel=0.02, parent=torso, subsurf=0)

    # ---- Arme (Gelenk an der Schulter, Quaternion-Drehung)
    for side, sx in (("R", -1.5), ("L", 1.5)):
        S = (sx, 0, Z_SHOULDER - 0.15)
        ap = empty(f"Arm{side}_{K}", _sub(S, T0), torso)
        ap.rotation_mode = "QUATERNION"
        if hoodie:
            rbox("Aermel", (0.92, 0.92, 1.55), (0, 0, -0.75), M_TOP, bevel=0.14, seg=4, parent=ap)
            rbox("Buendchen", (0.86, 0.86, 0.18), (0, 0, -1.55), M_RIB, bevel=0.06, parent=ap)
        else:
            rbox("Aermel", (0.96, 0.96, 0.62), (0, 0, -0.28), M_TOP, bevel=0.14, seg=4, parent=ap)
            rbox("Unterarm", (0.78, 0.78, 1.15), (0, 0, -1.08), M_SKIN_PLAIN, bevel=0.16, seg=4, parent=ap)
        hand = rbox("Hand", (0.74, 0.74, 0.42), (0, 0, -1.85), M_SKIN_PLAIN, bevel=0.16, seg=4, parent=ap)
        F["arm" + side] = ap
        F["hand" + side] = hand

    # ---- Hals + Kopf (Gelenk am Hals)
    cyl("Hals", 0.3, 0.3, 0.3, _sub((0, 0, Z_SHOULDER + 0.05), T0), M_SKIN_PLAIN, parent=torso)
    neck = empty(f"Nacken_{K}", _sub((0, 0, Z_SHOULDER + 0.05), T0), torso)
    head = empty(f"Kopf_{K}", (0, 0, 0.13 + HEAD_H / 2), neck)
    F["kopf"] = neck
    F["kopfmitte"] = head
    rbox("Kopf", (1.12, 1.06, HEAD_H), (0, 0, 0), M_SKIN, bevel=0.22, seg=5, parent=head)
    for sx in (-0.57, 0.57):
        sphere("Ohr", 0.14, (sx, 0.05, 0.02), M_SKIN_PLAIN, parent=head, scale=(0.45, 0.9, 1.1))
    F["augen"], F["blick"], F["brauen"] = [], [], []
    for sx in (-0.24, 0.24):
        eye = empty("Auge", (sx, FY + 0.03, 0.08), head)
        sphere("Augapfel", 0.15, (0, 0, 0), M_EYE_W, parent=eye, scale=(0.95, 0.45, 1.15))
        bl = empty("Blick", (0, 0, 0), eye)
        sphere("Iris", 0.095, (0.01, -0.05, -0.02), M_IRIS, parent=bl, scale=(1, 0.35, 1.1))
        sphere("Pupille", 0.05, (0.01, -0.075, -0.02), M_PUPIL, parent=bl, scale=(1, 0.3, 1.1))
        sphere("Glanz", 0.022, (0.05, -0.09, 0.04), M_SHINE, parent=bl, scale=(1, 0.5, 1))
        bp = empty("Braue", (sx, FY - 0.01, 0.3 + (0.02 if sx > 0 else 0)), head)
        rbox("Braue", (0.3, 0.07, 0.075), (0, 0, 0), M_BROW, bevel=0.03, parent=bp, rot=(0, (-0.12 if sx < 0 else 0.18), 0), subsurf=1)
        F["augen"].append(eye); F["blick"].append(bl); F["brauen"].append((bp, tuple(bp.location), sx))
    sphere("Nase", 0.07, (0, FY - 0.01, -0.07), M_SKIN_PLAIN, parent=head, scale=(0.9, 0.8, 0.8))
    mund = empty("Mund", (0, FY, -0.25), head)
    smile = empty("Laecheln", (0, 0, 0), mund)
    tube("Lippe", [(-0.2, -0.005, 0.03), (0, -0.03, -0.04), (0.21, -0.005, 0.04)], 0.026, M_LIP, parent=smile)
    offen = empty("MundOffen", (0, -0.012, -0.01), mund)
    sphere("Mundhoehle", 1.0, (0, 0, 0), M_MOUTH_IN, parent=offen, scale=(0.15, 0.03, 0.11))
    rbox("Zaehne", (0.2, 0.03, 0.04), (0, -0.012, 0.075), M_TEETH, bevel=0.012, parent=offen, subsurf=0)
    sphere("Zunge", 1.0, (0, -0.008, -0.06), M_TONGUE, parent=offen, scale=(0.09, 0.025, 0.04))
    F["mund"], F["laecheln"], F["mund_offen"] = mund, smile, offen

    # ---- Haare
    def kurz(top=True):
        rbox("Haarkappe", (1.18, 1.08, 0.32), (0, 0.05, 0.56), M_HAIR, bevel=0.15, seg=4, parent=head)
        rbox("Haar_hinten", (1.16, 0.3, 0.62), (0, 0.42, 0.18), M_HAIR, bevel=0.12, seg=4, parent=head)
        for sx in (-0.58, 0.58):
            rbox("Haar_Seite", (0.08, 0.8, 0.42), (sx, 0.08, 0.28), M_HAIR, bevel=0.035, parent=head)
        if top:
            for i in range(4):
                ico(f"Straehne{i}", 0.26, (-0.42 + i * 0.27, -0.40, 0.55 + 0.03 * i), M_HAIR, parent=head, scale=(1.25, 1.05, 0.42), sub=3,
                    rot=(0.45, 0.30, 0.55))
            for i in range(3):
                ico(f"Top{i}", 0.34, (-0.3 + i * 0.3, 0.05 + 0.08 * i, 0.70), M_HAIR, parent=head, scale=(1.3, 1.5, 0.42), sub=3,
                    rot=(0.15, 0.2, 0.5))

    if haar_stil == "kurz":
        kurz(top="cap_hinten" not in extras)
    elif haar_stil in ("lang", "zopf"):
        rbox("Haarkappe", (1.2, 1.1, 0.34), (0, 0.04, 0.56), M_HAIR, bevel=0.16, seg=4, parent=head)
        rbox("Pony", (1.1, 0.22, 0.26), (0.06, -0.48, 0.48), M_HAIR, bevel=0.1, seg=4, parent=head, rot=(0.25, 0.0, -0.08))
        if haar_stil == "lang":
            rbox("Haar_lang_hinten", (1.22, 0.32, 1.45), (0, 0.44, -0.12), M_HAIR, bevel=0.14, seg=4, parent=head)
            for sx in (-0.62, 0.62):
                rbox("Strähne_Seite", (0.14, 0.62, 1.2), (sx, 0.12, -0.08), M_HAIR, bevel=0.06, seg=3, parent=head)
            for i in range(3):
                ico(f"Welle{i}", 0.3, (-0.32 + i * 0.32, 0.5, -0.72), M_HAIR, parent=head, scale=(1.1, 0.7, 0.6), sub=3)
        else:
            rbox("Haar_hinten", (1.16, 0.3, 0.62), (0, 0.42, 0.18), M_HAIR, bevel=0.12, seg=4, parent=head)
            for k in range(3):
                ico(f"Zopf{k}", 0.2 - k * 0.03, (0, 0.62 + k * 0.08, 0.3 - k * 0.3), M_HAIR, parent=head, scale=(1, 1, 1.3), sub=3)
    elif haar_stil != "keins":
        kurz()
    if "cap_hinten" in extras:
        sphere("Cap", 0.62, (0, 0.05, 0.5), M_HUT, parent=head, scale=(0.98, 0.98, 0.55))
        rbox("Schirm", (0.78, 0.55, 0.05), (0, 0.72, 0.5), M_HUT, bevel=0.02, parent=head, rot=(-0.12, 0, 0), subsurf=1)
        rbox("Capband", (1.22, 1.1, 0.06), (0, 0.04, 0.36), M_HUT, bevel=0.03, parent=head)
    if "kopfhoerer" in extras:
        M_KH = mat(f"Kopfhoerer_{K}", hut, rough=0.3, coat=0.5)
        tube("Buegel", [_sub(p, T0) for p in [(-0.62, 0.12, Z_SHOULDER + 0.12), (0, 0.55, Z_SHOULDER + 0.18), (0.62, 0.12, Z_SHOULDER + 0.12)]],
             0.05, M_KH, parent=torso)
        for sx in (-0.62, 0.62):
            cyl("Muschel", 0.22, 0.22, 0.16, _sub((sx, -0.05, Z_SHOULDER + 0.12), T0), M_KH, parent=torso, rot=(0, math.radians(90), 0))
            cyl("Polster", 0.18, 0.18, 0.06, _sub((sx * 0.86, -0.05, Z_SHOULDER + 0.12), T0), mat("Polster", "#2a2a2e", rough=0.8),
                parent=torso, rot=(0, math.radians(90), 0))
    # ---- Winterkleidung (NEXUS Universe, Saison-Ebene): offene Jacke, Mütze, Schal
    if "jacke" in extras:
        jf = look.get("jackenfarbe", "#26324a")
        M_J = mat(f"Jacke_{K}", jf, rough=0.55, sheen=0.25, coat=0.15, bump_noise=0.08, scale=2.0)
        M_JR = mat(f"JackeRand_{K}", shade(jf, 0.7), rough=0.6, sheen=0.2)
        zm = Z_HIP + 0.05 + (TORSO_H - 0.1) / 2
        for sx in (-1, 1):   # zwei Vorderteile, offen über dem Oberteil, Rücken, Seiten
            rbox("Jacke_vorn", (0.62, 0.1, TORSO_H - 0.05), _sub((sx * 0.72, -0.53, zm), T0), M_J, bevel=0.05, parent=torso)
            rbox("Jacke_Kante", (0.07, 0.12, TORSO_H - 0.1), _sub((sx * 0.42, -0.56, zm), T0), M_JR, bevel=0.02, parent=torso, subsurf=0)
            rbox("Jacke_Seite", (0.1, 1.12, TORSO_H - 0.05), _sub((sx * 1.04, 0, zm), T0), M_J, bevel=0.05, parent=torso)
            rbox("Jacke_Tasche", (0.42, 0.04, 0.05), _sub((sx * 0.75, -0.59, Z_HIP + 0.7), T0), M_JR, bevel=0.015, parent=torso, subsurf=0)
        rbox("Jacke_Ruecken", (2.12, 0.1, TORSO_H - 0.05), _sub((0, 0.53, zm), T0), M_J, bevel=0.05, parent=torso)
        rbox("Jacke_Saum", (2.14, 1.14, 0.14), _sub((0, 0, Z_HIP + 0.08), T0), M_JR, bevel=0.05, parent=torso)
        tube("Jacke_Kragen", [_sub(q, T0) for q in [(-0.75, 0.0, Z_SHOULDER), (-0.45, -0.5, Z_SHOULDER - 0.05), (-0.42, -0.58, Z_SHOULDER - 0.5)]],
             0.08, M_J, parent=torso)
        tube("Jacke_Kragen2", [_sub(q, T0) for q in [(0.75, 0.0, Z_SHOULDER), (0.45, -0.5, Z_SHOULDER - 0.05), (0.42, -0.58, Z_SHOULDER - 0.5)]],
             0.08, M_J, parent=torso)
        for side in ("R", "L"):
            rbox("Jacke_Aermel", (0.98, 0.98, 1.5), (0, 0, -0.72), M_J, bevel=0.15, seg=4, parent=F["arm" + side])
            rbox("Jacke_Buendchen", (0.9, 0.9, 0.14), (0, 0, -1.5), M_JR, bevel=0.05, parent=F["arm" + side])
    if "muetze" in extras:
        mf = look.get("muetzenfarbe", "#8a8f99")
        M_M = mat(f"Muetze_{K}", mf, rough=0.9, sheen=0.5, slot="hoodie", scale=4.0, tint=0.9, nstr=1.0)
        sphere("Muetze", 0.66, (0, 0.04, 0.5), M_M, parent=head, scale=(0.95, 0.92, 0.72))
        rbox("Muetze_Umschlag", (1.24, 1.14, 0.26), (0, 0.04, 0.42), M_M, bevel=0.1, seg=3, parent=head)
        sphere("Bommel", 0.17, (0, 0.06, 1.0), M_M, parent=head)
    if "schal" in extras:
        sf_ = look.get("schalfarbe", "#d9622b")
        M_S = mat(f"Schal_{K}", sf_, rough=0.92, sheen=0.5, slot="hoodie", scale=3.0, tint=0.9, nstr=1.0)
        M_S2 = mat(f"Schal2_{K}", shade(sf_, 0.6), rough=0.92, sheen=0.5)
        rbox("Schal_Ring", (1.25, 1.12, 0.3), _sub((0, 0, Z_SHOULDER + 0.08), T0), M_S, bevel=0.13, seg=3, parent=torso)
        rbox("Schal_Ende", (0.34, 0.1, 0.95), _sub((0.38, -0.6, Z_SHOULDER - 0.45), T0), M_S, bevel=0.04, parent=torso, rot=(0.08, 0, 0.05))
        for i in range(3):
            rbox("Schal_Streifen", (0.35, 0.11, 0.06), _sub((0.38, -0.61, Z_SHOULDER - 0.2 - i * 0.25), T0), M_S2, bevel=0.01, parent=torso, subsurf=0)
    for e in extras:
        if e not in ("hoodie", "guertel", "cap_hinten", "kopfhoerer", "jacke", "muetze", "schal"):
            warn(f"{K}: Extra '{e}' im Hybrid-Baukasten noch nicht gebaut")

    # ---- Handy (Requisit, an der rechten Hand; per Animation sichtbar/unsichtbar)
    ph = empty(f"Handy_{K}", (0.0, -0.32, -0.12), F["handR"])
    rbox("Handygehaeuse", (0.34, 0.06, 0.62), (0, 0, 0), mat("Handy", "#15161a", rough=0.25, coat=0.6), bevel=0.04, parent=ph, subsurf=1)
    rbox("Display", (0.29, 0.01, 0.55), (0, -0.033, 0), mat("Display", "#7fc4ff", rough=0.1, emit="#9fd4ff", emit_str=2.0),
         bevel=0.01, parent=ph, subsurf=0)
    F["handy"] = ph

    F["kopf_z"] = (Z_SHOULDER + 0.05 + 0.13 + HEAD_H / 2) * groesse
    F["schulter_z"] = Z_SHOULDER * groesse
    F["objekte"] = [o for o in bpy.data.objects if _ist_kind(o, root)]
    return F


def _ist_kind(o, root):
    p = o
    while p is not None:
        if p == root:
            return True
        p = p.parent
    return False


def sichtbar(obj, an):
    """Objekt samt Kindern beim Rendern ein-/ausblenden."""
    stack = [obj]
    while stack:
        o = stack.pop()
        o.hide_render = not an
        stack.extend(o.children)
