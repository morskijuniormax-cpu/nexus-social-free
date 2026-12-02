"""Animationssystem: berechnet für jede Figur und jedes Frame alle Gelenkwerte.

Rein in Python (ohne Blender) – dadurch lokal testbar. Blender übernimmt die Werte
später 1:1 als Keyframes.

Gelenk-Rig (Empty-Hierarchie, Front der Figur = lokale -Y-Achse):
  root → hips → spine → head → (ear_L/R, eye_L/R → pupil_L/R, brow_L/R, mouth, mouth_L/R)
                      → sh_L/R → el_L/R (Unterarm, Pfote)
         hips → leg_L/R, tail1 → tail2 → tail3
Vorzeichen (Winkel in Grad):
  head_rx +  = nicken nach unten       spine_rx + = nach vorn lehnen
  sh_rx  -   = Arm nach vorn heben     el_rx   - = Ellbogen beugen (Pfote nach vorn/oben)
  sh_ry      = Arm seitlich (wird je Seite gespiegelt, + = nach außen)
  leg_rx -   = Bein nach vorn          ear_back + = Ohren anlegen
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

CHANNELS = [
    "x", "y", "z", "yaw",
    "hips_z", "hips_rx", "spine_rx", "spine_ry", "spine_rz",
    "head_rx", "head_ry", "head_rz",
    "ear_back", "ear_spread",
    "shL_rx", "shL_out", "shL_rz", "elL_rx",
    "shR_rx", "shR_out", "shR_rz", "elR_rx",
    "legL_rx", "legR_rx",
    "tail1_rx", "tail1_ry", "tail2_rx", "tail2_ry", "tail3_rx", "tail3_ry",
    "eye_open", "eye_wide", "pupil_s", "pupil_dx", "pupil_dz",
    "brow_angle", "brow_up",
    "mouth_open", "smile",
]

REST = {c: 0.0 for c in CHANNELS}
REST.update(eye_open=1.0, eye_wide=1.0, pupil_s=1.0, tail1_rx=-35.0, tail2_rx=-25.0, tail3_rx=-15.0,
            shL_out=8.0, shR_out=8.0, elL_rx=-12.0, elR_rx=-12.0)

# ---------------------------------------------------------------- Emotionen
# Gesichts- und Haltungswerte (absolut, ersetzen REST für diese Kanäle)
EMOTIONS = {
    "neutral":   dict(brow_angle=0, brow_up=0, eye_wide=1.0, pupil_s=1.0, ear_back=0, smile=0.15, spine_rx=0),
    "happy":     dict(brow_angle=-6, brow_up=0.4, eye_wide=1.05, pupil_s=1.15, ear_back=-5, smile=1.0),
    "delighted": dict(brow_angle=-10, brow_up=1.0, eye_wide=1.25, pupil_s=1.45, ear_back=-10, smile=1.0, spine_rx=-4),
    "angry":     dict(brow_angle=24, brow_up=-0.8, eye_wide=0.9, pupil_s=0.8, ear_back=35, smile=-0.9, spine_rx=8),
    "furious":   dict(brow_angle=32, brow_up=-1.0, eye_wide=1.1, pupil_s=0.6, ear_back=55, smile=-1.0, spine_rx=12),
    "annoyed":   dict(brow_angle=10, brow_up=-0.5, eye_wide=0.75, pupil_s=0.9, ear_back=25, smile=-0.6),
    "grumpy":    dict(brow_angle=18, brow_up=-0.6, eye_wide=0.7, pupil_s=0.9, ear_back=30, smile=-0.8, spine_rx=-6),
    "sad":       dict(brow_angle=-22, brow_up=0.6, eye_wide=0.85, pupil_s=1.3, ear_back=45, smile=-0.7, spine_rx=10),
    "shock":     dict(brow_angle=-12, brow_up=1.4, eye_wide=1.45, pupil_s=0.55, ear_back=-15, smile=-0.3, spine_rx=-8),
    "innocent":  dict(brow_angle=-14, brow_up=0.9, eye_wide=1.1, pupil_s=1.4, ear_back=5, smile=0.5),
    "caught":    dict(brow_angle=-16, brow_up=1.1, eye_wide=1.3, pupil_s=0.9, ear_back=20, smile=-0.2, spine_rx=-5),
    "smug":      dict(brow_angle=8, brow_up=0.5, eye_wide=0.7, pupil_s=1.0, ear_back=-5, smile=1.0, spine_rx=-6),
    "sweet":     dict(brow_angle=-10, brow_up=0.8, eye_wide=1.1, pupil_s=1.35, ear_back=0, smile=0.9),
    "laugh":     dict(brow_angle=-8, brow_up=0.6, eye_wide=0.5, pupil_s=1.0, ear_back=-5, smile=1.0),
}
FACE_KEYS = ["brow_angle", "brow_up", "eye_wide", "pupil_s", "ear_back", "smile"]

# ----------------------------------------------------------------- Gesten
# Werte = Zielwerte (absolut). "osc" = zusätzliche Schwingung (Kanal, Amplitude, Frequenz Hz).
GESTURES = {
    "point":         dict(set=dict(shR_rx=-85, shR_out=10, elR_rx=-5, spine_rx=6, head_rx=-4)),
    "point_face":    dict(set=dict(shR_rx=-95, shR_out=-8, elR_rx=-15, spine_rx=12)),
    "hands_on_hips": dict(set=dict(shL_out=45, shR_out=45, elL_rx=-95, elR_rx=-95, shL_rz=-30, shR_rz=30)),
    "behind_back":   dict(set=dict(shL_rx=35, shR_rx=35, shL_out=-5, shR_out=-5, elL_rx=-55, elR_rx=-55, head_ry=10),
                          osc=[("spine_rz", 6, 0.8)]),
    "arms_crossed":  dict(set=dict(shL_rx=-40, shR_rx=-40, shL_out=-22, shR_out=-22, shL_rz=35, shR_rz=-35,
                                   elL_rx=-105, elR_rx=-105)),
    "look_down":     dict(set=dict(head_rx=32, spine_rx=22, hips_rx=4)),
    "jump":          dict(set=dict(shL_out=70, shR_out=70, elL_rx=-30, elR_rx=-30, shL_rx=-30, shR_rx=-30),
                          jump=0.32),
    "lick_paw":      dict(set=dict(shR_rx=-120, shR_out=-28, elR_rx=-95, head_rx=12, head_ry=-12),
                          osc=[("head_rx", 6, 3.0)]),
    "hair_flip":     dict(set=dict(shL_rx=-150, shL_out=25, elL_rx=-110, head_ry=-14, spine_rx=-6)),
    "facepalm":      dict(set=dict(shR_rx=-125, shR_out=-30, elR_rx=-100, head_rx=22, spine_rx=10, ear_back=40)),
    "carry_plate":   dict(set=dict(shR_rx=-62, shR_out=6, elR_rx=-55, shL_rx=-62, shL_out=6, elL_rx=-55)),
    "present_plate": dict(set=dict(shR_rx=-82, shR_out=4, elR_rx=-30, shL_rx=-82, shL_out=4, elL_rx=-30, spine_rx=10)),
    "put_down_plate": dict(set=dict(shR_rx=-55, shR_out=5, elR_rx=-20, shL_rx=-55, shL_out=5, elL_rx=-20,
                                    spine_rx=32, head_rx=18)),
    "paws_up":       dict(set=dict(shL_rx=-70, shR_rx=-70, shL_out=18, shR_out=18, elL_rx=-80, elR_rx=-80),
                          osc=[("hips_z", 0.015, 4.0)]),
    "shrug":         dict(set=dict(shL_out=40, shR_out=40, shL_rx=-25, shR_rx=-25, elL_rx=-70, elR_rx=-70,
                                   head_ry=12)),
    "fists":         dict(set=dict(shL_rx=-55, shR_rx=-55, shL_out=30, shR_out=30, elL_rx=-120, elR_rx=-120,
                                   spine_rx=14), osc=[("shL_rx", 10, 6.0), ("shR_rx", -10, 6.0)]),
    "wave":          dict(set=dict(shR_rx=-160, shR_out=30, elR_rx=-20), osc=[("shR_rz", 20, 2.5)]),
}

# Basis-Posen
POSES = {
    "stand": dict(),
    "sit": dict(hips_z=0.12, legL_rx=-88, legR_rx=-88, spine_rx=-4, tail1_rx=-80),
}


def smoothstep(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def lerp(a, b, t):
    return a + (b - a) * t


def ang_lerp(a, b, t):
    d = (b - a + 180) % 360 - 180
    return a + d * t


def yaw_towards(src, dst) -> float:
    dx, dy = dst[0] - src[0], dst[1] - src[1]
    if abs(dx) + abs(dy) < 1e-6:
        return 0.0
    return math.degrees(math.atan2(dx, -dy))


@dataclass
class Segment:
    kind: str           # move | gesture | emotion | look | talk | pose | face
    f0: int
    f1: int
    data: dict = field(default_factory=dict)


@dataclass
class CharTrack:
    cid: str
    traits: dict
    segments: list[Segment] = field(default_factory=list)

    def add(self, kind, f0, f1, **data):
        self.segments.append(Segment(kind, int(f0), int(f1), data))

    def active(self, kind, f):
        """Letztes aktives Segment einer Art (spätere Einträge haben Vorrang)."""
        hit = None
        for s in self.segments:
            if s.kind == kind and s.f0 <= f < s.f1:
                hit = s
        return hit

    def last_before(self, kind, f):
        hit = None
        for s in self.segments:
            if s.kind == kind and s.f0 <= f:
                if hit is None or s.f0 >= hit.f0:
                    hit = s
        return hit


class Animator:
    """Berechnet Kanalwerte für alle Figuren über die gesamte Timeline."""

    def __init__(self, fps: int, total_frames: int, tracks: dict[str, CharTrack], seed: int = 7):
        self.fps = fps
        self.n = total_frames
        self.tracks = tracks
        self.rng = random.Random(seed)

    # ------------------------------------------------------------ Position
    def position(self, cid: str, f: int):
        tr = self.tracks[cid]
        mv = tr.active("move", f)
        if mv:
            t = (f - mv.f0) / max(1, mv.f1 - mv.f0)
            # sanftes Anfahren/Abbremsen, Rennen fast linear
            e = t if mv.data.get("gait") == "run" else smoothstep(t) * 0.35 + t * 0.65
            p0, p1 = mv.data["p0"], mv.data["p1"]
            return [lerp(p0[0], p1[0], e), lerp(p0[1], p1[1], e)], mv
        last = tr.last_before("move", f)
        if last:
            return list(last.data["p1"]), None
        return list(tr.traits["start_pos"]), None

    def _target_point(self, target, f):
        if isinstance(target, str) and target in self.tracks:
            return self.position(target, f)[0]
        if isinstance(target, (list, tuple)):
            return target
        return None

    # ------------------------------------------------------------ Hauptberechnung
    def compute(self) -> dict[str, dict[str, list[float]]]:
        out = {}
        for cid, tr in self.tracks.items():
            out[cid] = self._compute_char(cid, tr)
        return out

    def _compute_char(self, cid: str, tr: CharTrack):
        fps = self.fps
        rng = random.Random(sum(map(ord, cid)) * 7919)
        ch = {c: [0.0] * self.n for c in CHANNELS}
        cur = dict(REST)
        cur["yaw"] = tr.traits.get("start_yaw", 0.0)
        face_state = dict(EMOTIONS["neutral"])
        blink_next = int(fps * rng.uniform(0.8, 2.5))
        walk_phase = 0.0
        bounce = tr.traits.get("bounce", 0.8)
        tail_energy = tr.traits.get("tail_energy", 0.8)

        for f in range(self.n):
            t = f / fps
            val = dict(REST)

            # --- Basis-Pose (mit 0,35 s Übergang)
            pose_seg = tr.last_before("pose", f)
            pose = pose_seg.data["pose"] if pose_seg else tr.traits.get("start_pose", "stand")
            prev_pose = pose_seg.data.get("prev", pose) if pose_seg else pose
            w_pose = smoothstep((f - pose_seg.f0) / (0.35 * fps)) if pose_seg else 1.0
            for k in set(POSES[pose]) | set(POSES[prev_pose]):
                a = POSES[prev_pose].get(k, REST[k])
                b = POSES[pose].get(k, REST[k])
                val[k] = lerp(a, b, w_pose)

            # --- Position und Gehen
            pos, mv = self.position(cid, f)
            val["x"], val["y"] = pos
            if mv:
                run = mv.data.get("gait") == "run"
                freq = 3.2 if run else 2.0
                walk_phase += 2 * math.pi * freq / fps
                amp = 42 if run else 26
                s = math.sin(walk_phase)
                val["legL_rx"] = -amp * s
                val["legR_rx"] = amp * s
                val["shL_rx"] = amp * 0.8 * s
                val["shR_rx"] = -amp * 0.8 * s
                val["hips_z"] += abs(math.sin(walk_phase)) * (0.05 if run else 0.03) * bounce
                val["spine_rx"] += 14 if run else 3
                val["spine_rz"] += 4 * s
                val["tail1_ry"] += 18 * math.sin(walk_phase * 0.5)
                # Blickrichtung = Bewegungsrichtung
                target_yaw = yaw_towards(mv.data["p0"], mv.data["p1"])
                turn_rate = 0.35
            else:
                look = tr.active("look", f) or tr.last_before("face", f)
                target_yaw = cur["yaw"]
                tgt = None
                if look is not None:
                    tgt = self._target_point(look.data.get("target"), f)
                if tgt is not None:
                    target_yaw = yaw_towards(pos, tgt)
                turn_rate = 0.18
            cur["yaw"] = ang_lerp(cur["yaw"], target_yaw, turn_rate)
            val["yaw"] = cur["yaw"]

            # --- Emotion (weich überblenden)
            emo_seg = tr.active("emotion", f)
            emo = EMOTIONS.get(emo_seg.data["name"] if emo_seg else tr.traits.get("idle_emotion", "neutral"),
                               EMOTIONS["neutral"])
            for k in FACE_KEYS + ["spine_rx"]:
                target = emo.get(k, EMOTIONS["neutral"].get(k, REST.get(k, 0)))
                face_state[k] = lerp(face_state.get(k, target), target, 0.2)
            for k in FACE_KEYS:
                val[k] = face_state[k]
            val["spine_rx"] += face_state["spine_rx"]

            # --- Gesten (Ein-/Ausblendung 0,25 s)
            for g in [s for s in tr.segments if s.kind == "gesture" and s.f0 - 8 <= f < s.f1 + 8]:
                spec = GESTURES.get(g.data["name"])
                if not spec:
                    continue
                ramp = 0.25 * fps
                w = min(smoothstep((f - g.f0 + 4) / ramp), smoothstep((g.f1 + 4 - f) / ramp))
                if w <= 0:
                    continue
                for k, v in spec.get("set", {}).items():
                    base = val[k]
                    if k in ("spine_rx", "head_rx", "hips_rx", "head_ry"):
                        val[k] = base + v * w      # additiv
                    else:
                        val[k] = lerp(base, v, w)
                for k, amp, hz in spec.get("osc", []):
                    val[k] += amp * math.sin(2 * math.pi * hz * t) * w
                if "jump" in spec:
                    u = (f - g.f0) / max(1, g.f1 - g.f0)
                    if 0 <= u <= 0.6:
                        val["hips_z"] += spec["jump"] * math.sin(math.pi * u / 0.6)
                        val["legL_rx"] += 25 * math.sin(math.pi * u / 0.6)
                        val["legR_rx"] -= 10 * math.sin(math.pi * u / 0.6)

            # --- Blick (Kopf zum Ziel drehen, "up" = Unschuldsblick)
            look = tr.active("look", f)
            if look is not None:
                tg = look.data.get("target")
                if tg == "up":
                    val["head_rx"] -= 18
                    val["head_rz"] += 22
                    val["pupil_dz"] = 0.6
                    val["pupil_dx"] = -0.5
                elif tg == "away":
                    val["head_rz"] -= 35
                else:
                    tp = self._target_point(tg, f)
                    if tp is not None and not mv:
                        rel = (yaw_towards(pos, tp) - cur["yaw"] + 180) % 360 - 180
                        val["head_rz"] += max(-45, min(45, rel))

            # --- Sprechen: Mund aus Lautstärke, leichtes Kopfnicken
            talk = tr.active("talk", f)
            if talk is not None:
                env = talk.data["env"]
                i = f - talk.f0
                o = env[i] if 0 <= i < len(env) else 0.0
                val["mouth_open"] = o
                val["head_rx"] += 5 * o * math.sin(2 * math.pi * 1.7 * t)
                val["head_ry"] += 3 * math.sin(2 * math.pi * 0.9 * t)
                val["spine_ry"] += 2 * math.sin(2 * math.pi * 0.6 * t)
            laugh = emo_seg and emo_seg.data["name"] == "laugh"
            if laugh:
                val["mouth_open"] = max(val["mouth_open"], 0.55 + 0.35 * abs(math.sin(2 * math.pi * 4.5 * t)))
                val["spine_rx"] += 4 * math.sin(2 * math.pi * 4.5 * t)

            # --- Leerlauf: Atmen, Schwanz, Ohrenzucken
            val["spine_rx"] += 1.2 * math.sin(2 * math.pi * 0.28 * t)
            val["hips_z"] += 0.004 * math.sin(2 * math.pi * 0.28 * t)
            sway = math.sin(2 * math.pi * 0.45 * t * (1 + 0.5 * tail_energy))
            val["tail1_ry"] += 16 * tail_energy * sway
            val["tail2_ry"] += 22 * tail_energy * math.sin(2 * math.pi * 0.45 * t - 0.8)
            val["tail3_ry"] += 26 * tail_energy * math.sin(2 * math.pi * 0.45 * t - 1.6)
            if emo_seg and emo_seg.data["name"] in ("angry", "furious", "annoyed", "grumpy"):
                val["tail2_rx"] += 12 * math.sin(2 * math.pi * 3.0 * t)   # Schwanzpeitschen
            val["ear_spread"] += 4 * math.sin(2 * math.pi * 0.13 * t + (1.3 if cid.endswith("a") else 0))

            # --- Blinzeln (alle 2–4 s, nicht während Schock)
            if f >= blink_next:
                k = f - blink_next
                if k < 5:
                    val["eye_open"] = [0.55, 0.12, 0.08, 0.35, 0.8][k]
                else:
                    blink_next = f + int(fps * rng.uniform(2.0, 4.2))
            if emo_seg and emo_seg.data["name"] == "laugh":
                val["eye_open"] = min(val["eye_open"], 0.25)

            for c in CHANNELS:
                ch[c][f] = round(val[c], 4)
        return ch
