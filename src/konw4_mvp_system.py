import argparse
import json
import os
import time
import urllib.request
import cv2
import numpy as np
import psutil

try:
    from ultralytics import YOLO
except ImportError:
    YOLO = None

DEFAULT_ROI_WARN = np.array([[220, 210], [420, 210], [420, 480], [220, 480]], dtype=np.int32)
DEFAULT_ROI_CRIT = np.array([[420, 210], [620, 210], [620, 480], [420, 480]], dtype=np.int32)


def generuj_klatke_testowa_hala(szer: int, wys: int) -> np.ndarray:
    frame = np.full((wys, szer, 3), (42, 46, 52), dtype=np.uint8)
    cv2.rectangle(frame, (0, 200), (szer, wys), (58, 62, 68), -1)
    cv2.rectangle(frame, (445, 220), (605, 465), (75, 80, 92), -1)
    cv2.putText(frame, "STREFA MASZYNY CNC-01", (450, 245), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (200, 200, 210), 1)
    cx, cy, r = 95, 105, 34
    pts = []
    for k in range(8):
        ang = np.deg2rad(22.5 + k * 45)
        pts.append([int(cx + r * np.cos(ang)), int(cy + r * np.sin(ang))])
    cv2.fillPoly(frame, [np.array(pts, dtype=np.int32)], (25, 25, 220))
    cv2.putText(frame, "STOP", (cx - 24, cy + 6), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2)
    return frame


def wykryj_znaki_kolor_ksztalt(frame: np.ndarray) -> list[dict]:
    blurred = cv2.GaussianBlur(frame, (5, 5), 0)
    hsv = cv2.cvtColor(blurred, cv2.COLOR_BGR2HSV)

    mask_r1 = cv2.inRange(hsv, np.array([0, 150, 95]), np.array([8, 255, 255]))
    mask_r2 = cv2.inRange(hsv, np.array([172, 150, 95]), np.array([180, 255, 255]))
    mask_red = cv2.bitwise_or(mask_r1, mask_r2)

    mask_yel = cv2.inRange(hsv, np.array([18, 145, 110]), np.array([34, 255, 255]))

    kernel = np.ones((5, 5), np.uint8)
    mask_red = cv2.morphologyEx(mask_red, cv2.MORPH_CLOSE, cv2.morphologyEx(mask_red, cv2.MORPH_OPEN, kernel))
    mask_yel = cv2.morphologyEx(mask_yel, cv2.MORPH_CLOSE, cv2.morphologyEx(mask_yel, cv2.MORPH_OPEN, kernel))

    wykryte = []
    maks_pole = frame.shape[0] * frame.shape[1] * 0.22

    for maska, etykieta, min_v, max_v in (
        (mask_red, "ZNAK_STOP", 6, 10),
        (mask_yel, "ZNAK_OSTRZEGAWCZY_BHP", 3, 4),
    ):
        kontury, _ = cv2.findContours(maska, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for cnt in kontury:
            pole = cv2.contourArea(cnt)
            if pole < 1800 or pole > maks_pole:
                continue
            x, y, w, h = cv2.boundingRect(cnt)
            proporcje = w / float(max(h, 1))
            if not (0.78 <= proporcje <= 1.28):
                continue
            otoczka = cv2.convexHull(cnt)
            pole_otoczki = cv2.contourArea(otoczka)
            if pole_otoczki <= 0 or (pole / pole_otoczki) < 0.84:
                continue
            obwod = cv2.arcLength(cnt, True)
            approx = cv2.approxPolyDP(cnt, 0.03 * obwod, True)
            if min_v <= len(approx) <= max_v:
                wykryte.append({"typ": etykieta, "bbox": (x, y, x + w, y + h)})

    return wykryte


def sprawdz_strefy(bbox_xyxy, roi_warn: np.ndarray, roi_crit: np.ndarray) -> str:
    x1, y1, x2, y2 = bbox_xyxy
    stopy = (float((x1 + x2) / 2.0), float(y2))
    if cv2.pointPolygonTest(roi_crit, stopy, False) >= 0:
        return "CRIT"
    if cv2.pointPolygonTest(roi_warn, stopy, False) >= 0:
        return "WARN"
    return "SAFE"


def wyslij_telemetrie(url: str, payload: dict) -> None:
    try:
        dane = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=dane,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=0.35):
            pass
    except Exception:
        pass


def uruchom_system_mvp(zrodlo: str | None, model_path: str, dashboard_url: str, pokaz_okno: bool):
    model = None
    tryb_modelu = "HOG + SVM (Fallback)"
    if YOLO is not None and os.path.exists(model_path):
        model = YOLO(model_path, task="detect")
        tryb_modelu = f"YOLOv8n ({os.path.basename(model_path)})"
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
    stan_roi = {
        "roi_warn": DEFAULT_ROI_WARN.copy(),
        "roi_crit": DEFAULT_ROI_CRIT.copy(),
        "kalibracja": False,
        "punkty": [],
    }

    nazwa_okna = "Edge AI BHP MVP (Brak zapisu wideo - RODO)"

    def obsluga_myszy(event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN and stan_roi["kalibracja"]:
            stan_roi["punkty"].append([int(x), int(y)])
            if len(stan_roi["punkty"]) == 4:
                stan_roi["roi_crit"] = np.array(stan_roi["punkty"], dtype=np.int32)
                stan_roi["punkty"] = []
                stan_roi["kalibracja"] = False
                print("[EDGE-MVP] Zaktualizowano wielokąt strefy krytycznej ROI.")

    if pokaz_okno:
        cv2.namedWindow(nazwa_okna)
        cv2.setMouseCallback(nazwa_okna, obsluga_myszy)

    ostatnia_wysylka = 0.0
    poprzedni_status = None
    klatka_nr = 0
    proces = psutil.Process(os.getpid())
    print("[EDGE-MVP] System uruchomiony. Przetwarzanie wyłącznie w RAM (RODO Art. 25).")
    print("[EDGE-MVP] Klawisze: [C] kalibracja strefy krytycznej 4 kliknięciami | [R] reset stref | [ESC] wyjście.")

    try:
        while True:
            t_start = time.perf_counter()
            klatka_nr += 1

            if cap is not None:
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
            statusy_osob = []
            for bbox in osoby_bboxes:
                st = sprawdz_strefy(bbox, stan_roi["roi_warn"], stan_roi["roi_crit"])
                statusy_osob.append(st)
                if st == "CRIT":
                    cnt_crit += 1
                elif st == "WARN":
                    cnt_warn += 1
                else:
                    cnt_safe += 1

            status_strefy = (
                "ALARM_KRYTYCZNY"
                if cnt_crit > 0
                else ("OSTRZEZENIE" if cnt_warn > 0 else "BEZPIECZNA")
            )

            dt = max(time.perf_counter() - t_start, 1e-6)
            fps = 1.0 / dt
            ram_mb = proces.memory_info().rss / (1024 * 1024)

            teraz = time.time()
            if status_strefy != poprzedni_status or (teraz - ostatnia_wysylka) >= 0.35:
                wyslij_telemetrie(
                    dashboard_url,
                    {
                        "status": status_strefy,
                        "osoby_razem": len(osoby_bboxes),
                        "osoby_ostrzegawcza": cnt_warn,
                        "osoby_krytyczna": cnt_crit,
                        "znaki_bhp": len(znaki),
                        "fps": round(fps, 1),
                        "ram_mb": round(ram_mb, 1),
                        "zapisane_wideo_b": 0,
                        "tryb_modelu": tryb_modelu,
                    },
                )
                ostatnia_wysylka = teraz
                poprzedni_status = status_strefy

            if pokaz_okno:
                cv2.polylines(frame, [stan_roi["roi_warn"]], True, (0, 215, 255), 2)
                cv2.polylines(frame, [stan_roi["roi_crit"]], True, (0, 0, 255), 2)

                for (x1, y1, x2, y2), st in zip(osoby_bboxes, statusy_osob):
                    kolor = (0, 0, 255) if st == "CRIT" else ((0, 215, 255) if st == "WARN" else (0, 220, 80))
                    cv2.rectangle(frame, (x1, y1), (x2, y2), kolor, 2)
                    cv2.circle(frame, (int((x1 + x2) / 2), y2), 4, kolor, -1)

                for z in znaki:
                    zx1, zy1, zx2, zy2 = z["bbox"]
                    cv2.rectangle(frame, (zx1, zy1), (zx2, zy2), (255, 180, 0), 2)
                    cv2.putText(frame, z["typ"], (zx1, max(zy1 - 6, 15)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 180, 0), 1)

                cv2.rectangle(frame, (0, 0), (szer, 34), (20, 24, 30), -1)
                cv2.putText(
                    frame,
                    f"EDGE MVP | {fps:.1f} FPS | Osoby: {len(osoby_bboxes)} | Krytyczna: {cnt_crit}",
                    (10, 23),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.56,
                    (240, 245, 250),
                    2,
                )

                if stan_roi["kalibracja"]:
                    cv2.putText(
                        frame,
                        f"KALIBRACJA ROI: kliknij 4 narozniki ({len(stan_roi['punkty'])}/4)",
                        (10, wys - 14),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.52,
                        (0, 230, 255),
                        2,
                    )
                    for px_pt, py_pt in stan_roi["punkty"]:
                        cv2.circle(frame, (px_pt, py_pt), 5, (0, 230, 255), -1)
                else:
                    cv2.putText(
                        frame,
                        "[C] Kalibruj strefe  [R] Reset  [ESC] Wyjscie",
                        (10, wys - 12),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.44,
                        (180, 190, 205),
                        1,
                    )

                cv2.imshow(nazwa_okna, frame)
                key = cv2.waitKey(1) & 0xFF
                if key in (27, ord("q"), ord("Q")):
                    break
                elif key in (ord("c"), ord("C")):
                    stan_roi["kalibracja"] = True
                    stan_roi["punkty"] = []
                elif key in (ord("r"), ord("R")):
                    stan_roi["kalibracja"] = False
                    stan_roi["punkty"] = []
                    stan_roi["roi_warn"] = DEFAULT_ROI_WARN.copy()
                    stan_roi["roi_crit"] = DEFAULT_ROI_CRIT.copy()

            del frame

    except KeyboardInterrupt:
        pass
    finally:
        if cap is not None:
            cap.release()
        if pokaz_okno:
            cv2.destroyAllWindows()
        print("[EDGE-MVP] Zatrzymano system brzegowy.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Edge AI BHP MVP")
    parser.add_argument("--video", type=str, default=None, help="Indeks kamery (np. 0) lub sciezka do wideo")
    parser.add_argument("--model", type=str, default="yolov8n.onnx", help="Sciezka do modelu YOLOv8n ONNX")
    parser.add_argument("--dashboard", type=str, default="http://127.0.0.1:8080/api/telemetry", help="URL API dashboardu")
    parser.add_argument("--show", action="store_true", help="Pokaz okno podgladu na zywo")
    args = parser.parse_args()
    uruchom_system_mvp(args.video, args.model, args.dashboard, args.show)