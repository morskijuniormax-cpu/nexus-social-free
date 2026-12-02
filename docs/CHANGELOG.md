# Änderungsprotokoll

## 0.5.2 – 2026-12-03
- Gemessen in Lauf 3: Dialog spricht etwa 3,0 Wörter/s. Deshalb Skript-Ziel 190–260 Wörter.
- Ist das Skript zu kurz, wird es mit einem schnellen Folgeaufruf erweitert (llama.cpp-Prompt-Cache) statt komplett neu geschrieben.
- Der Aufruf „Folg NEXUS“ steht nur noch einmal am Ende.
- Natürliche Pausen: 0,6 s bei Sprecherwechsel.
- Die Stimme läuft standardmäßig auf 6 Runnern.
- Behoben (gemessen): Stimm-Runner hatte kein ffmpeg; Referenz wird jetzt mit soundfile dekodiert.

## 0.5.0 – 2026-12-03 (Story-Produktion)
- Geschichten mit festen Figuren: Erzähler, Robin (Mensch, KayKit) und Kiki (Katzen-Pilotin, Cat Pilot). Das LLM schreibt Dialog-Zeilen mit Sprecher und Schauplatz. Zeilen mit unbelegten Zahlen werden automatisch entfernt.
- Feste Stimmen je Rolle (Qwen3-TTS-Base, Klon fester Referenzen aus Branch `nexus-stimme`, mit Prüfsumme gesichert). Die Hauptstimme (Erzähler) ist weiter ein Kandidat und braucht die Freigabe des Nutzers.
- Kamera folgt dem Sprecher (Robin → Mensch, Kiki → Katze, Erzähler → Totale/Zweier). Ortswechsel laut Handlung. Namens-Einblendung in den Untertiteln.
- Tagesplanung: täglicher Lauf (cron 04:41 UTC) mit Anzahl aus `nexus/studio/tagesplan.json`.
- Workflow-Fehler behoben:
  - llama.cpp-Build wird über die Releases-API gesucht, und `llama-server` wird geprüft.
  - Die vorhandene Clip-Bibliothek wird nur geprüft (`clips-pruefen`), nicht neu gerendert.
  - Der erste Ergebnis-Branch `nexus-studio` wird auch bei leerem Index angelegt.

## 0.4.0 – 2026-12-02 (Produktionssystem)
- Neu: `nexus/studio/` mit Themenwahl, Recherche, LLM-Skript, fester Qwen3-Stimme, Szenenplan aus Clip-Bibliothek, Untertitel, Musik, Export, 10-Punkte-QC, Warteschlange und lokaler Weboberfläche. Siehe `docs/STUDIO.md`.
- Neu: `nexus3d/clips/` mit einmalig gerenderter Clip-Bibliothek, sodass Videos nicht mehr pro Video in 3D gerendert werden.
- Neue Workflows: `nexus-clips.yml` (Bibliothek) und `nexus-studio.yml` (Produktion, verteilt auf mehrere Runner).
- Lab: Wohnzimmer-Set, wiederverwendbare Figuren-Spezifikationen.
- Tests: `tests/test_studio.py`, inklusive eines Ende-zu-Ende-Tests mit Testclips.

## 0.3.1 – 2026-12-02 (Test)
- Neu: `nexus3d/lab/` und Workflow `nexus-lab.yml` für Renderer-Benchmark (Cycles, EEVEE, Workbench), Asset-Nachweis mit fertigen CC0-Assets (KayKit, Cat Pilot) und Qwen3-TTS-Hörprobe. Siehe `docs/LAB.md`.
- Kamera: Totalen näher und zur Raummitte versetzt (Türen und Abgänge bleiben sichtbar), Groß-Einstellung mit ganzem Gesicht statt nur einem Auge.
- Tests: `tests/test_lab.py` (5 Tests).

## 0.2 – 2026-12-02
**Repository-Struktur**
- Der Inhalt von `nexus-social-free/` liegt jetzt im Hauptverzeichnis. Alle Python-Dateien, Tests, Dokumentationen und `requirements.txt` sind erhalten.
- `__pycache__`-Ordner und `.pyc`-Dateien wurden aus dem Repository entfernt.
- Eine neue `.gitignore` deckt Python-Cache, Ausgaben, Stimmmodelle und Systemdateien ab.
- Die Pfade in `.github/workflows/nexus-video.yml` zeigen aufs Hauptverzeichnis, `working-directory` entfällt.

**Storys (`nexus/story.py`)**
- Ein neuer Generator liefert Storys mit 60–90 Sekunden in fünf Akten: Hook, Aufbau, Spannung, Wendung und Abschluss.
- Es gibt 5 Genres mit je 2 Plots. Jeder Plot hat 2 Hooks, 2 Spannungsbögen, 2 Wendungen mit passendem Ende und 2 Schlussgedanken. Namen, Städte, Berufe und Details wechseln.
- Pronomen passen immer zur Figur (getrennte Namenslisten).
- Der alte Kurz-Generator bleibt als `nexus/story_kurz.py` erhalten und ist mit `--laenge kurz` nutzbar.

**Video (`nexus/video.py`)**
- Jeder Abschnitt bekommt eine eigene Szene (Verlaufstyp, Tempo, Textur, Helligkeitspuls). Die Szenen gehen über abwechslungsreiche Übergänge ineinander über, vor der Wendung kommt ein Weißblitz.
- Karaoke-Untertitel heben Wort für Wort hervor, mit Pop-Animation und größerer Schrift in der Wendung.
- Neu sind ein Intro-Titel, ein Fortschrittsbalken und Filmkorn.
- Sounddesign: Übergangsrauschen und ein tiefer Schlag zur Wendung.
- `render()` bleibt kompatibel. Neu sind `synthesize()` und `compose()`, damit die Länge vor dem Rendern geprüft werden kann.

**Steuerung (`nexus/main.py`)**
- Neue Optionen: `--laenge`, `--genre`, `--min-sek`, `--max-sek`.
- Längenkontrolle mit bis zu 8 Versuchen. Die Genres werden über den Tag verteilt.
- In den Metadaten stehen jetzt auch Abschnitte, Wortzahl, Szenen-Zeiten und Version.

**Workflow**
- Neue Eingaben: Länge und Genre.
- Die MP4-Prüfung umfasst Format, AAC-Tonspur, Mindestlänge und Sprachpegel. Liegt ein Video außerhalb von 60–90 s, gibt es eine Warnung.

## 0.1 – 2026-12-02
- Erste Version mit täglichem Workflow, Kurz-Storys, Piper-Stimme, 1080×1920 und Artefakt-Upload.
