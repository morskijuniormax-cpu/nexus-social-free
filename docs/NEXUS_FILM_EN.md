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
| #3 full | OTS rebuilt, phone hidden every frame, footprints added, closer opening shot | see result section |

## Result

(filled in after the full render – see bottom of this file)
