# Brzegowy system detekcji osób i kontroli stref bezpieczeństwa BHP (Edge AI)

**Autor:** Paweł Kołecki (nr indeksu: 84474)  
**Uczelnia:** Uniwersytet WSB Merito w Gdańsku  
**Przedmiot:** Zarządzanie projektem wdrożeniowym (Przetwarzanie Równoległe)  
**Prowadzący:** S. Guzik  
**Termin oddania:** 10.01.2027 (Termin 6)  

---

## 1. Opis projektu i architektura „Privacy by Design”

System realizuje monitorowanie ciągów komunikacyjnych i stref niebezpiecznych w hali produkcyjno-magazynowej (wariant A) z wykorzystaniem przetwarzania brzegowego (**Edge Computing**):

- **Detekcja osób w czasie rzeczywistym:** model głęboki **YOLOv8n** zoptymalizowany do formatu **ONNX** (`yolov8n.onnx`, wejście `320×320 px`) uruchamiany lokalnie przez `ONNX Runtime` na CPU z wydajnością **31–35 FPS** (poprzedzony prototypem referencyjnym **OpenCV HOG + SVM**).
- **Rozpoznawanie znaków drogowych i BHP:** moduł wizyjny analizujący kolor (**HSV**) oraz geometrię konturów (`cv2.approxPolyDP`) dla znaków `STOP` i ostrzegawczych.
- **Kontrola wirtualnych stref bezpieczeństwa ROI:** weryfikacja punktów kontrolnych sylwetki `(cx, y2)` oraz `(cx, cy)` ze strefą ostrzegawczą i krytyczną (z interaktywną kalibracją wielokąta klawiszem `C`), histerezą wygaszania oraz natychmiastowym raportowaniem do webowego Panelu Operatora (obsługa `ACK`, alert dźwiękowy Web Audio API oraz zanonimizowany rejestr incydentów `logs/incydenty_bhp.csv`).
- **Zgodność z RODO, Kodeksem pracy (art. 22²) i EU AI Act:** brak rozpoznawania twarzy i biometrii, przetwarzanie klatek wyłącznie w ulotnej pamięci operacyjnej RAM (`del frame`), **`0 B` zapisanego materiału wideo** na dysku oraz przesyłanie wyłącznie zanonimizowanej telemetrii JSON (`< 1 KB/min`).

---

## 2. Struktura repozytorium

```text
projekt-edge-bhp-wsb/
├── docs/
│   ├── K1_Karta_Projektu.docx                # Konwersatorium 1: Karta Projektu, KPI, MOSCOW, AI Act
│   ├── K2_Opis_techniczny_i_Budzet_Edge.docx # Konwersatorium 2–3: HOG vs YOLO, znaki, budżet Edge
│   ├── K3_Protokol_Pomiarow_i_Benchmark.xlsx # Arkusz pomiarowy z formułami i wykresami
│   └── K4_Raport_Koncowy_i_Prezentacja.docx  # Konwersatorium 4: Raport końcowy, UAT, konspekt obrony
├── src/
│   ├── konw2_baseline_hog.py                 # Prototyp OpenCV HOG+SVM + benchmark z rozdzielczości
│   ├── konw3_znaki_i_yolo_edge.py            # Detekcja znaków (kolor+kształt) + budżet YOLOv8n ONNX
│   ├── konw4_mvp_system.py                   # Zintegrowany system MVP Edge (RAM-only + async JSON)
│   └── konw4_dashboard_serwer.py             # Lokalny serwer HTTP i panel operatora BHP (port 8080)
├── requirements.txt
└── README.md

---

## 3. Instalacja i przygotowanie modelu (Windows / Python 3.12)

1. Zainstaluj wymagane biblioteki (z zachowaniem stabilnej serii OpenCV 4):
   
```cmd
   py -3.12 -m pip install -r requirements.txt
