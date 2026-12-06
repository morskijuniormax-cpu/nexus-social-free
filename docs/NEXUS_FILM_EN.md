# NEXUS Film EN – first English winter video ("The Snowman Alibi")

Development branch: `nexus-universe` (separate from the daily pipeline, which is unchanged).
Result branch: `nexus-film-en` (MP4, contact sheet, QC report, line timings). Nothing is published or uploaded anywhere.

## How it is produced (GitHub Actions, 0 €)

Workflow `.github/workflows/nexus-film-en.yml` (dispatch with ref `nexus-universe`):

| Job | What it does | Tools (all free / open licences) |
|---|---|---|
| `ton` | English voices per character, timeline, word timings, mouth shapes | Qwen3-TTS (Apache-2.0), faster-whisper `small.en` (MIT), Rhubarb Lip Sync 1.13 (MIT) |
| `render` | Maple Street in winter, 20 runners in parallel, every frame | Blender 4.2 Cycles (GPL), Poly Haven textures (CC0) |
| `schnitt` | music bed, SFX, ducking, loudness, burned-in subtitles, 1080×1920 H.264 MP4, QC | ffmpeg, Montserrat (OFL) |

Inputs: `film` (story JSON), `ton_lauf` (reuse audio of an earlier run), `breite`, `samples`, `probe` (render only every N-th frame → contact sheet).

## Files

- `nexus3d/film/snowman_alibi.json` – story, cast, outfits, voices, blocking, shots
- `nexus3d/film/film_ton.py` – voices, timeline, word timings, mouth cues → `zeilen.json`
- `nexus3d/film/filmlogik.py` – pure-Python animation + camera logic (walks with speed ramps, facing, gestures, listener nods, blinks, mouth, shot list, framing, occlusion check, smoothed tracking camera, SFX list)
- `nexus3d/blender/film.py` – builds set + cast, applies filmlogik per frame, renders
- `nexus3d/blender/hy_stadt.py` – Maple Street (houses, shops, park, snowman, Christmas tree, lights, snowfall, footprints; seasonal layer)
- `nexus3d/film/film_schnitt.py` – mix, subtitles, MP4, QC
- `nexus3d/welt/` – persistent city "Nexton" (47 locations), four seasons, diversity rules

## QC history

| Run | Change | Finding |
|---|---|---|
| #1 probe (every 12th frame) | first render | close-ups cut the head; OTS foreground covered the frame; camera inside Mia in a 3-person tracking shot; opening shot too far; phone prop visible; 58 s/frame |
| #2 probe | framing (head + shoulders), occlusion check, smoothed tracking camera, no light sampling for emissive meshes, no snow subsurface | close-ups OK, purple frame gone; OTS still dominated by foreground; phone still visible; no footprints although the story needs them; 42 s/frame |
| #3 full = v1 | OTS rebuilt, phone hidden every frame, footprints added, closer opening shot | all 1554 frames decoded and diffed: gestures snapped in 3–4 frames; camera jump inside Mia's close-up (30.9 s) |
| #4 full = v2 | slower held gestures, 0.45 s blends, no overshoot, close-up side fixed per shot | camera fine, but the jump at 30.9 s remained: **walk slow-down formula teleported characters ~0.36 m at the end of every walk** |
| #5 full = v3 | walk formula fixed + regression test (`tests/test_film.py`) | no teleports; OTS foreground still a dark block, footprints barely visible, reveal/end shots too far |
| #6 full = v4 (current) | two-shot instead of OTS, darker footprints, closer reveal and end shots | no in-shot jumps except gesture motion; see open problems |

## Result (v4)

- `film.mp4` on branch `nexus-film-en` (copies of v1–v3 on `nexus-film-en-v1/-v2/-v3`)
- 64.8 s, 1080×1920, 24 fps, H.264 + AAC, burned-in English subtitles, music bed + SFX, −14.5 LUFS
- automatic QC ok (1555/1555 frames, no black frames, ASR word error 0 for all 15 lines)
- render cost per full run: ~1 h 30 min on 20 free runners (≈ 42 s per frame at 810×1440, 16 samples)

## Open problems (honest)

- Crossed arms / jump-for-joy still move fast in close-ups (about 0.4 s); readable, not smooth.
- Footprints read as flat dark slabs, not real footprints.
- Opening shot: a bare tree grows out of Nex's head; composition weak for a hook.
- Walk cycle legs are not locked to the ground speed ramp (possible slight foot sliding at walk start/end) – not measured.
- Lip sync is Rhubarb on a blocky mouth: works, but simple shapes; faces have few expressions.
- Only Maple Street exists as a 3D set (no interiors, no shopping street interior, no other locations yet).
- Characters are blocky toy figures, not the requested detailed look (beard shadow etc. not visible).
- Render speed (42 s/frame) means ~1.5 h per film; three videos per day need either lower resolution/samples or shorter films.
