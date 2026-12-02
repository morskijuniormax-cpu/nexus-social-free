"""Lokale Bedienoberfläche (nur Python-Standardbibliothek): http://127.0.0.1:8765

Alle Werte kommen aus den echten job.json-Dateien; nichts wird simuliert.
"""
from __future__ import annotations

import json
import platform
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .config import DATA
from .warteschlange import Produktion, hinzufuegen, status

SEITE = """<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>NEXUS Studio</title><style>
body{font:15px system-ui,sans-serif;background:#0d1117;color:#e6edf3;margin:0;padding:24px;max-width:1000px}
h1{font-size:22px;margin:0 0 16px}button{background:#238636;color:#fff;border:0;border-radius:6px;padding:9px 14px;margin:0 6px 8px 0;font-weight:600;cursor:pointer}
button.g{background:#30363d}button.r{background:#da3633}input{background:#161b22;color:#e6edf3;border:1px solid #30363d;border-radius:6px;padding:8px;width:220px}
.k{display:grid;grid-template-columns:repeat(5,1fr);gap:10px;margin:16px 0}.k div{background:#161b22;border:1px solid #30363d;border-radius:8px;padding:10px}
.k b{display:block;font-size:22px}.bar{height:8px;background:#30363d;border-radius:4px;overflow:hidden;margin:3px 0 8px}.bar i{display:block;height:100%;background:#2f81f7}
table{width:100%;border-collapse:collapse;font-size:13px}td,th{text-align:left;padding:6px;border-bottom:1px solid #21262d}.ok{color:#3fb950}.f{color:#f85149}
.job{background:#161b22;border:1px solid #30363d;border-radius:8px;padding:12px;margin-bottom:10px}small{color:#8b949e}</style></head><body>
<h1>NEXUS Studio – automatische Videoproduktion</h1>
<div><button onclick="cmd('start')">START</button><button class="g" onclick="cmd('pause')">PAUSE</button><button class="g" onclick="cmd('weiter')">WEITER</button>
<button class="r" onclick="cmd('stop')">STOP</button></div>
<div><input id="thema" placeholder="Thema (leer = automatisch)"><button onclick="neu(1)">NEUES VIDEO</button>
<input id="n" type="number" value="5" min="1" max="50" style="width:60px"><button onclick="neu(+document.getElementById('n').value)">MEHRERE VIDEOS</button>
<button class="g" onclick="cmd('ordner')">ORDNER ÖFFNEN</button></div>
<div class="k"><div>Status<b id="modus">–</b></div><div>Fertig<b id="fertig">0</b></div><div>Wartend<b id="wartend">0</b></div>
<div>Fehlgeschlagen<b id="fehl">0</b></div><div>Gesamtzeit<b id="zeit">0 s</b><small id="mittel"></small></div></div>
<div id="laufend"></div><h3>Letzte Aufträge</h3><table id="liste"></table><p><small id="ordner"></small></p>
<script>
async function cmd(c){const r=await fetch('/api/'+c,{method:'POST'});const j=await r.json();if(j.meldung)alert(j.meldung);tick()}
async function neu(n){const t=document.getElementById('thema').value;await fetch('/api/neu?n='+n+'&thema='+encodeURIComponent(t),{method:'POST'});document.getElementById('thema').value='';tick()}
function fmt(s){s=Math.round(s||0);return s>=60?Math.floor(s/60)+' min '+(s%60)+' s':s+' s'}
const ST=['recherche','skript','stimme','szenen','untertitel','audio','render','qualitaet'];
async function tick(){const s=await (await fetch('/api/status')).json();
modus.textContent={laeuft:'läuft',pausiert:'pausiert',gestoppt:'gestoppt'}[s.modus]||s.modus;fertig.textContent=s.fertig;wartend.textContent=s.wartend;fehl.textContent=s.fehlgeschlagen;
zeit.textContent=fmt(s.laufzeit_s);mittel.textContent=s.mittlere_zeit_s?'Ø '+fmt(s.mittlere_zeit_s)+' pro Video':'';ordner.textContent='Fertige Videos: '+s.ordner;
laufend.innerHTML=s.laufend.map(j=>{const now=Date.now()/1000;return '<div class="job"><b>'+j.thema+'</b> <small>'+j.kategorie+' · Stufe: '+(j.stufe||'')+' · '+fmt(now-j.start)+'</small>'+
ST.map(n=>{const st=j.stufen[n];let p=st&&st.dauer_s!=null?100:(j.fortschritt[n]!=null?j.fortschritt[n]:(st?5:0));return '<div><small>'+n+(st&&st.dauer_s!=null?' – '+st.dauer_s+' s':'')+'</small><div class="bar"><i style="width:'+p+'%"></i></div></div>'}).join('')+'</div>'}).join('');
liste.innerHTML='<tr><th>Thema</th><th>Zustand</th><th>Videolänge</th><th>Produktionszeit</th><th>Datei / Fehler</th></tr>'+s.letzte.map(j=>'<tr><td>'+j.thema+'</td><td class="'+(j.zustand=='fertig'?'ok':(j.zustand=='läuft'?'':'f'))+'">'+j.zustand+'</td><td>'+(j.dauer_video_s?j.dauer_video_s+' s':'')+'</td><td>'+(j.gesamt_s?fmt(j.gesamt_s):'')+'</td><td><small>'+(j.datei||j.fehler||'')+'</small></td></tr>').join('')}
tick();setInterval(tick,1500)</script></body></html>"""


def ordner_oeffnen() -> str:
    p = str(DATA / "fertig")
    cmd = {"Darwin": ["open", p], "Windows": ["explorer", p]}.get(platform.system(), ["xdg-open", p])
    try:
        subprocess.Popen(cmd)
        return ""
    except OSError:
        return f"Ordner: {p}"


def serve(port: int = 8765, arbeiter: int | None = None, autostart: bool = False):
    prod = Produktion(arbeiter)
    if autostart:
        prod.start()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _json(self, d, code=200):
            b = json.dumps(d, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            u = urlparse(self.path)
            if u.path == "/":
                b = SEITE.encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)
            elif u.path == "/api/status":
                self._json(status(prod))
            else:
                self._json({"fehler": "unbekannt"}, 404)

        def do_POST(self):
            u = urlparse(self.path)
            q = parse_qs(u.query)
            a = u.path.rsplit("/", 1)[-1]
            if a in ("start", "pause", "weiter", "stop"):
                getattr(prod, a)()
                self._json({"modus": prod.modus})
            elif a == "neu":
                try:
                    ids = hinzufuegen((q.get("thema", [""])[0] or None), max(1, min(50, int(q.get("n", ["1"])[0]))))
                    self._json({"ids": ids})
                except Exception as e:  # noqa: BLE001
                    self._json({"meldung": str(e)}, 400)
            elif a == "ordner":
                self._json({"meldung": ordner_oeffnen()})
            else:
                self._json({"fehler": "unbekannt"}, 404)

    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    print(f"NEXUS Studio läuft: http://127.0.0.1:{port}  (Strg+C beendet)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        prod.stop()
