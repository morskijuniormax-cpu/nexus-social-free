"""CLI: python -m nexus3d.lab prepare|evaluate|voice"""
import argparse
import json
import sys
from pathlib import Path


def main(argv=None):
    ap = argparse.ArgumentParser(prog="nexus3d.lab")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare", help="CC0-Assets laden, Prüfsummen und Lizenznachweise")
    p.add_argument("--out", default="assets")
    e = sub.add_parser("evaluate", help="Renderzeiten, MP4-Proben, Kontaktbögen, Vergleich")
    e.add_argument("--frames", default="frames")
    e.add_argument("--out", default="lab_out")
    e.add_argument("--assets", default="assets")
    e.add_argument("--voice", default="voice")
    v = sub.add_parser("voice", help="Qwen3-TTS-Hörprobe")
    v.add_argument("--out", default="voice")
    a = ap.parse_args(argv)
    if a.cmd == "prepare":
        from .assets import prepare
        m = prepare(Path(a.out))
        print(json.dumps({k: {"ok": x["ok"], "files": len(x["files"]), "error": x.get("error")}
                          for k, x in m["assets"].items()}, ensure_ascii=False, indent=1))
        need = ("kaykit_adventurers", "kaykit_restaurant", "kaykit_furniture")
        return 0 if all(m["assets"][k]["ok"] for k in need) else 1
    if a.cmd == "evaluate":
        from .bench import evaluate
        rep = evaluate(Path(a.frames), Path(a.out), Path(a.assets), Path(a.voice))
        print((Path(a.out) / "LAB_BERICHT.md").read_text())
        return 0 if any(i.get("frames_rendered") for i in rep["engines"].values()) else 1
    from .voice_probe import run
    rep = run(Path(a.out))
    print(json.dumps(rep, ensure_ascii=False, indent=1)[:4000])
    return 0 if any(k.get("ok") for k in rep["kandidaten"]) else 1


if __name__ == "__main__":
    sys.exit(main())
