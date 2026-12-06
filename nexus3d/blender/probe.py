"""Dispatcher for the Quality probe workflow: --modus portraet -> portraet.py, --modus bilder -> film.py with --liste.
Keeps the workflow file stable while the scripts change."""
import os
import runpy
import sys

HIER = os.path.dirname(os.path.abspath(__file__))
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
modus = ARGS[ARGS.index("--modus") + 1] if "--modus" in ARGS else "portraet"
skript = {"portraet": "portraet.py", "bilder": "film.py"}.get(modus, "portraet.py")
print("INFO Modus", modus, "->", skript, flush=True)
runpy.run_path(os.path.join(HIER, skript), run_name="__main__")
