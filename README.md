# NEXUS SOCIAL FREE 0.4

> **Neu: NEXUS Studio**, eine automatische Produktion von 70–90-s-Wissensvideos (Thema → Skript → feste Stimme → Schnitt → QC).
> Anleitung: [`docs/STUDIO.md`](docs/STUDIO.md). Der bisherige Story-Workflow unten bleibt unverändert.


Kostenlose Videoautomatisierung, die komplett in der Cloud auf GitHub Actions läuft.
Jeden Tag entstehen deutsche Storyvideos im Hochformat. **Es wird nichts automatisch veröffentlicht.** Jedes Video ist ein Entwurf und wartet auf deine Freigabe.

## Was passiert
1. **Täglich ab 05:17 UTC** (06:17 Uhr Winterzeit, 07:17 Uhr Sommerzeit) startet `.github/workflows/nexus-video.yml`. GitHub kann geplante Läufe verzögern.
2. Python schreibt **originale deutsche Storys mit 60–90 Sekunden Länge**. Grundlage sind eigene Plot-Bausteine, es kommt keine KI-API zum Einsatz:
   - **Hook**: Der erste Satz macht sofort neugierig.
   - **Aufbau**: Figur, Ort und Ausgangslage.
   - **Spannung**: mehrere Eskalationsschritte.
   - **Wendung**: eine überraschende Auflösung.
   - **Abschluss**: ein passendes Ende und ein kurzer Schlussgedanke.
   - Es gibt 5 Genres (Mystery, Sci-Fi, Motivation, Alltag, Grusel) mit je 2 Plots und mehreren Varianten pro Abschnitt. Namen, Orte und Details wechseln.
3. Gesprochen wird mit einer **deutschen synthetischen Stimme**. Standard ist Piper `de_DE-thorsten-medium` (neuronal, offline, kostenlos). Schlägt die Installation von Piper oder der Modell-Download fehl, springt espeak-ng ein.
4. **FFmpeg** rendert das Video in **1080 × 1920** mit 30 fps, H.264 und AAC:
   - Jeder Story-Abschnitt bekommt eine **eigene animierte Szene** (radial, linear, spiralförmig, organische Textur) mit weichen Übergängen. Vor der Wendung kommt ein Weißblitz.
   - **Dynamische Untertitel**: Kurze Wortgruppen erscheinen mit Pop-Animation, das gesprochene Wort leuchtet in der Akzentfarbe auf (Karaoke-Effekt). In der Wendung wird die Schrift größer.
   - Am Anfang steht der Titel als Intro, danach klein oben. Unten zeigt ein Fortschrittsbalken die verbleibende Zeit.
   - Sounddesign: leise Klangfläche, Rauschen bei Szenenwechseln, tiefer Schlag zur Wendung. Die Lautheit wird auf −16 LUFS normalisiert.
5. Liegt eine Story außerhalb von 60–90 Sekunden, erzeugt das Programm automatisch eine neue (bis zu 8 Versuche).
6. Gespeichert werden MP4, Text (`.txt`), Metadaten (`.json`) und ein Vorschaubild als **Artefakt**, das 14 Tage erhalten bleibt.

## Bedienung (nur im Browser)
- **Videos holen:** *Actions* → Lauf anklicken → unter *Artifacts* `nexus-videos-…` herunterladen (ZIP).
- **Manuell starten:** *Actions* → *NEXUS SOCIAL FREE – tägliche Videos* → *Run workflow*. Einstellbar sind:
  - Anzahl (1–10)
  - Stimme (`auto`, `piper`, `espeak`)
  - Länge (`lang` = 60–90 s, `kurz` = ca. 25 s wie in Version 0.1)
  - Genre (leer lassen für automatische Auswahl)
- **Uhrzeit ändern:** In der Workflow-Datei die Zeile `cron:` anpassen. Die Zeit wird in UTC angegeben.

## Projektstruktur
```
.github/workflows/nexus-video.yml   täglicher Workflow (nur Artefakte, keine Veröffentlichung)
nexus/main.py                        Steuerung, Längenkontrolle, Metadaten
nexus/story.py                       Story-Generator 60–90 s (Standard)
nexus/story_kurz.py                  ursprünglicher Kurz-Generator (Version 0.1)
nexus/tts.py                         Piper / espeak-ng / Test-Stimme
nexus/video.py                       Szenen, Übergänge, Untertitel, Ton (FFmpeg)
tests/                               Selbsttests (laufen in jedem Workflow-Lauf)
docs/                                Dokumentation und Änderungsprotokoll
```

## Kosten
Für öffentliche Repositories sind GitHub-Actions-Minuten kostenlos. Private Repositories haben im Free-Tarif ein monatliches Freikontingent. Ein Lauf mit 2 langen Videos dauert etwa 4–8 Minuten.

## Lokaler Test (optional)
```
python -m nexus.main --count 1 --engine test --out output   # ohne echte Stimme
python -m unittest discover -s tests -v
```

## Lizenzen
- Piper TTS ist Open Source. Die Stimme „Thorsten“ (Thorsten-Voice) ist frei nutzbar.
- FFmpeg, espeak-ng und die DejaVu-Schriften sind freie Software.
