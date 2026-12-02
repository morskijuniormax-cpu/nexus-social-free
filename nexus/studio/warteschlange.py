"""Produktionswarteschlange mit START/STOP/PAUSE/WEITER.

Parallelität: standardmäßig 2 Arbeiter. Die Stimme (größter Speicherverbraucher) wird nur EINMAL geladen und per
Sperre geteilt; dadurch überlappen sich automatisch Vertonung von Video B und Rendern von Video A (Pipeline),
ohne den Rechner mit zwei TTS-Modellen zu überlasten.
"""
from __future__ import annotations

import json
import os
import threading
import time
import uuid
from pathlib import Path

from . import config
from .config import DATA


class _GeteilteStimme:
    def __init__(self):
        self._lock = threading.Lock()
        self._s = None

    def _lade(self):
        if self._s is None:
            from .stimme import Stimme
            self._s = Stimme()
        return self._s

    def saetze_erzeugen(self, *a, **k):
        with self._lock:
            return self._lade().saetze_erzeugen(*a, **k)

    @property
    def cfg(self):
        return self._lade().cfg

    @property
    def load_s(self):
        return self._s.load_s if self._s else 0


def hinzufuegen(thema: str | None = None, anzahl: int = 1) -> list[str]:
    from .produktion import kategorie_von, thema_waehlen
    config.ensure_dirs()
    ids, reserviert = [], set()
    for _ in range(anzahl):
        if thema:
            t, k = thema, kategorie_von(thema)
        else:
            t, k = thema_waehlen(reserviert)
        reserviert.add(t)
        qid = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
        (DATA / "warteschlange" / f"{qid}.json").write_text(json.dumps({"id": qid, "thema": t, "kategorie": k,
                                                                         "angelegt": time.time()}, ensure_ascii=False))
        ids.append(qid)
    return ids


def wartend() -> list[dict]:
    config.ensure_dirs()
    return [json.loads(p.read_text()) for p in sorted((DATA / "warteschlange").glob("*.json"))]


class Produktion:
    def __init__(self, arbeiter: int | None = None):
        self.arbeiter = arbeiter or int(os.environ.get("NEXUS_ARBEITER", "2"))
        self.modus = "gestoppt"          # laeuft | pausiert | gestoppt
        self.threads: list[threading.Thread] = []
        self.stimme = _GeteilteStimme()
        self.lock = threading.Lock()
        self.aktiv: dict[str, str] = {}  # thread → job-id
        self.start_zeit = None

    # Steuerung
    def start(self):
        if self.modus == "laeuft":
            return
        if self.modus == "pausiert":
            self.modus = "laeuft"
            return
        config.ensure_dirs()
        for p in (DATA / "warteschlange").glob("*.laeuft"):  # nach Absturz/Stopp wieder einreihen
            p.rename(p.with_suffix(".json"))
        self.modus = "laeuft"
        self.start_zeit = self.start_zeit or time.time()
        self.threads = [t for t in self.threads if t.is_alive()]
        namen = {t.name for t in self.threads}
        for i in range(self.arbeiter):
            if f"arbeiter-{i}" not in namen:
                t = threading.Thread(target=self._loop, name=f"arbeiter-{i}", daemon=True)
                t.start()
                self.threads.append(t)

    def pause(self):
        if self.modus == "laeuft":
            self.modus = "pausiert"

    def weiter(self):
        if self.modus == "pausiert":
            self.modus = "laeuft"

    def stop(self):
        self.modus = "gestoppt"

    def _stopp_signal(self):
        while self.modus == "pausiert":
            time.sleep(0.5)
        return self.modus == "gestoppt"

    def _naechster(self):
        with self.lock:
            for p in sorted((DATA / "warteschlange").glob("*.json")):
                ziel = p.with_suffix(".laeuft")
                try:
                    p.rename(ziel)
                except FileNotFoundError:
                    continue
                return ziel
        return None

    def _loop(self):
        from .produktion import produziere
        name = threading.current_thread().name
        while self.modus != "gestoppt":
            if self.modus == "pausiert":
                time.sleep(0.5)
                continue
            q = self._naechster()
            if not q:
                time.sleep(1.0)
                continue
            auftrag = json.loads(q.read_text())
            self.aktiv[name] = auftrag["thema"]
            try:
                job = produziere(auftrag["thema"], auftrag.get("kategorie"), stimme_obj=self.stimme, stopp=self._stopp_signal)
            finally:
                self.aktiv.pop(name, None)
            if job.get("zustand") == "gestoppt":
                q.rename(q.with_suffix(".json"))  # zurück in die Warteschlange
            else:
                q.unlink(missing_ok=True)


def jobs(limit: int = 50) -> list[dict]:
    out = []
    for p in sorted((DATA / "jobs").glob("*/job.json"), reverse=True)[:limit]:
        try:
            out.append(json.loads(p.read_text()))
        except json.JSONDecodeError:
            pass
    return out


def status(prod: Produktion | None = None) -> dict:
    config.ensure_dirs()
    js = jobs(200)
    fertig = [j for j in js if j.get("zustand") == "fertig"]
    zeiten = [j["gesamt_s"] for j in fertig if j.get("gesamt_s")]
    return {"modus": prod.modus if prod else "cli", "arbeiter": prod.arbeiter if prod else 0,
            "laufend": [j for j in js if j.get("zustand") == "läuft"],
            "wartend": len(wartend()), "fertig": len(fertig),
            "fehlgeschlagen": len([j for j in js if j.get("zustand") in ("fehler", "abgelehnt")]),
            "mittlere_zeit_s": round(sum(zeiten) / len(zeiten), 1) if zeiten else None,
            "laufzeit_s": round(time.time() - prod.start_zeit, 1) if prod and prod.start_zeit else 0,
            "letzte": js[:12], "ordner": str(DATA / "fertig")}
