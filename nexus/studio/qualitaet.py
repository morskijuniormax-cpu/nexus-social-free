"""Automatische Qualitätskontrolle des fertigen Videos (10 Prüfungen, alle gemessen, nichts geschätzt)."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from .config import FPS, H, MIN_SEK, W


def _rate(r: str) -> float:
    a, _, b = r.partition("/")
    return float(a) / float(b or 1)


def _probe(p: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(p)],
                       capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr[-400:])
    return json.loads(r.stdout)


def _analyse(p: Path) -> dict:
    """Ein Dekodierdurchlauf: Schwarzbilder, Standbilder, Stille, Lautheit, Dekodierfehler."""
    r = subprocess.run(["ffmpeg", "-nostdin", "-v", "info", "-i", str(p),
                        "-vf", "blackdetect=d=0.5:pix_th=0.08,freezedetect=n=0.001:d=4",
                        "-af", "silencedetect=n=-45dB:d=2.5,ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True)
    e = r.stderr
    lufs = re.findall(r"I:\s+(-?[\d.]+) LUFS", e)
    tp = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", e)
    return {"rc": r.returncode,
            "schwarz": [(float(a), float(b)) for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", e)],
            "stand": len(re.findall(r"freeze_start", e)),
            "stille": [float(x) for x in re.findall(r"silence_duration: ([\d.]+)", e)],
            "lufs": float(lufs[-1]) if lufs else None, "true_peak": float(tp[-1]) if tp else None,
            "fehler": [l for l in e.splitlines() if re.search(r"error|corrupt|invalid", l, re.I)][:5]}


def pruefe(video: Path, sprache: dict, ass: Path, shots: list[dict], clips_dir: Path) -> dict:
    checks = {}

    def c(name, ok, wert):
        checks[name] = {"ok": bool(ok), "wert": wert}

    if not video.exists() or video.stat().st_size < 100_000:
        c("abspielbar", False, "Datei fehlt oder zu klein")
        return {"bestanden": False, "checks": checks}
    pr = _probe(video)
    v = next((s for s in pr["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in pr["streams"] if s["codec_type"] == "audio"), None)
    dauer = float(pr["format"]["duration"])
    an = _analyse(video)
    c("1_dauer_min_61s", dauer >= MIN_SEK, round(dauer, 2))
    c("2_aufloesung_1080x1920_h264", v and v["width"] == W and v["height"] == H and v["codec_name"] == "h264"
      and abs(_rate(v["r_frame_rate"]) - FPS) < 0.01, f"{v and v['width']}x{v and v['height']} {v and v['codec_name']} {v and v['r_frame_rate']}")
    c("3_audio_vorhanden", a is not None and float(a.get("duration", dauer)) > dauer - 1, a and a["codec_name"])
    fehl = [s["text"][:40] for s in sprache["saetze"] if not s["ok"]]
    c("4_stimme_vollstaendig", not fehl and sprache["dauer_s"] <= dauer + 0.5, fehl or f"{len(sprache['saetze'])} Sätze")
    ass_txt = ass.read_text() if ass.exists() else ""
    c("5_untertitel_vorhanden", ass_txt.count("Dialogue:") > len(sprache["saetze"]), ass_txt.count("Dialogue:"))
    va = abs(float(v.get("duration", dauer)) - float(a.get("duration", dauer))) if v and a else 99
    c("6_bild_ton_synchron", va < 0.15, round(va, 3))
    schwarz = sum(b - a_ for a_, b in an["schwarz"])
    c("7_keine_schwarzen_oder_leeren_szenen", schwarz < 0.6 and an["stand"] == 0,
      {"schwarz_s": round(schwarz, 2), "standbilder": an["stand"]})
    fehlend = [s["datei"] for s in shots if not (clips_dir / s["datei"]).exists()]
    c("8_keine_fehlenden_assets", not fehlend, fehlend or len({s["datei"] for s in shots}))
    c("9_abspielbar_ohne_fehler", an["rc"] == 0 and not an["fehler"], an["fehler"] or "ok")
    c("10_lautheit_-14_LUFS", an["lufs"] is not None and -16.5 <= an["lufs"] <= -11.5 and max(an["stille"] or [0]) < 3.0,
      {"lufs": an["lufs"], "true_peak": an["true_peak"], "laengste_stille_s": max(an["stille"] or [0])})
    return {"bestanden": all(x["ok"] for x in checks.values()), "checks": checks, "dauer_s": round(dauer, 2),
            "groesse_mb": round(video.stat().st_size / 1e6, 1)}
