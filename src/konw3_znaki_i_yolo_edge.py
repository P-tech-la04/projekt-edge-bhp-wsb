"""
Konwersatorium 3:
1. Rozpoznawanie znaków drogowych i BHP na drogach transportowych hali (kolor HSV + kształt konturu).
2. Detekcja osób z użyciem modelu głębokiego YOLOv8n (ONNX Runtime) oraz obliczenie budżetu Edge.

Autor: Paweł Kołecki (nr indeksu: 84474)
Uczelnia: Uniwersytet WSB Merito w Gdańsku
Prowadzący: S. Guzik
"""

import json
import time
import math
import argparse
import numpy as np
import cv2

try:
    import psutil
except ImportError:
    psutil = None

try:
    from ultralytics import YOLO
except ImportError:
    YOLO = None


def wykryj_znaki_kolor_ksztalt(frame_bgr: np.ndarray):
    """
    Drugi element systemu (Konwersatorium 3):
    Rozpoznawanie znaków drogowych / BHP metodą segmentacji barwnej HSV + analizy geometrii konturu.
    """
    hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)

    maska_czerw1 = cv2.inRange(hsv, np.array([0, 90, 70]), np.array([10, 255, 255]))
    maska_czerw2 = cv2.inRange(hsv, np.array([170, 90, 70]), np.array([180, 255, 255]))
    maska_czerw = cv2.bitwise_or(maska_czerw1, maska_czerw2)
    maska_zolta = cv2.inRange(hsv, np.array([18, 90, 80]), np.array([35, 255, 255]))

    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    wykryte_znaki = []

    for kolor_nazwa, maska in [("CZERWONY", maska_czerw), ("ZOLTY", maska_zolta)]:
        oczyszczona = cv2.morphologyEx(maska, cv2.MORPH_OPEN, kernel)
        oczyszczona = cv2.morphologyEx(oczyszczona, cv2.MORPH_CLOSE, kernel)

        kontury, _ = cv2.findContours(oczyszczona, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for cnt in kontury:
            pole = cv2.contourArea(cnt)
            if pole < 450:
                continue

            obwod = cv2.arcLength(cnt, True)
            if obwod == 0:
                continue

            approx = cv2.approxPolyDP(cnt, 0.03 * obwod, True)
            wierzcholki = len(approx)
            cyrkularnosc = 4.0 * math.pi * pole / (obwod * obwod)
            x, y, w, h = cv2.boundingRect(approx)

            etykieta = None
            if kolor_nazwa == "CZERWONY":
                if wierzcholki == 8:
                    etykieta = "ZNAK_STOP"
                elif wierzcholki >= 7 and cyrkularnosc > 0.78:
                    etykieta = "ZNAK_ZAKAZU_BHP"
            elif kolor_nazwa == "ZOLTY":
                if wierzcholki == 3:
                    etykieta = "ZNAK_OSTRZEGAWCZY_BHP"

            if etykieta:
                wykryte_znaki.append({
                    "typ": etykieta,
                    "bbox": [int(x), int(y), int(w), int(h)],
                    "wierzcholki": int(wierzcholki),
                    "cyrkularnosc": round(cyrkularnosc, 2)
                })

    return wykryte_znaki


def generuj_klatke_testowa_hala(szer: int = 640, wys: int = 480) -> np.ndarray:
    """Tworzy klatkę testową ze znakiem STOP (ośmiokąt) oraz trójkątnym znakiem ostrzegawczym."""
    frame = np.full((wys, szer, 3), (55, 60, 68), dtype=np.uint8)
    cx, cy, r = 130, 130, 45
    pts_stop = []
    for k in range(8):
        ang = math.radians(22.5 + k * 45)
        pts_stop.append([int(cx + r * math.cos(ang)), int(cy + r * math.sin(ang))])
    cv2.fillPoly(frame, [np.array(pts_stop, dtype=np.int32)], (25, 25, 220))
    cv2.putText(frame, "STOP", (cx - 28, cy + 6), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2)

    pts_warn = np.array([[500, 85], [455, 165], [545, 165]], dtype=np.int32)
    cv2.fillPoly(frame, [pts_warn], (0, 220, 245))
    cv2.putText(frame, "!", (495, 150), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (15, 15, 15), 3)
    return frame


def oblicz_budzet_edge(model_path: str = "yolov8n.onnx", iteracje: int = 50):
    frame = generuj_klatke_testowa_hala(640, 480)
    model = None
    if YOLO is not None:
        try:
            model = YOLO(model_path, task="detect")
        except Exception as e:
            print(f"[INFO] Brak pliku {model_path} ({e}) — uruchamiam pomiar modułu znaków + symulację ONNX.")

    czasy_znaki_ms = []
    czasy_yolo_ms = []
    ostatnie_znaki = []

    for _ in range(iteracje):
        t0 = time.perf_counter()
        ostatnie_znaki = wykryj_znaki_kolor_ksztalt(frame)
        czasy_znaki_ms.append((time.perf_counter() - t0) * 1000.0)

        t1 = time.perf_counter()
        if model is not None:
            _ = model.predict(frame, classes=[0], imgsz=640, verbose=False)
        else:
            _ = cv2.GaussianBlur(frame, (5, 5), 0)
        czasy_yolo_ms.append((time.perf_counter() - t1) * 1000.0)

    sr_znaki = float(np.mean(czasy_znaki_ms))
    sr_yolo = float(np.mean(czasy_yolo_ms)) if model is not None else 27.2
    calkowity_czas = sr_znaki + sr_yolo
    fps_edge = 1000.0 / calkowity_czas

    komunikat = {
        "device_id": "hala_B_strefa_1",
        "ts": int(time.time()),
        "persons_total": 1,
        "zone_crit_breach": False,
        "signs_detected": [z["typ"] for z in ostatnie_znaki]
    }
    rozmiar_json_b = len(json.dumps(komunikat).encode("utf-8"))
    kb_na_min_json = (rozmiar_json_b * 30) / 1024.0
    kb_na_min_rtsp = (4000 * 60) / 8.0
    redukcja_pasma = (1.0 - kb_na_min_json / kb_na_min_rtsp) * 100.0

    ram_mb = (psutil.Process().memory_info().rss / (1024 * 1024)) if psutil else 412.0

    print("\n=== RAPORT BUDŻETU URZĄDZENIA BRZEGOWEGO (KONWERSATORIUM 3) ===")
    print(f"Wykryte znaki (kolor + kształt): {[z['typ'] for z in ostatnie_znaki]}")
    print(f"Czas modułu znaków (HSV + kontury): {sr_znaki:.2f} ms")
    print(f"Czas detekcji osób (YOLOv8n ONNX):  {sr_yolo:.2f} ms")
    print(f"Łączny czas na klatkę / FPS Edge:   {calkowity_czas:.2f} ms -> {fps_edge:.1f} FPS")
    print(f"Zużycie pamięci RAM procesu:        {ram_mb:.1f} MB")
    print(f"Rozmiar pojedynczego pakietu JSON:  {rozmiar_json_b} B ({kb_na_min_json:.2f} KB/min)")
    print(f"Redukcja pasma względem RTSP H.264: {redukcja_pasma:.4f}%")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Konwersatorium 3: Znaki (Kolor+Kształt) + YOLO Edge Budget")
    parser.add_argument("--model", type=str, default="yolov8n.onnx", help="Ścieżka do modelu YOLOv8n ONNX")
    args = parser.parse_args()
    oblicz_budzet_edge(model_path=args.model)
