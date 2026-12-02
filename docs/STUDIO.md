# NEXUS Studio 0.5 – automatische Story-Produktion

**Neu in 0.5:**
- Jedes Video ist eine kleine Geschichte mit festen Figuren:
  - **Erzähler**: Hauptstimme, noch nicht freigegeben
  - **Robin**: Mensch, KayKit-Figur
  - **Kiki**: Katzen-Pilotin, Cat Pilot
- Jede Rolle hat eine konstante Stimme. In `stimme.json` steht unter `rollen` je eine feste Referenz mit Prüfsumme.
- Die Kamera zeigt, wer spricht.
- Der tägliche Lauf erzeugt so viele Videos, wie `tagesplan.json` vorgibt (Standard 3).

Ablauf pro Video (keine 3D-Berechnung mehr pro Video):

1. **Thema**: automatisch aus `nexus/studio/themen.json` (6 Kategorien, keine Wiederholung über `historie.json`, Kategorien wechseln) oder fest vorgegeben.
2. **Recherche**: deutsche Wikipedia-API. Der Text dient nur als Faktenquelle (CC BY-SA), das Skript formuliert neu. Die Quelle steht in den Metadaten.
3. **Skript**: lokales Sprachmodell Qwen3-4B-Instruct (Apache 2.0) über llama.cpp, kostenlos.
   - Aufbau: Hook, Spannungsbogen, CTA.
   - Länge: 175–240 Wörter (≥ 61 s Sprechzeit).
   - Prüfungen: Länge, Satzlänge, und jede Zahl muss im Quelltext stehen. Sonst wird bis zu dreimal neu geschrieben.
4. **Stimme**: eine feste Stimme, konfiguriert in `nexus/studio/stimme.json`.
   - Qwen3-TTS-Base erzeugt sie aus einer festen Referenzaufnahme (selbst mit Qwen3-VoiceDesign erzeugt, unveränderlich im Branch `nexus-stimme`, per Prüfsumme gesichert). Feste Modell-Revision, fester Seed je Satz, gleiche Lautheit.
   - Unplausible Sätze werden automatisch neu erzeugt.
   - In der Cloud wird die Vertonung auf N Runner verteilt; die Stimme bleibt dabei identisch.
5. **Szenen**: aus der Clip-Bibliothek (Branch `nexus-clips`, einmalig mit `nexus-clips.yml` gerendert).
   - Einstellungen wechseln je Satz: Totale, Mensch, Katze, Zweier.
   - Etwa alle 20–25 s wechselt der Ort (Küche oder Wohnzimmer).
   - Jede Einstellung hat einen leichten Kameraschwenk.
6. **Untertitel**: ASS, 2–4 Wörter je Einblendung, Wort-für-Wort-Karaoke, Schlüsselwörter gelb, Titel-Einblendung am Anfang.
7. **Ton**: Sprache plus selbst synthetisierte Musik (lizenzfrei) mit Ducking, auf −14 LUFS normalisiert.
8. **Export**: 1080×1920, 30 fps, H.264 und AAC in einem FFmpeg-Lauf.
9. **Qualitätskontrolle**: 10 gemessene Prüfungen, siehe `qualitaet.py`.
   - Dauer ≥ 61 s
   - Auflösung und Codec
   - Audio vorhanden
   - Stimme vollständig
   - Untertitel vorhanden
   - Bild/Ton synchron
   - keine schwarzen Bilder oder Standbilder
   - keine fehlenden Clips
   - fehlerfrei dekodierbar
   - Lautheit
   Bei einem Fehler wird einmal neu gerendert. Was danach noch fehlschlägt, landet in `abgelehnt/` und gilt **nie** als fertig.

## Bedienung

**Cloud (GitHub, kostenlos)**
- *Actions* → **NEXUS Studio – Videos produzieren** → *Run workflow*. Einstellbar sind Anzahl, feste Themen und Stimm-Runner.
- Ergebnis: Branch `nexus-studio` mit `README.md`, einer Tabelle mit Zeiten und Links zu den Videos.
- Einmalig vorher: **NEXUS Clips** ausführen. Das baut die Clip-Bibliothek.

**Lokal (Mac/Linux, Python 3.11, ffmpeg)**
```
pip install torch qwen-tts numpy soundfile huggingface_hub
llama-server -m Qwen3-4B-Instruct-2507-Q4_K_M.gguf --port 8080 &
git clone -b nexus-clips https://github.com/morskijuniormax-cpu/nexus-social-free clips
python -m nexus.studio ui          # http://127.0.0.1:8765
```
Die Oberfläche hat die Schaltflächen START, PAUSE, WEITER, STOP, NEUES VIDEO, MEHRERE VIDEOS und ORDNER ÖFFNEN.
- Sie zeigt Status, Fortschritt je Stufe (Recherche bis QC), die Zähler für fertige, wartende und fehlgeschlagene Videos sowie Gesamtzeit und Ø-Zeit pro Video.
- Alle Werte stammen aus den echten `job.json`-Dateien.

Weitere Befehle: `python -m nexus.studio add --anzahl 5`, `python -m nexus.studio run`, `python -m nexus.studio status`.

## Lizenzen
- Figuren und Sets: KayKit und Cat Pilot, CC0. Die Nachweise liegen im Branch `nexus-clips/lizenzen`.
- Qwen3-TTS, Qwen3-4B und llama.cpp: Apache 2.0 bzw. MIT.
- Musik: selbst synthetisiert.
- Fakten: Wikipedia (CC BY-SA, nur als Quelle, Link in den Metadaten).
