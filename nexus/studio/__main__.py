"""NEXUS Studio – Befehle:

  python -m nexus.studio ui [--port 8765] [--arbeiter 2] [--autostart]
  python -m nexus.studio add [--thema "Emu-Krieg"] [--anzahl 5]
  python -m nexus.studio run [--anzahl N]            # Warteschlange abarbeiten (ohne UI), danach Ende
  python -m nexus.studio produce [--thema X]         # genau ein Video, sofort
  python -m nexus.studio status
"""
from __future__ import annotations

import argparse
import json
import sys
import time

from . import config


def main(argv=None):
    ap = argparse.ArgumentParser(prog="nexus.studio")
    sub = ap.add_subparsers(dest="cmd", required=True)
    u = sub.add_parser("ui"); u.add_argument("--port", type=int, default=8765); u.add_argument("--arbeiter", type=int); u.add_argument("--autostart", action="store_true")
    a = sub.add_parser("add"); a.add_argument("--thema"); a.add_argument("--anzahl", type=int, default=1)
    r = sub.add_parser("run"); r.add_argument("--anzahl", type=int, default=0); r.add_argument("--arbeiter", type=int)
    p = sub.add_parser("produce"); p.add_argument("--thema"); p.add_argument("--kategorie")
    sub.add_parser("status")
    cp = sub.add_parser("clips-pruefen"); cp.add_argument("--clips")
    tp = sub.add_parser("tagesplan")
    jn = sub.add_parser("job-neu"); jn.add_argument("--thema"); jn.add_argument("--kategorie")
    jn.add_argument("--modus", default="story", choices=["story", "wissen"]); jn.add_argument("--besetzung", default="")
    jn.add_argument("--drehbuch", default="", help="fertiges Drehbuch (JSON aus der Werkstatt) statt Live-Skript")
    ww = sub.add_parser("werkstatt"); ww.add_argument("--idee", default=""); ww.add_argument("--kategorie", default="Eigene Idee")
    ww.add_argument("--besetzung", default=""); ww.add_argument("--out", required=True); ww.add_argument("--modell", default="")
    ww.add_argument("--belegt", default="", help="Datei mit bereits verwendeten Ideen (eine je Zeile), für neue Ideen")
    wb = sub.add_parser("bewerten"); wb.add_argument("--ein", required=True); wb.add_argument("--out", required=True)
    wb.add_argument("--modell", default="")
    wb.add_argument("--zweit", action="store_true", help="zweiter Richter: mit der vorherigen Bewertung dieses Laufs kombinieren")
    wu = sub.add_parser("ueberarbeiten"); wu.add_argument("--ein", required=True); wu.add_argument("--out", required=True)
    wu.add_argument("--modell", default="")
    js = sub.add_parser("skript"); js.add_argument("--job", required=True)
    jv = sub.add_parser("stimme"); jv.add_argument("--job", required=True); jv.add_argument("--teil", type=int, default=0); jv.add_argument("--von", type=int, default=1)
    jw = sub.add_parser("welt"); jw.add_argument("--job", required=True); jw.add_argument("--teil", type=int, default=0); jw.add_argument("--von", type=int, default=1)
    jf = sub.add_parser("fertig"); jf.add_argument("--job", required=True)
    x = ap.parse_args(argv)
    config.ensure_dirs()

    if x.cmd == "ui":
        from .ui import serve
        serve(x.port, x.arbeiter, x.autostart)
    elif x.cmd == "add":
        from .warteschlange import hinzufuegen
        print(json.dumps(hinzufuegen(x.thema, x.anzahl), ensure_ascii=False))
    elif x.cmd == "werkstatt":
        from pathlib import Path
        from .produktion import besetzung_fuer
        from .werkstatt import schreibe_drehbuch
        bes = [b for b in x.besetzung.split(",") if b.strip()] or (besetzung_fuer(x.idee) if x.idee else [])
        belegt = Path(x.belegt).read_text().splitlines() if x.belegt and Path(x.belegt).exists() else []
        d = schreibe_drehbuch(x.idee, x.kategorie, bes, x.modell, belegt)
        Path(x.out).write_text(json.dumps(d, ensure_ascii=False, indent=1))
        print(json.dumps({k: d.get(k) for k in ("id", "titel", "woerter", "pruef_fehler", "dauer_s", "werkstatt")}, ensure_ascii=False))
        return 0 if d["saetze"] else 1
    elif x.cmd in ("bewerten", "ueberarbeiten"):
        from pathlib import Path
        d = json.loads(Path(x.ein).read_text())
        if x.cmd == "bewerten":
            from .bewertung import bewerte
            d = bewerte(d, x.modell, zweit=x.zweit)
            b = d["bewertung"]
            print(json.dumps({k: b.get(k) for k in ("gesamt", "entscheidung", "noten", "modell_noten", "abzuege", "code_fehler",
                                                     "verstaendnis", "dauer_s")}, ensure_ascii=False, indent=1))
        else:
            from .werkstatt import ueberarbeite
            d = ueberarbeite(d, x.modell)
            print(json.dumps({k: d.get(k) for k in ("titel", "woerter", "versuch", "pruef_fehler", "werkstatt")}, ensure_ascii=False))
        Path(x.out).write_text(json.dumps(d, ensure_ascii=False, indent=1))
        return 0
    elif x.cmd == "produce":
        from .produktion import produziere
        job = produziere(x.thema, x.kategorie)
        print(json.dumps(job, ensure_ascii=False, indent=1))
        return 0 if job.get("zustand") == "fertig" else 1
    elif x.cmd == "run":
        from .warteschlange import Produktion, hinzufuegen, status, wartend
        if x.anzahl:
            hinzufuegen(None, x.anzahl)
        prod = Produktion(x.arbeiter)
        prod.start()
        while any((config.DATA / "warteschlange").iterdir()) or prod.aktiv:
            time.sleep(2)
        prod.stop()
        s = status(prod)
        print(json.dumps({k: s[k] for k in ("fertig", "fehlgeschlagen", "mittlere_zeit_s", "laufzeit_s", "ordner")}, ensure_ascii=False))
        return 0 if s["fehlgeschlagen"] == 0 else 1
    elif x.cmd in ("job-neu", "skript", "stimme", "welt", "fertig"):
        from pathlib import Path
        from . import produktion as P
        if x.cmd == "job-neu":
            print(P.job_anlegen(x.thema or None, x.kategorie or None, x.modus,
                                [b for b in x.besetzung.split(",") if b.strip()] or None, x.drehbuch or None))
            return 0
        jd = Path(x.job)
        try:
            if x.cmd == "skript":
                r = P.phase_skript(jd)
                print(json.dumps({k: r.get(k) for k in ("titel", "woerter", "versuch", "pruef_fehler", "dauer_s")}, ensure_ascii=False))
            elif x.cmd == "welt":
                r = P.phase_welt_teil(jd, x.teil, x.von)
                r.pop("einzeln", None)
                print(json.dumps(r, ensure_ascii=False))
            elif x.cmd == "stimme":
                print(json.dumps(P.phase_stimme_teil(jd, x.teil, x.von), ensure_ascii=False))
            else:
                r = P.phase_fertig(jd)
                print(json.dumps(r, ensure_ascii=False, indent=1))
                return 0 if r.get("zustand") == "fertig" else 1
        except Exception as e:  # noqa: BLE001
            print(json.dumps(P._fehler(jd, e), ensure_ascii=False, indent=1))
            return 1
    elif x.cmd == "clips-pruefen":
        from pathlib import Path
        from .szenen import pruefe_bibliothek
        r = pruefe_bibliothek(Path(x.clips) if x.clips else config.CLIPS)
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return 0 if r["ok"] else 1
    elif x.cmd == "tagesplan":
        print(json.dumps(config.tagesplan(), ensure_ascii=False))
    elif x.cmd == "status":
        from .warteschlange import status
        print(json.dumps(status(), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
