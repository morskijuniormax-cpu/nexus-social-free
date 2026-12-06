# NEXUS Referenzbibliothek

Stand: 6. Dezember 2026. Testbaustein, **nicht** Teil der täglichen Pipeline (`nexus-studio.yml` bleibt unverändert).

## Zweck

Aus einem fertigen Drehbuch (`sprache.json` mit Sätzen, Sprechern, Emotionen, Orten und Zeiten) stellt
`nexus3d/bibliothek/zusammenstellen.py` automatisch einen Produktionsplan zusammen:

- Einstellungen im Takt der Referenz (Schnitt an Phrasengrenzen, Dauer nach Stilprofil)
- Welt und Licht je Ort, Einführung jedes neuen Orts mit Flug oder Totale
- Kamera (Einstellung, Objektiv, Winkel) und Kamerabewegung, verteilt nach den gemessenen Anteilen
- Figuren im Bild mit Rolle (Sprecher, Zuhörer, Darsteller), Animation, Mimik, Requisit, Lippensynchronität
- Untertitel-Einblendungen (1–2 Wörter), Geräusche, Atmosphäre, Musikbett, Stimm-Anweisung je Satz
- Abgleich mit den Zielwerten (`plan["abgleich"]`)

```
python3 -m nexus3d.bibliothek.zusammenstellen --sprache sprache.json --figuren nexus/studio/figuren.json \
        --stil nexus_schnell --out plan.json
```

## Kataloge (`nexus3d/bibliothek/katalog/`)

| Datei | Inhalt |
|---|---|
| `referenz_messung.json` | Nur Messwerte der zwei Referenzvideos (Schnitte, Kamera, Ton, Untertitel, Bild) und des Hybrid-Laufs 3 |
| `stil.json` | Stilprofile `nexus_schnell` (nah an Referenz A) und `nexus_welt` (nah an Referenz B), Erzählregeln |
| `kamera.json` | 16 Kameraeinstellungen mit Auslösern, Schnittregeln |
| `figuren.json` | Proportionen der Blockfiguren, Kleidung, Haare, 12 Mimiken, Mundformen nach Rhubarb |
| `animationen.json` | 25 Bewegungen mit Quelle (prozedural, CMU-Mocap, handanimiert) und deutschen Auslösewörtern |
| `welten.json` | 13 Welten, 5 Lichtstimmungen, Objekte für Inserts |
| `ton.json` | Geräusche mit Auslösern, Atmosphären, Musikbetten, Mischwerte |
| `stimmen.json` | Stimmprofile (Zielwerte), Emotion → Qwen3-TTS-Anweisung |
| `werkzeuge.json` | Kostenlose Werkzeuge mit Lizenzstatus |

## Analysewerkzeuge (`nexus3d/bibliothek/analyse/`)

`schnitte.py`, `ton.py`, `ocr.py`, `bogen.py` vermessen weitere Referenzvideos lokal (OpenCV, SciPy, Tesseract).
Referenzvideos selbst werden **nicht** ins Repository gelegt.

## Grenzen

- Gespeichert werden nur Messwerte und eigene Regeln, keine Bilder, Töne, Texte, Stimmen oder Figuren der Referenz.
- Wortzeiten werden noch aus der Satzdauer geschätzt; später echte Wortzeiten (faster-whisper/WhisperX).
- Der Plan ist die Grundlage für den nächsten Rendertest; der Renderer liest ihn noch nicht.

## Bausteine (Stand 6. Dezember 2026, getestet in `tests/test_bibliothek.py`)

| Modul | Zweck | Prüfung |
|---|---|---|
| `posen.py` | 24 Bewegungen (Gehen, Rennen, Springen, Zeigen, Winken, Jubeln, Schock, Achselzucken, Kopfschütteln, Facepalm, Hinfallen, Sitzen, Geben, Husten …) im Pose-zu-Pose-Stil mit Ausholen und Überschwingen; `Spur` blendet Clipwechsel weich über | Test + 2D-Vorschau aller Bewegungen |
| `klang.py` | Eigene Geräusche (Whoosh, Pop, Boing, Aufprall, Schock, UI-Piep, Schritte, Konfetti, Menge) und Musikbetten (verspielt, Spannung, Triumph, traurig), synthetisch, lizenzfrei; Mischung mit Ducking und Lautheit | Probe-Mix: −14,6 LUFS, Musik 16,0 dB unter Sprache, Mitte/Seite-Abstand 18,4 dB (Referenz A: 17,5 dB) |
| `kamera_bewegung.py` | Zoom-/Schwenkkurve je Einstellung mit gemessenen Stärken, Ruck bei Schock | Test der Stärken und Gesamtdauer |
| `effekte.py` | Comic-Effekte über dem Bild: Schweißtropfen, Ausrufe-/Fragezeichen, Zzz, Sterne, Herz, Dampf, Speedlines, Aufprall-Blitz; Zuordnung Mimik → Effekt | Test + Vorschaubild |
| `untertitel_stil.py` | Untertitel im Referenzstil als ASS | Testbild neben Referenzbild |
| `stimmanalyse.py`, `stimmabgleich.py` | Stimm-Messung und Kandidatentest | Workflow `nexus-stimmabgleich.yml` |

| `blender/hy_posen.py` | Adapter: wendet die Bewegungen auf die Blockfiguren an (Rumpf, Kopf, Beine, Arme per Quaternion, Hüpfen, Hocke) und die 12 Mimiken (Mundwinkel, Mundöffnung, Brauen, Augen) mit weicher Überblendung; `hy_anim.py` bleibt unverändert | Render-Test `nexus-posentest.yml` |
| `blender/posenszene.py` | Szenentest: Nex läuft über den Schulhof, stoppt, zeigt, erschrickt, jubelt, schaut sich um und rennt los; Vorwärtsweg passend zur Schrittlänge (kein Fußrutschen), Tempo wird mit derselben Überblendung wie die Beine an- und abgebremst; Mimik je Abschnitt; Kamera Verfolgung/halbnah/nah mit weichem Nachführen und harten Schnitten; Körperdrehung zur Kamera mit Ausgleichsschritt beim Anhalten; Kamerarahmen automatisch aus Kopf, Händen und Schultern der ganzen Einstellung (erhobene Arme bleiben im Bild); Handy-Requisit ausgeblendet; teilbar mit `--von/--bis` | Render-Test `nexus-posenszene.yml` (Branch `nexus-posenszene`) |
| `stimmfix.py` | Hörvergleich mit identischem Text und Fixierung der Stimme: eigene Aufnahme als feste Vorlage (Qwen3-TTS-Base), feste Nachbearbeitung, Wiederholbarkeit über 3 Seeds | Workflow `nexus-stimmfix.yml` |

Noch offen: Kamerakurven in den Renderer, CC0-Geräusche als Ersatz für synthetische.

## Sprachen: Deutsch und Englisch

Deutsch bleibt der Bestand und der Standard; Englisch kommt als zusätzliche Sprache dazu. Dieselbe Geschichte kann in beiden Sprachen produziert werden, ohne Figuren, Animationen oder Bildstil zu ändern.

| Baustein | Aufgabe |
|---|---|
| `katalog/sprachen.json` | Alles, was sich je Sprache ändert: Schlüsselwörter für Gesten, Welten und Requisiten; Regeln für Ausrufe, Gruppen, Gehen, Wendungen; Untertitel-Regeln; englische Stimm-Anweisungen und Stimmkandidaten; Redewendungen und Humor-Regeln (de → en); sprachgebundene Geräusche und Lautmalerei |
| `sprache.py` | Sprachumschaltung: liest mehrsprachige Drehbücher, liefert die Satzliste je Sprache, prüft Übertragungen auf deutsche Reste, schlägt englische Gegenstücke für Jugendsprache vor |
| `zusammenstellen.py --lang de\|en` | Bild aus dem Text der Inszenierungssprache (Deutsch), Zeiten, Untertitel, Stimm-Anweisungen und Geräusche aus der Zielsprache; Schnitte liegen auf Wortgrenzen der Zielsprache. `bildfolge(plan)` prüft, dass beide Fassungen Bild für Bild gleich sind |
| `stimmabgleich.py --sprache en` | englische Erzählstimme: Muttersprachler-Stimmen des Modells (Ryan, Aiden) und drei englische VoiceDesign-Entwürfe, gleiche Messung wie Deutsch |
| `aussprache.py` | Aussprache-Prüfung mit faster-whisper (MIT): Sprachsicherheit und Wortfehlerrate je Kandidat, als Hilfe zum Finden von Akzenten |
| `klang.py` | zusätzlich `glocke_schule_us` (amerikanische Schulklingel), wird in englischen Fassungen statt der deutschen Schulglocke benutzt |
| `beispiele/handy_zweisprachig.json` | Beispiel-Drehbuch in beiden Sprachen |
| Workflow `nexus-stimmabgleich-en.yml` | Hörvergleich der englischen Stimmkandidaten, Ergebnis im Branch `nexus-stimmabgleich-en` |

Drehbuchformat je Satz: `{"texte": {"de": "…", "en": "…"}, "zeiten": {"de": [t0, t1], "en": [t0, t1]}, "sprecher", "emotion", "ort"}`.
Die bisherige Form (`text`, `t0`, `t1`) bleibt gültig und ergibt genau denselben Plan wie vorher (Test `test_deutsch_unveraendert`).

Übertragen heißt anpassen, nicht wörtlich übersetzen: gleiche Satzzahl und Reihenfolge, Pointe ans Satzende, englische Jugendsprache („Digga“ → „bro“, „Ich so:“ → „and I'm like:“). Die tägliche Pipeline ist davon nicht berührt.

