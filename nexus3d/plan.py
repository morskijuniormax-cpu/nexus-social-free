"""Regie-Planer: Story (JSON) → vollständige Produktions-Zeitachse.

Schritte: Figuren laden → Dialoge vertonen (je Figur eigene Stimme) → Timing →
Bewegungen/Gesten/Emotionen → Kamera-Einstellungen → Ton-Mischung → Untertitel →
timeline.json für Blender + Qualitäts-Warnungen.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from . import subs
from .animate import Animator, CharTrack, yaw_towards
from .camera import CameraPlanner
from .locations import LOCATIONS, room_for_camera, world
from .rig import head_height
from .sound import mix
from .voice import VoiceBank, mouth_envelope

LIB = Path(__file__).parent / "library"
FPS = 30
LINE_GAP = 0.28      # Pause nach einem Satz (s)
SCENE_HOLD = 0.45    # Ausklang am Szenenende (s)


def load_characters() -> dict:
    chars = {}
    for p in sorted((LIB / "characters").glob("*.json")):
        c = json.loads(p.read_text(encoding="utf-8"))
        chars[c["id"]] = c
    return chars


def load_story(name: str) -> dict:
    p = Path(name)
    if not p.exists():
        p = LIB / "stories" / f"{name}.json"
    return json.loads(p.read_text(encoding="utf-8"))


def _sec(f):
    return f / FPS


def plan(story_name: str, out_dir: Path, models_dir: Path, engine: str = "auto") -> dict:
    out_dir = Path(out_dir)
    (out_dir / "audio").mkdir(parents=True, exist_ok=True)
    story = load_story(story_name)
    lib = load_characters()
    cast = story["cast"]
    for cid in cast:
        if cid not in lib:
            raise KeyError(f"Figur {cid} nicht in der Bibliothek")
    bank = VoiceBank(models_dir, engine)

    tracks = {}
    for cid in cast:
        c = lib[cid]
        tracks[cid] = CharTrack(cid, {
            "height": c["body"]["height"], "bounce": c["movement"]["bounce"],
            "tail_energy": c["movement"]["tail_energy"],
        })

    f = int(0.3 * FPS)          # kurzer Vorlauf
    scenes, shots_spec, dialogue, effects, music_parts, props = [], [], [], [], [], {}
    warnings = []
    pos_now = {}

    def set_prop(name, frame, visible):
        props.setdefault(name, []).append([int(frame), bool(visible)])

    for si, sc in enumerate(story["scenes"]):
        loc = sc["location"]
        sf0 = f if si else 0
        # Startaufstellung
        for cid, st in sc["start"].items():
            p = world(loc, st["pos"])
            pos_now[cid] = p
            tr = tracks[cid]
            tr.add("move", f - 1, f, p0=p, p1=p, gait="teleport")
            face = st.get("face")
            tgt = world(loc, face) if isinstance(face, list) else face
            tr.add("face", f - 1, f + 1, target=tgt)
            prev_pose = tr.last_before("pose", f - 1)
            tr.add("pose", f - 1, f, pose=st.get("pose", "stand"),
                   prev=st.get("pose", "stand"))
            if si == 0:
                tr.traits["start_pos"] = p
                tr.traits["start_yaw"] = yaw_towards(p, tgt) if isinstance(tgt, list) else 0.0
                tr.traits["start_pose"] = st.get("pose", "stand")
            _ = prev_pose
        for name, vis in sc.get("props", {}).items():
            set_prop(name, f, vis)
        if si and sc.get("transition_sfx"):
            effects.append({"name": sc["transition_sfx"], "t": _sec(f) - 0.3})

        for bi, b in enumerate(sc["beats"]):
            b0 = f
            who = b.get("who") or b.get("say")
            tr = tracks[who]
            dur_f = 0
            if "say" in b:
                v = lib[who]["voice"]
                wav = out_dir / "audio" / f"{si:02d}_{bi:02d}_{who}.wav"
                used = bank.synth(v, b["text"], b.get("style"), wav)
                env = mouth_envelope(wav, FPS)
                dur_f = len(env)
                tr.add("talk", b0, b0 + dur_f, env=env)
                dialogue.append({"speaker": who, "name": lib[who]["name"], "text": b["text"],
                                 "t": _sec(b0), "dur": _sec(dur_f), "wav": str(wav),
                                 "voice_id": v["voice_id"], "engine": used, "style": b.get("style", "neutral")})
                dur_f += int(LINE_GAP * FPS)
            elif b["do"] == "walk":
                p0 = pos_now[who]
                p1 = world(loc, b["to"])
                dist = math.dist(p0, p1)
                speed = (2.6 if b.get("speed") == "run" else 0.95) * lib[who]["movement"]["walk_speed"]
                dur_f = max(int(0.6 * FPS), int(dist / speed * FPS))
                tr.add("move", b0, b0 + dur_f, p0=p0, p1=p1, gait=b.get("speed", "walk"))
                pos_now[who] = p1
                if b.get("face") is not None:
                    face = b["face"]
                    tgt = world(loc, face) if isinstance(face, list) else face
                    tr.add("face", b0 + dur_f, b0 + dur_f + 1, target=tgt)
                if b.get("sfx"):
                    effects.append({"name": b["sfx"], "t": _sec(b0), "dur": _sec(dur_f)})
                dur_f += int(0.15 * FPS)
            elif b["do"] in ("gesture", "emote"):
                dur_f = int(b.get("dur", 1.0) * FPS)
            elif b["do"] == "turn":
                face = b["face"]
                tgt = world(loc, face) if isinstance(face, list) else face
                tr.add("face", b0, b0 + 1, target=tgt)
                dur_f = int(b.get("dur", 0.5) * FPS)
            else:
                raise ValueError(f"Unbekannter Beat: {b}")

            end = b0 + dur_f
            if b.get("gesture"):
                tr.add("gesture", b0, end - (int(LINE_GAP * FPS) if "say" in b else 0), name=b["gesture"])
            if b.get("emotion"):
                tr.add("emotion", b0, end, name=b["emotion"])
            if b.get("pose"):
                prev = tr.last_before("pose", b0)
                tr.add("pose", b0, end, pose=b["pose"], prev=prev.data["pose"] if prev else "stand")
            if b.get("look"):
                look = b["look"]
                tr.add("look", b0, end, target=look if look in ("up", "away") else look)
            for lid, spec in (b.get("listener") or {}).items():
                lt = tracks[lid]
                if spec.get("emotion"):
                    lt.add("emotion", b0, end, name=spec["emotion"])
                if spec.get("gesture"):
                    lt.add("gesture", b0, end, name=spec["gesture"])
                lt.add("look", b0, end, target=spec.get("look", who))
            for extra in b.get("also", []):
                et = tracks[extra["who"]]
                if extra.get("emotion"):
                    et.add("emotion", b0, end, name=extra["emotion"])
                if extra.get("gesture"):
                    et.add("gesture", b0, end, name=extra["gesture"])
                if extra.get("look"):
                    et.add("look", b0, end, target=extra["look"])
            for ev in b.get("events", []):
                set_prop(ev["prop"], b0 + int(ev["at"] * FPS), ev["visible"])
            if b.get("sfx") and b.get("do") != "walk":
                effects.append({"name": b["sfx"], "t": _sec(b0) + 0.05})
            if b.get("sfx_after"):
                effects.append({"name": b["sfx_after"], "t": _sec(end) - 0.2})
            if b.get("camera"):
                cam = dict(b["camera"])
                cam.setdefault("on", who)
                shots_spec.append((b0, cam, loc, list(sc["start"].keys())))
            hold = int(b["camera"].get("hold", 0) * FPS) if b.get("camera") else 0
            f = end + hold

        f += int(SCENE_HOLD * FPS)
        scenes.append({"id": sc["id"], "location": loc, "label": LOCATIONS[loc]["label"], "f0": sf0, "f1": f})
        music_parts.append({"mood": LOCATIONS[loc]["music"], "t0": _sec(sf0), "t1": _sec(f)})

    total = f
    # ---------------------------------------------------------------- Animation
    anim = Animator(FPS, total, tracks).compute()

    # ---------------------------------------------------------------- Kamera
    chars_cam = {cid: {"height": lib[cid]["body"]["height"]} for cid in cast}

    def pos_fn(cid, fr):
        fr = max(0, min(total - 1, fr))
        return [anim[cid]["x"][fr], anim[cid]["y"][fr]]

    def yaw_fn(cid, fr):
        return anim[cid]["yaw"][max(0, min(total - 1, fr))]

    for cid in cast:
        hz = anim[cid]["hips_z"]
        chars_cam[cid]["sit_drop"] = (lambda hz: (lambda fr: -hz[max(0, min(total - 1, fr))]))(hz)

    shots = []
    for i, (s0, spec, loc, scast) in enumerate(shots_spec):
        nxt = shots_spec[i + 1][0] if i + 1 < len(shots_spec) else total
        scene_end = next(s["f1"] for s in scenes if s["f0"] <= s0 < s["f1"])
        s1 = min(nxt, scene_end)
        cp = CameraPlanner(chars_cam, pos_fn, yaw_fn, room_for_camera(loc))
        sh = cp.shot(spec, s0, s1, scast)
        shots.append(sh)
        subjects = [c for c in (spec.get("on"), spec.get("to")) if c] if sh["kind"] not in ("establish", "wide", "two") else scast
        for fr in range(s0, s1, max(1, (s1 - s0) // 4)):
            vis = [c for c in subjects if pos_fn(c, fr)[0] > LOCATIONS[loc]["origin"][0] - 3.4]
            warnings += cp.check(sh, fr, vis)
    if shots and shots[0]["f0"] > 0:
        shots[0]["f0"] = 0

    # ---------------------------------------------------------------- Ton
    audio = out_dir / "mix.wav"
    mixinfo = mix(_sec(total), dialogue, effects, music_parts, audio)

    # ---------------------------------------------------------------- Untertitel
    colors = {cid: lib[cid].get("ui_color", lib[cid]["fur"]["base"]) for cid in cast}
    (out_dir / "subs.ass").write_text(subs.build(dialogue, colors, _sec(total), story["title"]), encoding="utf-8")

    def compress(vis):
        vis = sorted(vis)
        return vis

    timeline = {
        "version": "0.3", "story": story["id"], "title": story["title"], "fps": FPS, "frames": total,
        "duration_s": round(_sec(total), 2),
        "scenes": scenes,
        "characters": {cid: {"def": lib[cid], "channels": anim[cid]} for cid in cast},
        "props": {k: compress(v) for k, v in props.items()},
        "shots": shots,
        "dialogue": [{k: v for k, v in d.items() if k != "wav"} for d in dialogue],
        "effects": effects,
        "voices": bank.used,
        "mix": mixinfo,
        "warnings": warnings,
    }
    (out_dir / "timeline.json").write_text(json.dumps(timeline, ensure_ascii=False), encoding="utf-8")
    return timeline
