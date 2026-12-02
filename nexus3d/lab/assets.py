"""Fertige Assets für den Lab-Test: Quellen, feste Versionen, Lizenzen, Download mit Prüfsummen.

Nur Assets, deren Lizenz Speicherung und Nutzung in einem öffentlichen Repository erlaubt (CC0).
Läuft im GitHub-Runner (braucht Internet). Ergebnis: assets/ + assets/assets.json + Lizenznachweise.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path

UA = {"User-Agent": "nexus-social-free-lab/0.3 (+https://github.com/morskijuniormax-cpu/nexus-social-free)"}

# Feste Commits, damit jeder Lauf exakt dieselben Dateien nutzt (Charakter-Kontinuität).
KAYKIT = {
    "kaykit_adventurers": {
        "repo": "https://github.com/KayKit-Game-Assets/KayKit-Character-Pack-Adventures-1.0",
        "commit": "672074b73ba276876a19e8816ecdc5241817ab47",
        "paths": ["addons/kaykit_character_pack_adventures/Characters/gltf",
                  "addons/kaykit_character_pack_adventures/LICENSE.txt"],
        "license": "CC0 1.0 (LICENSE.txt im Paket)",
        "author": "Kay Lousberg (KayKit)",
    },
    "kaykit_restaurant": {
        "repo": "https://github.com/KayKit-Game-Assets/KayKit-Restaurant-Bits-1.0",
        "commit": "153c8a7535b48237854cb54ff6890679f8c574d1",
        "paths": ["addons/kaykit_restaurant_bits/Assets/gltf",
                  "addons/kaykit_restaurant_bits/Assets/LICENSE.txt"],
        "license": "CC0 1.0 (LICENSE.txt im Paket)",
        "author": "Kay Lousberg (KayKit)",
    },
    "kaykit_furniture": {
        "repo": "https://github.com/KayKit-Game-Assets/KayKit-Furniture-Bits-1.0",
        "commit": "96d5930a8dbdb363409bbc2d3341718b00e17c9c",
        "paths": ["addons/kaykit_furniture_bits/Assets/gltf",
                  "addons/kaykit_furniture_bits/Assets/LICENSE.txt"],
        "license": "CC0 1.0 (LICENSE.txt im Paket)",
        "author": "Kay Lousberg (KayKit)",
    },
}

# OpenGameArt: Lizenz steht auf der Seite; die Seite wird als Nachweis mitgespeichert.
OGA = {
    "cat_pilot": {
        "page": "https://opengameart.org/content/cat-pilot-rigged-animated",
        "files": ["CatPilot.blend", "catPilotTex.png"],
        "license": "CC0 (laut OpenGameArt-Seite, 'Released under the public domain')",
        "author": "Tomcat94",
    },
    "quaternius_animals_vol2": {
        "page": "https://opengameart.org/node/78596",
        "files": ["Animal Pack Vol.2 by @Quaternius.zip"],
        "license": "CC0 (laut OpenGameArt-Seite)",
        "author": "Quaternius",
    },
}


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _get(url: str, dest: Path | None = None, tries: int = 3) -> bytes:
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=120) as r:
                data = r.read()
            if dest:
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
            return data
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 + 3 * i)
    raise RuntimeError(f"Download fehlgeschlagen: {url}: {last}")


def oga_file_links(html: str) -> dict[str, str]:
    """Alle Datei-Links (/sites/default/files/...) einer OpenGameArt-Seite: Dateiname → URL."""
    out = {}
    for href in re.findall(r'href="([^"]*/sites/default/files/[^"]+)"', html):
        url = urllib.parse.urljoin("https://opengameart.org/", href)
        name = urllib.parse.unquote(url.rsplit("/", 1)[-1])
        out.setdefault(name, url)
    return out


def _git_sparse(repo: str, commit: str, paths: list[str], dest: Path):
    tmp = dest.parent / (dest.name + "_git")
    shutil.rmtree(tmp, ignore_errors=True)
    run = lambda *a: subprocess.run(a, check=True, capture_output=True, text=True)  # noqa: E731
    run("git", "clone", "-q", "--filter=blob:none", "--no-checkout", repo, str(tmp))
    run("git", "-C", str(tmp), "sparse-checkout", "set", "--no-cone", *paths)
    run("git", "-C", str(tmp), "checkout", "-q", commit)
    dest.mkdir(parents=True, exist_ok=True)
    for p in paths:
        src = tmp / p
        tgt = dest / Path(p).name
        if src.is_dir():
            shutil.copytree(src, tgt, dirs_exist_ok=True)
        elif src.exists():
            shutil.copy2(src, tgt)
    shutil.rmtree(tmp, ignore_errors=True)


def prepare(out: Path) -> dict:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    proof = out / "lizenznachweise"
    proof.mkdir(exist_ok=True)
    manifest = {"created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "assets": {}}
    for key, spec in KAYKIT.items():
        entry = {"source": spec["repo"], "commit": spec["commit"], "license": spec["license"],
                 "author": spec["author"], "ok": False, "files": {}}
        try:
            _git_sparse(spec["repo"], spec["commit"], spec["paths"], out / key)
            lic = out / key / "LICENSE.txt"
            if lic.exists():
                shutil.copy2(lic, proof / f"{key}_LICENSE.txt")
                entry["license_text_cc0"] = "Creative Commons Zero" in lic.read_text(errors="ignore")
            for f in sorted((out / key).rglob("*")):
                if f.is_file() and f.suffix.lower() in (".glb", ".gltf", ".bin", ".png"):
                    entry["files"][str(f.relative_to(out))] = sha256(f)
            entry["ok"] = bool(entry["files"])
        except Exception as e:  # noqa: BLE001
            entry["error"] = str(e)[:400]
        manifest["assets"][key] = entry
    for key, spec in OGA.items():
        entry = {"source": spec["page"], "license": spec["license"], "author": spec["author"], "ok": False, "files": {}}
        try:
            html = _get(spec["page"]).decode("utf-8", "ignore")
            (proof / f"{key}_seite.html").write_text(html)
            entry["license_on_page"] = sorted(set(re.findall(r"\bCC0\b|CC-BY[\w.-]*|GPL[\w.-]*", html)))[:6]
            links = oga_file_links(html)
            entry["links_found"] = sorted(links)[:20]
            for name in spec["files"]:
                url = links.get(name) or "https://opengameart.org/sites/default/files/" + urllib.parse.quote(name)
                dest = out / key / name
                _get(url, dest)
                entry["files"][str(dest.relative_to(out))] = sha256(dest)
                entry.setdefault("urls", {})[name] = url
                if dest.suffix == ".zip":
                    shutil.unpack_archive(str(dest), str(out / key / "unzip"))
                    entry["zip_contents"] = sorted(str(p.relative_to(out / key / "unzip"))
                                                   for p in (out / key / "unzip").rglob("*") if p.is_file())[:80]
            entry["ok"] = True
        except Exception as e:  # noqa: BLE001
            entry["error"] = str(e)[:400]
        manifest["assets"][key] = entry
    (out / "assets.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1))
    return manifest
