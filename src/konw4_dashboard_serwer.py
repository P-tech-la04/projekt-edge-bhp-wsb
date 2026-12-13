import csv
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import threading
import time

HOST = "127.0.0.1"
PORT = 8080
LOG_DIR = "logs"
CSV_PATH = os.path.join(LOG_DIR, "incydenty_bhp.csv")

LOCK = threading.Lock()
STAN = {
    "status": "BEZPIECZNA",
    "osoby_razem": 0,
    "osoby_ostrzegawcza": 0,
    "osoby_krytyczna": 0,
    "znaki_bhp": 0,
    "fps": 0.0,
    "ram_mb": 0.0,
    "zapisane_wideo_b": 0,
    "tryb_modelu": "Oczekiwanie na Edge AI...",
    "ack": False,
    "crit_start": None,
    "historia": [],
}


def inicjalizuj_csv() -> None:
    os.makedirs(LOG_DIR, exist_ok=True)
    if not os.path.exists(CSV_PATH):
        with open(CSV_PATH, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f, delimiter=";")
            writer.writerow(["czas", "zdarzenie", "status", "osoby_krytyczna", "osoby_razem", "zapisane_wideo_b"])


def dopisz_zdarzenie(opis: str, status: str, os_crit: int, os_razem: int) -> None:
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    wpis = f"[{ts}] {opis}"
    STAN["historia"].insert(0, wpis)
    STAN["historia"] = STAN["historia"][:25]
    try:
        with open(CSV_PATH, "a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f, delimiter=";")
            writer.writerow([ts, opis, status, os_crit, os_razem, 0])
    except Exception:
        pass


HTML_DASHBOARD = """<!DOCTYPE html>
<html lang="pl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Panel Operatora BHP — Edge AI</title>
<style>
  *, *::before, *::after { box-sizing: border-box; }
  body {
    margin: 0;
    padding: clamp(12px, 2vw, 24px);
    background: #0d131f;
    color: #e6edf7;
    font-family: 'Segoe UI', system-ui, -apple-system, sans-serif;
  }
  .container { max-width: 1120px; margin: 0 auto; }
  .topbar {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 10px;
    margin-bottom: 16px;
  }
  .title { font-size: clamp(1.05rem, 2.2vw, 1.45rem); font-weight: 700; }
  .rodo-badge {
    background: rgba(16, 185, 129, 0.14);
    border: 1px solid #10b981;
    color: #34d399;
    padding: 6px 12px;
    border-radius: 999px;
    font-size: 0.82rem;
    font-weight: 600;
  }
  .banner {
    padding: clamp(16px, 3vw, 26px);
    border-radius: 12px;
    font-size: clamp(1.35rem, 3.4vw, 2.25rem);
    font-weight: 800;
    letter-spacing: 0.03em;
    text-align: center;
    margin-bottom: 14px;
    transition: background-color 0.2s ease, transform 0.2s ease;
    overflow-wrap: anywhere;
  }
  .st-safe { background: #146c43; color: #ffffff; }
  .st-warn { background: #b45309; color: #ffffff; }
  .st-crit { background: #991b1b; color: #ffffff; border: 2px solid #f87171; }
  .pulse { animation: pulseAnim 1.1s infinite; }
  @keyframes pulseAnim {
    0%, 100% { box-shadow: 0 0 0 0 rgba(248, 113, 113, 0.65); }
    50% { box-shadow: 0 0 0 10px rgba(248, 113, 113, 0); }
  }
  .controls {
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    align-items: center;
    margin-bottom: 16px;
  }
  button {
    cursor: pointer;
    border: 1px solid #334155;
    background: #1e293b;
    color: #f1f5f9;
    padding: 9px 14px;
    border-radius: 8px;
    font-size: 0.88rem;
    font-weight: 600;
  }
  button:hover:not(:disabled) { background: #334155; }
  button:disabled { opacity: 0.45; cursor: not-allowed; }
  .btn-ack { background: #dc2626; border-color: #f87171; color: #fff; }
  .btn-ack:hover:not(:disabled) { background: #b91c1c; }
  .model-tag { font-size: 0.82rem; color: #94a3b8; margin-left: auto; }
  .grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(155px, 1fr));
    gap: 12px;
    margin-bottom: 18px;
  }
  .card {
    background: #151e2e;
    border: 1px solid #243044;
    border-radius: 10px;
    padding: 14px;
    min-width: 0;
  }
  .card-label {
    font-size: 0.74rem;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: #94a3b8;
    margin-bottom: 6px;
  }
  .card-val {
    font-size: clamp(1.25rem, 2.6vw, 1.75rem);
    font-weight: 700;
    color: #f8fafc;
  }
  .log-box {
    background: #151e2e;
    border: 1px solid #243044;
    border-radius: 10px;
    padding: 14px 16px;
  }
  .log-title {
    font-size: 0.9rem;
    font-weight: 700;
    color: #cbd5e1;
    margin-bottom: 10px;
  }
  ul {
    margin: 0;
    padding-left: 18px;
    max-height: 220px;
    overflow-y: auto;
    font-family: Consolas, 'Courier New', monospace;
    font-size: 0.83rem;
    line-height: 1.55;
    color: #e2e8f0;
  }
</style>
</head>
<body>
<div class="container">
  <div class="topbar">
    <div class="title">Panel Operatora BHP — Edge AI</div>
    <div class="rodo-badge" id="rodoBadge">RODO Privacy by Design: 0 B zapisanego wideo</div>
  </div>

  <div id="banner" class="banner st-safe">BEZPIECZNA</div>

  <div class="controls">
    <button id="btnAck" class="btn-ack" onclick="wyslijAck()" disabled>Potwierdź alarm (ACK)</button>
    <button id="btnAudio" onclick="przelaczDzwiek()">Dźwięk alarmu: WYŁ.</button>
    <span class="model-tag" id="trybModelu">Model: oczekiwanie...</span>
  </div>

  <div class="grid">
    <div class="card"><div class="card-label">Strefa krytyczna</div><div class="card-val" id="valCrit">0</div></div>
    <div class="card"><div class="card-label">Strefa ostrzegawcza</div><div class="card-val" id="valWarn">0</div></div>
    <div class="card"><div class="card-label">Osoby w kadrze</div><div class="card-val" id="valAll">0</div></div>
    <div class="card"><div class="card-label">Wydajność Edge</div><div class="card-val" id="valFps">0.0 FPS</div></div>
    <div class="card"><div class="card-label">Znaki BHP</div><div class="card-val" id="valZnaki">0</div></div>
    <div class="card"><div class="card-label">Pamięć RAM Edge</div><div class="card-val" id="valRam">0 MB</div></div>
  </div>

  <div class="log-box">
    <div class="log-title">Ostatnie zdarzenia alarmowe (rejestr zanonimizowany CSV):</div>
    <ul id="listaZdarzen"><li>Brak incydentów w bieżącej sesji.</li></ul>
  </div>
</div>

<script>
let audioWl = false;
let audioCtx = null;

function przelaczDzwiek() {
  audioWl = !audioWl;
  if (audioWl && !audioCtx) {
    audioCtx = new (window.AudioContext || window.webkitAudioContext)();
  }
  document.getElementById('btnAudio').textContent = audioWl ? 'Dźwięk alarmu: WŁ.' : 'Dźwięk alarmu: WYŁ.';
}

function piknijAlarm() {
  if (!audioWl || !audioCtx) return;
  try {
    const osc = audioCtx.createOscillator();
    const gain = audioCtx.createGain();
    osc.type = 'sine';
    osc.frequency.value = 880;
    gain.gain.value = 0.12;
    osc.connect(gain);
    gain.connect(audioCtx.destination);
    osc.start();
    osc.stop(audioCtx.currentTime + 0.14);
  } catch (e) {}
}

async function wyslijAck() {
  await fetch('/api/ack', { method: 'POST' });
  odswiez();
}

async function odswiez() {
  try {
    const r = await fetch('/api/status');
    const d = await r.json();
    const banner = document.getElementById('banner');
    const btnAck = document.getElementById('btnAck');

    if (d.status === 'ALARM_KRYTYCZNY') {
      banner.textContent = d.ack ? 'ALARM KRYTYCZNY (ACK)' : 'ALARM KRYTYCZNY';
      banner.className = d.ack ? 'banner st-crit' : 'banner st-crit pulse';
      btnAck.disabled = d.ack;
      if (!d.ack) piknijAlarm();
    } else if (d.status === 'OSTRZEZENIE') {
      banner.textContent = 'OSTRZEŻENIE — STREFA BLISKA';
      banner.className = 'banner st-warn';
      btnAck.disabled = true;
    } else {
      banner.textContent = 'BEZPIECZNA';
      banner.className = 'banner st-safe';
      btnAck.disabled = true;
    }

    document.getElementById('valCrit').textContent = d.osoby_krytyczna;
    document.getElementById('valWarn').textContent = d.osoby_ostrzegawcza;
    document.getElementById('valAll').textContent = d.osoby_razem;
    document.getElementById('valFps').textContent = d.fps.toFixed(1) + ' FPS';
    document.getElementById('valZnaki').textContent = d.znaki_bhp;
    document.getElementById('valRam').textContent = d.ram_mb.toFixed(0) + ' MB';
    document.getElementById('trybModelu').textContent = 'Silnik: ' + d.tryb_modelu;
    document.getElementById('rodoBadge').textContent =
      'RODO Privacy by Design: ' + d.zapisane_wideo_b + ' B zapisanego wideo';

    const ul = document.getElementById('listaZdarzen');
    if (d.historia && d.historia.length > 0) {
      ul.innerHTML = '';
      d.historia.forEach(item => {
        const li = document.createElement('li');
        li.textContent = item;
        ul.appendChild(li);
      });
    }
  } catch (e) {}
}

setInterval(odswiez, 450);
odswiez();
</script>
</body>
</html>
"""


class HandlerBHP(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return

    def _wyslij_json(self, kod: int, obiekt: dict) -> None:
        dane = json.dumps(obiekt, ensure_ascii=False).encode("utf-8")
        self.send_response(kod)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(dane)))
        self.end_headers()
        self.wfile.write(dane)

    def do_GET(self):
        if self.path == "/" or self.path.startswith("/index"):
            html = HTML_DASHBOARD.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)
        elif self.path == "/api/status":
            with LOCK:
                kopia = dict(STAN)
                kopia["historia"] = list(STAN["historia"])
            self._wyslij_json(200, kopia)
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path == "/api/telemetry":
            dl = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(dl).decode("utf-8") if dl > 0 else "{}"
            try:
                dane = json.loads(body)
            except json.JSONDecodeError:
                self.send_error(400)
                return

            with LOCK:
                poprzedni = STAN["status"]
                nowy = dane.get("status", "BEZPIECZNA")
                os_crit = int(dane.get("osoby_krytyczna", 0))
                os_warn = int(dane.get("osoby_ostrzegawcza", 0))
                os_all = int(dane.get("osoby_razem", 0))

                STAN["status"] = nowy
                STAN["osoby_krytyczna"] = os_crit
                STAN["osoby_ostrzegawcza"] = os_warn
                STAN["osoby_razem"] = os_all
                STAN["znaki_bhp"] = int(dane.get("znaki_bhp", 0))
                STAN["fps"] = float(dane.get("fps", 0.0))
                STAN["ram_mb"] = float(dane.get("ram_mb", 0.0))
                STAN["zapisane_wideo_b"] = int(dane.get("zapisane_wideo_b", 0))
                if "tryb_modelu" in dane:
                    STAN["tryb_modelu"] = str(dane["tryb_modelu"])

                if nowy == "ALARM_KRYTYCZNY" and poprzedni != "ALARM_KRYTYCZNY":
                    STAN["crit_start"] = time.time()
                    STAN["ack"] = False
                    dopisz_zdarzenie(
                        f"ALARM KRYTYCZNY — wejście w strefę maszyny (osób: {os_crit})",
                        nowy,
                        os_crit,
                        os_all,
                    )
                elif nowy == "OSTRZEZENIE" and poprzedni == "BEZPIECZNA":
                    dopisz_zdarzenie(
                        f"OSTRZEŻENIE — zbliżenie do strefy niebezpiecznej (osób: {os_warn})",
                        nowy,
                        os_crit,
                        os_all,
                    )
                elif nowy == "BEZPIECZNA" and poprzedni != "BEZPIECZNA":
                    if STAN["crit_start"] is not None:
                        czas_trwania = time.time() - STAN["crit_start"]
                        STAN["crit_start"] = None
                        STAN["ack"] = False
                        dopisz_zdarzenie(
                            f"POWRÓT DO STANU BEZPIECZNEGO — czas naruszenia: {czas_trwania:.1f} s",
                            nowy,
                            os_crit,
                            os_all,
                        )
                    else:
                        STAN["ack"] = False
                        dopisz_zdarzenie("POWRÓT DO STANU BEZPIECZNEGO", nowy, os_crit, os_all)

            self._wyslij_json(200, {"ok": True})

        elif self.path == "/api/ack":
            with LOCK:
                STAN["ack"] = True
                dopisz_zdarzenie(
                    "POTWIERDZENIE OPERATORA (ACK) — alarm przyjęty do obsługi",
                    STAN["status"],
                    STAN["osoby_krytyczna"],
                    STAN["osoby_razem"],
                )
            self._wyslij_json(200, {"ok": True})
        else:
            self.send_error(404)


if __name__ == "__main__":
    inicjalizuj_csv()
    serwer = ThreadingHTTPServer((HOST, PORT), HandlerBHP)
    print(f"[DASHBOARD BHP] Uruchomiono panel operatora pod adresem: http://{HOST}:{PORT}")
    print(f"[DASHBOARD BHP] Rejestr zanonimizowanych incydentów (0 B wideo): {CSV_PATH}")
    try:
        serwer.serve_forever()
    except KeyboardInterrupt:
        print("\n[DASHBOARD BHP] Zamykanie serwera.")
        serwer.server_close()