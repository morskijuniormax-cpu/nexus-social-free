# NEXUS SOCIAL FREE 0.3 – 3D-Produktionsengine (Phase 1 + 2)

## Phase 1: Bestandsaufnahme (Version 0.2)
| Bereich | Stand 0.2 | Grenze |
|---|---|---|
| Storys | `nexus/story.py`: 10 Plots, 5 Akte, 60–90 s | reine Erzähltexte, keine Dialoge, keine Figurenbeschreibung |
| Stimme | eine Piper-Erzählerstimme (Thorsten) | keine Figurenstimmen |
| Bild | `nexus/video.py`: FFmpeg-Farbverläufe + Karaoke-Untertitel | keine Figuren, keine Orte, keine Handlung |
| Workflow | `nexus-video.yml` täglich, 2 Videos, Artefakt | bleibt unverändert erhalten |

Version 0.2 bleibt vollständig funktionsfähig (täglicher Workflow, Tests). Die 3D-Engine ist ein **neues, eigenständiges Paket** `nexus3d/` mit eigenem Workflow, damit nichts Bestehendes bricht.

## Architektur NEXUS 3D
```
Story-JSON (Szenen, Beats, Dialoge)          nexus3d/library/stories/*.json
   │   Figurenbibliothek (IDs, Fell, Augen,   nexus3d/library/characters/*.json
   │   Accessoires, Voice-ID, Bewegungsstil)
   ▼
Regie-Planer  nexus3d/plan.py
   ├─ Stimmen je Figur (Piper, Emotionsstil je Satz)     voice.py
   ├─ Timing aus echter Sprachdauer
   ├─ Animation pro Frame (Gehen, Rennen, Sitzen, Gesten,  animate.py
   │   Emotionen, Blinzeln, Lippenbewegung aus Lautstärke)
   ├─ Kamera (Totale mit Mitfahrt, Halbnahe, Nah, Groß,     camera.py
   │   Über-die-Schulter, Push-in, Punch-in) + Bildprüfung
   ├─ Musik + Effekte (selbst synthetisiert), Ducking      sound.py
   └─ Untertitel mit Sprechername + Wort-Hervorhebung      subs.py
   ▼  timeline.json
Blender 4.2 LTS (headless, Cycles CPU)  nexus3d/blender/render_scene.py
   ├─ Kulissen: Küche (Tag), Wohnzimmer (Abend) – prozedural mit Möbeln, Deko, Licht
   ├─ Figuren: Katzen mit Gelenk-Rig (Empty-Hierarchie), Mimik-Teile, Accessoires
   ├─ Requisiten mit Sichtbarkeits-Keys (Soße am Mund, Teller in der Pfote/auf dem Tisch)
   └─ Kameras mit Schnitten (Timeline-Marker)
   ▼  JPEG-Frames, parallel auf mehreren Runnern
Zusammenbau  nexus3d/assemble.py → MP4 1080×1920, H.264, 30 fps, AAC
   └─ Prüfung am echten MP4 + Kontaktbogen + Vorschau
```

## Workflows
- `nexus-3d.yml` (manuell): `preview` rendert je Einstellung ein Stichprobenbild (schnell),
  `full` rendert das ganze Video auf bis zu 20 parallelen Runnern.
  Ergebnis: Artefakt `nexus3d-video-<Lauf>` + Branch `nexus-previews` (Kontaktbogen direkt auf GitHub ansehbar).
- `nexus-inbox.yml`: spielt Code-Pakete ein (nur erlaubte Pfade, keine Workflow-Dateien) und startet bei Bedarf das Rendering.
- `nexus-video.yml` (0.2) läuft unverändert täglich weiter.

## Kosten und technische Grenzen (ehrlich)
- GitHub Actions ist für **öffentliche** Repositories mit Standard-Runnern kostenlos und unbegrenzt.
  Ein Linux-Runner hat 4 CPU-Kerne, 16 GB RAM und 14 GB SSD. Ein Job darf höchstens 6 Stunden laufen, im Free-Plan laufen bis zu 20 Jobs gleichzeitig.
- Es gibt **keine GPU**: Blender rendert mit Cycles auf der CPU. Deshalb wird mit 720×1280 und wenigen Samples gerendert, mit KI-Rauschfilter (OpenImageDenoise), und anschließend auf 1080×1920 hochskaliert.
- Wird das Repository **privat**, haben die Runner nur 2 Kerne und die Minuten sind begrenzt. Das 3D-Rendering wäre dann nicht mehr dauerhaft kostenlos.
- 3–4 Videos täglich sind rechnerisch möglich (Parallelisierung), aber erst nach stabiler Phase 2–4 sinnvoll.

## Lizenzen
| Bestandteil | Lizenz |
|---|---|
| Figuren, Kulissen, Requisiten (prozedural im Code erzeugt) | eigener Code des Projekts |
| Musik und Soundeffekte (numpy-Synthese) | eigener Code des Projekts |
| Stimme Max: Piper `de_DE-thorsten_emotional-medium` (Thorsten-Voice) | CC0 |
| Stimme Luna: Piper `de_DE-kerstin-low` | CC0 |
| Blender 4.2 LTS | GPL (nur als Werkzeug genutzt, gerenderte Bilder gehören dem Nutzer) |
| Piper TTS, FFmpeg, DejaVu-Schriften | Open Source |

Bewusst **nicht** verwendet: Fremdmodelle aus dem Netz mit unklarer Lizenz und die Stimmen eva_k/ramona (M-AILABS-Datensatz, Lizenz nicht eindeutig).

## Was die kostenlose Technik (noch) nicht kann
- **Lippensynchronität**: Der Mund folgt der Lautstärke (Silbenrhythmus), nicht einzelnen Lauten (Phonemen).
- **Emotionen in der Stimme**: Max hat echte Sprechstile (wütend, überrascht …) über Thorsten-Emotional. Luna hat nur einen Stil, Emotion entsteht über Tempo/Tonhöhe und Spiel.
- **Figuren**: stilisierte Cartoon-Katzen aus Grundkörpern mit Gelenk-Rig (Segment-Rig). Noch kein durchgehend verformtes Fell-Mesh, keine Haar-Simulation.
- **Katzen-Remakes von Referenzvideos** (Phase 5) brauchen eine Bewegungs-/Szenenanalyse des Originals – noch nicht umgesetzt.
- **Trendanalyse** (Phase 6) ist noch nicht umgesetzt.
