# NEXUS SOCIAL FREE 0.1

Kostenlose, vollständig cloudbasierte Videoautomatisierung auf GitHub Actions.
Auf deinem Mac oder PC musst du nichts installieren.

## Was passiert
1. **Täglich ab 05:17 UTC** ist der Workflow `.github/workflows/nexus-video.yml` geplant (06:17 Uhr deutscher Winterzeit, 07:17 Uhr Sommerzeit). GitHub kann geplante Läufe verzögern; die Uhrzeit ist kein garantierter Startzeitpunkt.
2. Python erzeugt **originale deutsche Kurzgeschichten** (Mystery, Motivation, Sci-Fi, Alltag) aus eigenen Textbausteinen. Es kommt keine KI-API zum Einsatz.
3. Eine **deutsche synthetische Stimme** liest die Geschichte vor:
   - Piper `de_DE-thorsten-medium`: neuronal, offline und kostenlos
   - espeak-ng als automatischer Fallback, auch wenn Piper-Installation oder Modell-Download fehlschlagen
4. **FFmpeg** rendert ein Video im **Hochformat 1080 × 1920** mit 30 fps, H.264 und AAC. Dazu kommen ein animierter Farbverlauf, mitlaufende Untertitel, der Titel und eine leise Klangfläche.
5. Die MP4-Dateien landen samt Text (`.txt`) und Metadaten (`.json`) als **Artefakt** im Workflow-Lauf und werden 14 Tage aufbewahrt.

**Es wird nichts automatisch veröffentlicht.** Jedes Video ist ein Entwurf und wartet auf deine Freigabe.

## Bedienung (nur im Browser)
- **Videos holen:** Repository → *Actions* → Lauf anklicken → unten unter *Artifacts* `nexus-videos-…` herunterladen (ZIP).
- **Manuell starten:** *Actions* → *NEXUS SOCIAL FREE – tägliche Videos* → *Run workflow*. Dort kannst du die Anzahl (1–10) und die Stimme festlegen.
- **Uhrzeit ändern:** In der Workflow-Datei die Zeile `cron:` anpassen. Die Zeit wird in UTC angegeben.

## Kosten
Für öffentliche Repositories sind GitHub-Actions-Minuten kostenlos. Private Repositories haben im Free-Tarif ein monatliches Freikontingent. Die Laufzeit hängt von Runner-Auslastung, TTS-Engine und Videolänge ab. GitHub Actions ist kein dauerhaft laufender Server; jeder Lauf startet eine neue Cloud-Umgebung.

## Lokaler Test (optional, für Entwickler)
```
python -m nexus.main --count 1 --engine test --out output   # ohne echte Stimme
python -m unittest discover -s tests
```

## Lizenzen
- Piper TTS: Open Source. Die Stimme „Thorsten“ von Thorsten Müller ist unter CC0 frei nutzbar, auch kommerziell.
- FFmpeg, espeak-ng, DejaVu Fonts: freie Software.
