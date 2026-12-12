"""
Konwersatorium 4: Lokalny serwer odbiorczy telemetrii i Panel Operatora BHP (Dashboard Web)
Uruchamia serwer HTTP na porcie 8080 (zero zewnętrznych zależności — czysta biblioteka standardowa Python).
Odbiera wyłącznie zanonimizowane komunikaty JSON (0 B obrazu wideo — pełna zgodność z RODO).

Autor: Paweł Kołecki (nr indeksu: 84474)
Uczelnia: Uniwersytet WSB Merito w Gdańsku
Prowadzący: S. Guzik
"""

import json
from http.server import BaseHTTPRequestHandler, HTTPServer

OSTATNI_STAN = {
    "device_id": "EDGE-HALA-B-01",
    "timestamp": "Oczekiwanie na dane z urządzenia brzegowego...",
    "status": "BEZPIECZNA",
    "persons_total": 0,
    "persons_warn_zone": 0,
    "persons_crit_zone": 0,
    "signs_detected": [],
    "fps": 0.0,
    "latency_ms": 0.0,
    "rodo_video_saved_bytes": 0
}
HISTORIA_ALARMOW = []

HTML_STRONA = """<!DOCTYPE html>
<html lang="pl">
<head>
  <meta charset="UTF-8">
  <title>Panel Operatora BHP — Edge AI Monitoring</title>
  <style>
    body { font-family: 'Segoe UI', Arial, sans-serif; background: #0f172a; color: #f8fafc; margin: 0; padding: 24px; }
    .container { max-width: 920px; margin: 0 auto; }
    .header { display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #334155; padding-bottom: 14px; }
    .badge-rodo { background: #064e3b; color: #6ee7b7; padding: 6px 12px; border-radius: 6px; font-size: 13px; font-weight: bold; }
    .status-box { margin: 20px 0; padding: 24px; border-radius: 12px; text-align: center; font-size: 26px; font-weight: bold; }
    .BEZPIECZNA { background: #14532d; border: 2px solid #22c55e; color: #dcfce7; }
    .OSTRZEZENIE { background: #78350f; border: 2px solid #f59e0b; color: #fef3c7; }
    .ALARM_KRYTYCZNY { background: #7f1d1d; border: 2px solid #ef4444; color: #fee2e2; }
    .grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin-bottom: 20px; }
    .card { background: #1e293b; padding: 16px; border-radius: 10px; border: 1px solid #334155; }
    .card-title { font-size: 12px; color: #94a3b8; text-transform: uppercase; }
    .card-val { font-size: 28px; font-weight: bold; margin-top: 6px; }
    .log { background: #1e293b; padding: 16px; border-radius: 10px; border: 1px solid #334155; font-family: monospace; font-size: 13px; }
  </style>
</head>
<body>
  <div class="container">
    <div class="header">
      <div>
        <h2 style="margin:0;">System Nadzoru Stref BHP — Edge AI</h2>
        <small style="color:#94a3b8;">Autor: Paweł Kołecki (84474) | Uniwersytet WSB Merito w Gdańsku</small>
      </div>
      <div class="badge-rodo">RODO Privacy by Design: 0 B zapisanego wideo</div>
    </div>

    <div id="statusBox" class="status-box BEZPIECZNA">STATUS STREFY: BEZPIECZNA</div>

    <div class="grid">
      <div class="card"><div class="card-title">Osoby w kadrze</div><div id="pTotal" class="card-val">0</div></div>
      <div class="card"><div class="card-title">Strefa ostrzegawcza</div><div id="pWarn" class="card-val">0</div></div>
      <div class="card"><div class="card-title">Strefa krytyczna</div><div id="pCrit" class="card-val">0</div></div>
      <div class="card"><div class="card-title">Wydajność Edge</div><div id="fpsVal" class="card-val">0 FPS</div></div>
    </div>

    <div class="log">
      <div><strong>Wykryte znaki drogowe/BHP:</strong> <span id="signsVal">brak</span></div>
      <div style="margin-top:6px;"><strong>Ostatni pakiet JSON:</strong> <span id="tsVal">-</span> | Opóźnienie: <span id="latVal">0</span> ms</div>
      <hr style="border-color:#334155; margin:12px 0;">
      <div><strong>Ostatnie zdarzenia alarmowe:</strong></div>
      <ul id="alarmList" style="margin:8px 0 0 18px; padding:0;"></ul>
    </div>
  </div>

  <script>
    async function odswiez() {
      try {
        const res = await fetch('/api/status');
        const data = await res.json();
        const st = data.state;
        const box = document.getElementById('statusBox');
        box.className = 'status-box ' + st.status;
        box.textContent = 'STATUS STREFY: ' + st.status.replace('_', ' ');
        document.getElementById('pTotal').textContent = st.persons_total;
        document.getElementById('pWarn').textContent = st.persons_warn_zone;
        document.getElementById('pCrit').textContent = st.persons_crit_zone;
        document.getElementById('fpsVal').textContent = st.fps + ' FPS';
        document.getElementById('signsVal').textContent = (st.signs_detected && st.signs_detected.length) ? st.signs_detected.join(', ') : 'brak';
        document.getElementById('tsVal').textContent = st.timestamp;
        document.getElementById('latVal').textContent = st.latency_ms;

        const ul = document.getElementById('alarmList');
        ul.innerHTML = '';
        (data.alarms || []).slice(-6).reverse().forEach(item => {
          const li = document.createElement('li');
          li.textContent = item;
          ul.appendChild(li);
        });
      } catch (e) {}
    }
    setInterval(odswiez, 500);
    odswiez();
  </script>
</body>
</html>
"""


class DashboardHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return

    def do_GET(self):
        if self.path == "/api/status":
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            body = json.dumps({"state": OSTATNI_STAN, "alarms": HISTORIA_ALARMOW}).encode("utf-8")
            self.wfile.write(body)
        else:
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(HTML_STRONA.encode("utf-8"))

    def do_POST(self):
        if self.path == "/api/telemetry":
            length = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(length).decode("utf-8")
            dane = json.loads(raw)
            OSTATNI_STAN.update(dane)
            if dane.get("status") == "ALARM_KRYTYCZNY":
                wpis = f"[{dane.get('timestamp')}] ALARM KRYTYCZNY — osób w strefie maszyny: {dane.get('persons_crit_zone')}"
                if not HISTORIA_ALARMOW or HISTORIA_ALARMOW[-1] != wpis:
                    HISTORIA_ALARMOW.append(wpis)
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"ok": true}')


if __name__ == "__main__":
    host, port = "127.0.0.1", 8080
    print(f"[DASHBOARD BHP] Uruchomiono panel operatora pod adresem: http://{host}:{port}")
    HTTPServer((host, port), DashboardHandler).serve_forever()
