# NEXUS Lab (Test, nicht Teil der Tagesproduktion)

Freigegeben am 02.12.2026: Schritt 1 (Renderer-Benchmark) und Schritt 2 (Asset-Nachweis) des Plans,
plus Qwen3-TTS-Hörprobe für eine feste deutsche Hauptstimme.

## Was getestet wird
- **Renderer:** Cycles (CPU), EEVEE (Software-OpenGL auf dem CPU-Runner) und Workbench rendern dieselbe
  10-Sekunden-Szene (300 Bilder, 1080×1920, 30 fps). Gemessen wird jede Bildzeit.
- **Fertige Assets (nur CC0, im öffentlichen Repo speicherbar):**
  - Küche aus KayKit Restaurant Bits + Furniture Bits (fertige Module, nur angeordnet)
  - Mensch: KayKit Adventurers "Rogue" mit vorhandenen Animationen (Walking_A, Interact, Cheer, Unarmed_Idle)
  - Katze: "Cat Pilot" (OpenGameArt, CC0) mit vorhandenen Animationen; Ersatz: Quaternius Animal Pack Vol.2
- **Stimme:** Qwen3-TTS (Apache 2.0) auf CPU: zwei fertige Sprecher auf Deutsch, eine entworfene
  Erzählerstimme und dieselbe Stimme als feste Referenz für einen zweiten Text. Roger wird weder ersetzt noch geklont.

Selbst gebaut ist nur eine schlichte Deckenfläche und das Licht; Figuren, Animationen und Möbel sind fertig.

## Ablauf
Workflow `nexus-lab.yml` (manuell): `smoke` = 4 Bilder je Renderer zur Kontrolle, `full` = kompletter Clip.
Ergebnisse: Artefakt `nexus-lab-<Lauf>` und Branch `nexus-lab` (Kontaktbögen, Vergleich, MP4, Bericht, Lizenznachweise).

Code: `nexus3d/lab/` (`assets.py` Download + Prüfsummen, `scene.py` Blender-Szene, `bench.py` Auswertung,
`voice_probe.py` Hörprobe). Assets sind auf feste Commits bzw. Dateien gepinnt und werden mit SHA-256 protokolliert.
