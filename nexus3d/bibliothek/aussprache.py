"""Aussprache-Prüfung für Stimmkandidaten: Wie sicher erkennt ein Spracherkenner die Sprache, und wie genau
versteht er den Text? Hilft, Akzente und undeutliche Stellen zu finden, ersetzt aber nicht das Hören.

Werkzeug: faster-whisper (MIT), Modell "small", CPU int8 – kostenlos im GitHub-Runner.
  sprache_p : Wahrscheinlichkeit der erwarteten Sprache (1.0 = eindeutig)
  wer       : Wortfehlerrate gegen den Solltext (0 = jedes Wort verstanden)

Aufruf: python -m nexus3d.bibliothek.aussprache --rangliste ergebnis/rangliste.json --ordner ergebnis/stimmen
        --sprache en --text "..." [--top 12]
"""
import argparse
import json
import re
from pathlib import Path


def _woerter(t):
    t = t.lower().replace("’", "'")
    return re.findall(r"[a-zäöüß0-9']+", t)


def wer(soll, ist):
    """Wortfehlerrate per Levenshtein auf Wortebene."""
    a, b = _woerter(soll), _woerter(ist)
    d = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        vor, d[0] = d[0], i
        for j in range(1, len(b) + 1):
            alt = d[j]
            d[j] = min(d[j] + 1, d[j - 1] + 1, vor + (a[i - 1] != b[j - 1]))
            vor = alt
    return round(d[len(b)] / max(1, len(a)), 3)


def pruefen(dateien, sprache, text, modell="small"):
    from faster_whisper import WhisperModel
    m = WhisperModel(modell, device="cpu", compute_type="int8")
    out = {}
    for p in dateien:
        _, info = m.transcribe(str(p), language=None, beam_size=1, vad_filter=False)  # nur Spracherkennung
        segs, _ = m.transcribe(str(p), language=sprache, beam_size=5)
        ist = " ".join(s.text.strip() for s in segs)
        probs = dict(info.all_language_probs or [])
        out[Path(p).name] = {"erkannt": info.language, "sprache_p": round(float(probs.get(sprache, 0.0)), 3),
                             "wer": wer(text, ist), "transkript": ist}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rangliste", required=True)
    ap.add_argument("--ordner", required=True)
    ap.add_argument("--sprache", required=True)
    ap.add_argument("--text", required=True)
    ap.add_argument("--top", type=int, default=12)
    a = ap.parse_args()
    r = json.loads(Path(a.rangliste).read_text(encoding="utf-8"))
    dateien = [Path(a.ordner) / x["datei"] for x in r["rangliste"][:a.top] if (Path(a.ordner) / x["datei"]).exists()]
    erg = pruefen(dateien, a.sprache, a.text)
    for x in r["rangliste"]:
        if x["datei"] in erg:
            x["aussprache"] = erg[x["datei"]]
    Path(a.rangliste).write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    zeilen = ["", "## Aussprache-Prüfung (faster-whisper small)", "",
              "Sprachsicherheit = wie eindeutig der Erkenner die Sprache hört; Wortfehler = Anteil nicht verstandener Wörter.", "",
              "| Datei | erkannt | Sprachsicherheit | Wortfehler |", "|---|---|---|---|"]
    for name, e in erg.items():
        zeilen.append(f"| {name} | {e['erkannt']} | {e['sprache_p']} | {e['wer']} |")
    print("\n".join(zeilen))
    return zeilen


if __name__ == "__main__":
    main()
