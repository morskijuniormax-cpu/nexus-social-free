"""CLI: python -m nexus3d plan|assemble ..."""
import argparse
import json
import sys
from pathlib import Path


def main(argv=None):
    ap = argparse.ArgumentParser(prog="nexus3d")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan", help="Story → Zeitachse, Stimmen, Ton, Untertitel")
    p.add_argument("--story", default="die_sosse_am_mund")
    p.add_argument("--out", default="build")
    p.add_argument("--models", default="voices")
    p.add_argument("--engine", default="auto", choices=["auto", "piper", "espeak", "test"])
    a = sub.add_parser("assemble", help="Frames + Ton + Untertitel → MP4, Kontaktbogen, Prüfung")
    a.add_argument("--build", default="build")
    a.add_argument("--frames", default="frames")
    a.add_argument("--out", default="output")
    a.add_argument("--preview", action="store_true", help="nur Kontaktbogen aus Stichproben-Frames")
    args = ap.parse_args(argv)
    if args.cmd == "plan":
        from .plan import plan
        tl = plan(args.story, Path(args.out), Path(args.models), args.engine)
        print(json.dumps({"frames": tl["frames"], "duration_s": tl["duration_s"], "shots": len(tl["shots"]),
                          "lines": len(tl["dialogue"]), "voices": tl["voices"],
                          "warnings": tl["warnings"][:20]}, ensure_ascii=False, indent=1))
    else:
        from .assemble import assemble, preview_sheet
        fn = preview_sheet if args.preview else assemble
        rep = fn(Path(args.build), Path(args.frames), Path(args.out))
        print(json.dumps(rep, ensure_ascii=False, indent=1))
        if not rep.get("ok"):
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
