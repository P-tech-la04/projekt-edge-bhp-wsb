"""
Konwersatorium 4: Zintegrowany system MVP na urządzeniu brzegowym (Edge AI)
Łączy:
  1. Pobieranie klatek wyłącznie do ulotnej pamięci RAM (Privacy by Design / RODO).
  2. Detekcję osób (YOLOv8n ONNX lub fallback OpenCV HOG+SVM).
  3. Rozpoznawanie znaków drogowych / BHP (kolor HSV + kształt konturu).
  4. Kontrolę wirtualnych stref bezpieczeństwa ROI (ostrzegawcza i krytyczna).
  5. Wysyłkę zanonimizowanej telemetrii JSON do panelu operatora BHP (HTTP POST).
  6. Natychmiastowe kasowanie klatki wideo z pamięci (del frame) — 0 B zapisu na dysku.

Autor: Paweł Kołecki (nr indeksu: 84474)
Uczelnia: Uniwersytet WSB Merito w Gdańsku
Prowadzący: S. Guzik
"""

import os
import time
import json
import argparse
import urllib.request
import numpy as np
import cv2

from konw3_znaki_i_yolo_edge import wykryj_znaki_kolor_ksztalt, generuj_klatke_testowa_hala

try:
    from ultralytics import YOLO
except ImportError:
    YOLO = None


def wyslij_telemetrie(url: str, payload: dict):
    """Wysyła lekki, zanonimizowany komunikat JSON do serwera dashboardu BHP."""
    dane = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=dane,
        headers={"Content-Type": "application/json"},
        method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=0.5) as resp:
            return resp.status == 200
    except Exception:
        return False


def sprawdz_strefy(bbox_xyxy, roi_warn: np.ndarray, roi_crit: np.ndarray) -> str:
    """Zwraca status osoby na podstawie punktu styku stóp: 'CRIT', 'WARN' lub 'SAFE'."""
    x1, y1, x2, y2 = bbox_xyxy
    stopy = (float((x1 + x2) / 2.0), float(y2))
    if cv2.pointPolygonTest(roi_crit, stopy, False) >= 0:
        return "CRIT"
    if cv2.pointPolygonTest(roi_warn, stopy, False) >= 0:
        return "WARN"
    return "SAFE"


def uruchom_system_mvp(zrodlo: str | None, model_path: str, dashboard_url: str, pokaz_okno: bool):
    model = None
    if YOLO is not None and os.path.exists(model_path):
        model = YOLO(model_path, task="detect")
        print(f"[EDGE-MVP] Załadowano model głęboki: {model_path}")
    else:
        print("[EDGE-MVP] Tryb demonstracyjny detektora (użyj --model yolov8n.onnx dla pełnej akceleracji ONNX).")
        hog = cv2.HOGDescriptor()
        hog.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector())

    cap = None
    if zrodlo:
        src = int(zrodlo) if zrodlo.isdigit() else zrodlo
        cap = cv2.VideoCapture(src)

    szer, wys = 640, 480
    roi_warn = np.array([[220, 210], [420, 210], [420, 460], [220, 460]], dtype=np.int32)
    roi_crit = np.array([[420, 210], [620, 210], [620, 460], [420, 460]], dtype=np.int32)

    ostatnia_wysylka = 0.0
    klatka_nr = 0
    print("[EDGE-MVP] System uruchomiony. Przetwarzanie wyłącznie w RAM (RODO Art. 25). Naciśnij Ctrl+C lub ESC.")

    try:
        while True:
            t_start = time.perf_counter()

            if cap is not None and cap.isOpened():
                ret, raw = cap.read()
                if not ret:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    continue
                frame = cv2.resize(raw, (szer, wys))
                del raw
            else:
                frame = generuj_klatke_testowa_hala(szer, wys)
                px = 80 + (klatka_nr * 8) % 480
                cv2.circle(frame, (px + 20, 240), 14, (200, 180, 165), -1)
                cv2.rectangle(frame, (px + 5, 256), (px + 35, 340), (30, 140, 230), -1)
                cv2.rectangle(frame, (px + 7, 340), (px + 33, 415), (40, 40, 90), -1)

            osoby_bboxes = []
            if model is not None:
                res = model.predict(frame, classes=[0], imgsz=640, conf=0.45, verbose=False)[0]
                for box in res.boxes.xyxy.cpu().numpy():
                    osoby_bboxes.append(tuple(map(int, box[:4])))
            else:
                rects, _ = hog.detectMultiScale(frame, winStride=(8, 8), padding=(8, 8), scale=1.05)
                for (x, y, w, h) in rects:
                    osoby_bboxes.append((x, y, x + w, y + h))
                if cap is None:
                    px = 80 + (klatka_nr * 8) % 480
                    osoby_bboxes.append((px, 225, px + 40, 415))

            znaki = wykryj_znaki_kolor_ksztalt(frame)

            cnt_safe, cnt_warn, cnt_crit = 0, 0, 0
            for bbox in osoby_bboxes:
                st = sprawdz_strefy(bbox, roi_warn, roi_crit)
                if st == "CRIT":
                    cnt_crit += 1
                    col = (0, 0, 255)
                elif st == "WARN":
                    cnt_warn += 1
                    col = (0, 200, 255)
                else:
                    cnt_safe += 1
                    col = (0, 220, 0)

                if pokaz_okno:
                    cv2.rectangle(frame, (bbox[0], bbox[1]), (bbox[2], bbox[3]), col, 2)

            dt_ms = (time.perf_counter() - t_start) * 1000.0
            fps = 1000.0 / max(dt_ms, 0.1)

            teraz = time.time()
            if cnt_crit > 0 or (teraz - ostatnia_wysylka) >= 1.0:
                status_strefy = "ALARM_KRYTYCZNY" if cnt_crit > 0 else ("OSTRZEZENIE" if cnt_warn > 0 else "BEZPIECZNA")
                telemetria = {
                    "device_id": "EDGE-HALA-B-01",
                    "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "status": status_strefy,
                    "persons_total": len(osoby_bboxes),
                    "persons_warn_zone": cnt_warn,
                    "persons_crit_zone": cnt_crit,
                    "signs_detected": [z["typ"] for z in znaki],
                    "fps": round(fps, 1),
                    "latency_ms": round(dt_ms, 1),
                    "rodo_video_saved_bytes": 0
                }
                wyslij_telemetrie(dashboard_url, telemetria)
                ostatnia_wysylka = teraz

            if pokaz_okno:
                cv2.polylines(frame, [roi_warn], True, (0, 215, 255), 2)
                cv2.polylines(frame, [roi_crit], True, (0, 0, 255), 2)
                for z in znaki:
                    zx, zy, zw, zh = z["bbox"]
                    cv2.rectangle(frame, (zx, zy), (zx + zw, zy + zh), (255, 180, 0), 2)
                    cv2.putText(frame, z["typ"], (zx, max(15, zy - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 220, 0), 1)
                cv2.putText(frame, f"EDGE MVP | {fps:.1f} FPS | Osoby: {len(osoby_bboxes)} | Krytyczna: {cnt_crit}",
                            (10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.58, (255, 255, 255), 2)
                cv2.imshow("Edge AI BHP MVP (Brak zapisu wideo - RODO)", frame)
                if cv2.waitKey(30) & 0xFF == 27:
                    break
            else:
                time.sleep(0.03)

            del frame
            klatka_nr += 1

    except KeyboardInterrupt:
        print("\n[EDGE-MVP] Zatrzymano bezpiecznie przez operatora.")
    finally:
        if cap is not None:
            cap.release()
        if pokaz_okno:
            cv2.destroyAllWindows()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Konwersatorium 4: Zintegrowany system MVP Edge AI")
    parser.add_argument("--video", type=str, default=None, help="Plik wideo .mp4 lub indeks kamery (0)")
    parser.add_argument("--model", type=str, default="yolov8n.onnx", help="Ścieżka do modelu YOLOv8n ONNX")
    parser.add_argument("--url", type=str, default="http://127.0.0.1:8080/api/telemetry", help="Adres API dashboardu")
    parser.add_argument("--show", action="store_true", help="Pokaż lokalne okno diagnostyczne")
    args = parser.parse_args()

    uruchom_system_mvp(args.video, args.model, args.url, args.show)
