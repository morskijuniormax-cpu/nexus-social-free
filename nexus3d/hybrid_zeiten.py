"""NEXUS Hybrid: misst die tatsächliche Produktionszeit eines Laufs über die GitHub-API.

Wanduhrzeit = Start des Workflow-Laufs bis jetzt (Ende des Schnitts).
Runner-Minuten = Summe der Laufzeiten aller Jobs (kostenlos bei öffentlichen Repositorys).
Dazu Stufen (Plan, Hintergründe, Figuren, Schnitt) und Render-Statistik aus den Logs der Runner.

Aufruf: python3 hybrid_zeiten.py --logs DIR --qc video_qc.json --plan plan.json --out zeiten.json
Umgebung: GITHUB_TOKEN, GITHUB_REPOSITORY, GITHUB_RUN_ID
"""
import argparse, glob, json, os, time, urllib.request
from datetime import datetime, timezone


def api(pfad):
    req = urllib.request.Request(f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}/{pfad}",
                                 headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
                                          "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp() if s else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--logs"); ap.add_argument("--qc"); ap.add_argument("--plan"); ap.add_argument("--out")
    a = ap.parse_args()
    jetzt = time.time()
    rid = os.environ["GITHUB_RUN_ID"]
    run = api(f"actions/runs/{rid}")
    jobs = []
    seite = 1
    while True:
        r = api(f"actions/runs/{rid}/jobs?per_page=100&page={seite}")
        jobs += r["jobs"]
        if len(jobs) >= r.get("total_count", 0) or not r["jobs"]:
            break
        seite += 1
    start = ts(run.get("run_started_at") or run["created_at"])
    stufen = {}
    runner_s = 0.0
    for j in jobs:
        s0 = ts(j.get("started_at")); s1 = ts(j.get("completed_at")) or jetzt
        if not s0:
            continue
        runner_s += s1 - s0
        name = j["name"].split(" ")[0].split("(")[0].strip()
        st = stufen.setdefault(name, {"jobs": 0, "erster_start_s": None, "letztes_ende_s": None, "runner_s": 0.0})
        st["jobs"] += 1
        st["runner_s"] += s1 - s0
        st["erster_start_s"] = round(s0 - start, 1) if st["erster_start_s"] is None else min(st["erster_start_s"], round(s0 - start, 1))
        st["letztes_ende_s"] = round(s1 - start, 1) if st["letztes_ende_s"] is None else max(st["letztes_ende_s"], round(s1 - start, 1))
    for st in stufen.values():
        st["runner_s"] = round(st["runner_s"], 1)
        st["dauer_wand_s"] = round(st["letztes_ende_s"] - st["erster_start_s"], 1)
    render = {"figuren": [], "platten": []}
    for f in glob.glob(os.path.join(a.logs, "**", "log_*.json"), recursive=True):
        d = json.load(open(f))
        n = len(d.get("bilder", []))
        eintrag = {"welt": d["welt"], "job": d["job"], "bilder": n, "render_s": d.get("render_s"), "aufbau_s": d.get("aufbau_s"),
                   "s_pro_bild": round(d["render_s"] / n, 2) if n else None}
        render["figuren" if d["modus"] == "figuren" else "platten"].append(eintrag)
    alle = render["figuren"]
    fb = sum(e["bilder"] for e in alle)
    fr = sum(e["render_s"] or 0 for e in alle)
    plan = json.load(open(a.plan))
    qc = json.load(open(a.qc)) if a.qc and os.path.exists(a.qc) else {}
    out = {
        "lauf": run.get("run_number"), "wanduhr_s": round(jetzt - start, 1), "wanduhr_min": round((jetzt - start) / 60, 1),
        "runner_minuten": round(runner_s / 60, 1), "stufen": stufen,
        "video": {"dauer_s": plan["dauer"], "ausgabebilder_30fps": plan["statistik"]["ausgabebilder"],
                  "figurenbilder_15fps": plan["statistik"]["figurbilder"], "shots": plan["statistik"]["shots"],
                  "teile": plan["statistik"]["teile"], "hintergruende": plan["statistik"]["platten"], "runner_figuren": plan["jobs"]},
        "render": {"figurenbilder": fb, "figuren_render_s": round(fr, 1), "s_pro_figurenbild": round(fr / fb, 2) if fb else None,
                   "platten": render["platten"], "figuren_jobs": sorted(alle, key=lambda e: e["job"])},
        "qc": qc,
    }
    json.dump(out, open(a.out, "w"), ensure_ascii=False, indent=1)
    print(json.dumps({k: out[k] for k in ("wanduhr_min", "runner_minuten", "stufen")}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
