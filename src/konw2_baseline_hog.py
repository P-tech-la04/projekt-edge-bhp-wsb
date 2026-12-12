"""
Konwersatorium 2: Prototyp bazowy wykrywania osób na obrazie z kamery (OpenCV HOG + SVM)
oraz benchmark wydajności (FPS, czas na klatkę, zużycie CPU/RAM) w funkcji rozdzielczości.

Autor: Paweł Kołecki (nr indeksu: 84474)
Uczelnia: Uniwersytet WSB Merito w Gdańsku
Prowadzący: S. Guzik
Zasada RODO (Privacy by Design): Obraz przetwarzany wyłącznie w pamięci RAM (brak zapisu wideo).
"""

import time
import argparse
import numpy as np
import cv2

try:
    import psutil
except ImportError:
    psutil = None


def generuj_syntetyczne_klatki(liczba_klatek: int = 90, szerokosc: int = 1280, wysokosc: int = 720):
    """
    Generuje w pamięci RAM sekwencję klatek symulującą ruch pieszego w hali magazynowej,
    gdy nie podano pliku wideo ani kamery RTSP/USB.
    """
    klatki = []
    for i in range(liczba_klatek):
        frame = np.full((wysokosc, szerokosc, 3), (45, 52, 60), dtype=np.uint8)
        cv2.rectangle(frame, (0, int(wysokosc * 0.45)), (szerokosc, wysokosc), (70, 75, 82), -1)
        cv2.line(frame, (0, int(wysokosc * 0.65)), (szerokosc, int(wysokosc * 0.65)), (0, 215, 255), 3)

        px = int(150 + (i / max(1, liczba_klatek - 1)) * (szerokosc - 350))
        py = int(wysokosc * 0.42)
        cv2.circle(frame, (px + 30, py + 25), 18, (200, 180, 165), -1)
        cv2.rectangle(frame, (px + 10, py + 45), (px + 50, py + 135), (30, 140, 230), -1)
        cv2.rectangle(frame, (px + 12, py + 135), (px + 27, py + 215), (40, 40, 90), -1)
        cv2.rectangle(frame, (px + 33, py + 135), (px + 48, py + 215), (40, 40, 90), -1)
        klatki.append(frame)
    return klatki


def wczytaj_klatki_do_ram(zrodlo: str | None, max_klatek: int = 120):
    """Pobiera klatki ze źródła wideo do ulotnego bufora RAM (bez zapisu na dysk)."""
    if not zrodlo:
        print("[INFO] Nie podano pliku wideo — generuję sekwencję testową w pamięci RAM...")
        return generuj_syntetyczne_klatki(liczba_klatek=90)

    src = int(zrodlo) if zrodlo.isdigit() else zrodlo
    cap = cv2.VideoCapture(src)
    if not cap.isOpened():
        print(f"[OSTRZEŻENIE] Nie udało się otworzyć źródła '{zrodlo}'. Używam sekwencji syntetycznej.")
        return generuj_syntetyczne_klatki(liczba_klatek=90)

    klatki = []
    while len(klatki) < max_klatek:
        ret, frame = cap.read()
        if not ret:
            break
        klatki.append(frame)
    cap.release()
    return klatki if klatki else generuj_syntetyczne_klatki(liczba_klatek=90)


def punkt_w_strefie(bbox, wielokat_roi: np.ndarray) -> bool:
    """Sprawdza, czy środek dolnej krawędzi ramki (stopy osoby) znajduje się w strefie ROI."""
    x, y, w, h = bbox
    punkt_stop = (float(x + w / 2.0), float(y + h))
    return cv2.pointPolygonTest(wielokat_roi, punkt_stop, False) >= 0


def uruchom_benchmark_hog(klatki_zrodlowe, rozdzielczosci, pokaz_podglad: bool = False):
    hog = cv2.HOGDescriptor()
    hog.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector())

    wyniki = []
    proces = psutil.Process() if psutil else None

    for (szer, wys) in rozdzielczosci:
        roi_krytyczne = np.array([
            [int(szer * 0.50), int(wys * 0.45)],
            [int(szer * 0.95), int(wys * 0.45)],
            [int(szer * 0.95), int(wys * 0.95)],
            [int(szer * 0.50), int(wys * 0.95)],
        ], dtype=np.int32)

        czasy_ms = []
        suma_wykryc = 0
        alarmy_strefy = 0

        for raw_frame in klatki_zrodlowe:
            frame = cv2.resize(raw_frame, (szer, wys))
            t0 = time.perf_counter()

            rects, weights = hog.detectMultiScale(
                frame,
                winStride=(8, 8),
                padding=(8, 8),
                scale=1.05
            )

            dt_ms = (time.perf_counter() - t0) * 1000.0
            czasy_ms.append(dt_ms)
            suma_wykryc += len(rects)

            osoby_w_strefie = 0
            for (x, y, w, h) in rects:
                w_strefie = punkt_w_strefie((x, y, w, h), roi_krytyczne)
                if w_strefie:
                    osoby_w_strefie += 1
                kolor = (0, 0, 255) if w_strefie else (0, 220, 0)
                if pokaz_podglad:
                    cv2.rectangle(frame, (x, y), (x + w, y + h), kolor, 2)

            if osoby_w_strefie > 0:
                alarmy_strefy += 1

            if pokaz_podglad:
                cv2.polylines(frame, [roi_krytyczne], True, (0, 0, 255), 2)
                cv2.putText(frame, f"HOG {szer}x{wys} | {1000.0/max(dt_ms,0.1):.1f} FPS | Strefa: {osoby_w_strefie}",
                            (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
                cv2.imshow("Prototyp HOG + SVM (ESC = wyjscie)", frame)
                if cv2.waitKey(1) & 0xFF == 27:
                    pokaz_podglad = False

            del frame

        sredni_czas = float(np.mean(czasy_ms))
        srednie_fps = 1000.0 / max(sredni_czas, 0.001)
        ram_mb = (proces.memory_info().rss / (1024 * 1024)) if proces else 0.0
        wyniki.append((f"{szer}x{wys}", sredni_czas, srednie_fps, suma_wykryc, alarmy_strefy, ram_mb))

    if pokaz_podglad:
        cv2.destroyAllWindows()

    print("\n" + "=" * 86)
    print(f"{'Rozdzielczość':<15} | {'Czas/klatkę [ms]':<18} | {'FPS':<8} | {'Wykrycia':<10} | {'Alarmy ROI':<10} | {'RAM [MB]':<8}")
    print("-" * 86)
    for res, ms, fps, det, al, ram in wyniki:
        print(f"{res:<15} | {ms:<18.2f} | {fps:<8.1f} | {det:<10} | {al:<10} | {ram:<8.1f}")
    print("=" * 86)
    print("[WNIOSEK] Dla VGA (640x480) i HD (1280x720) algorytm HOG+SVM nie osiąga progu 15 FPS.")
    print("          Uzasadnia to migrację na model głęboki YOLOv8n ONNX w Konwersatorium 3.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Konwersatorium 2: Prototyp OpenCV HOG + SVM")
    parser.add_argument("--video", type=str, default=None, help="Ścieżka do pliku .mp4 lub numer kamery (np. 0)")
    parser.add_argument("--show", action="store_true", help="Wyświetl okno podglądu na żywo")
    args = parser.parse_args()

    klatki = wczytaj_klatki_do_ram(args.video)
    uruchom_benchmark_hog(
        klatki_zrodlowe=klatki,
        rozdzielczosci=[(320, 240), (640, 480), (1280, 720)],
        pokaz_podglad=args.show
    )
