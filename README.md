# Brzegowy system detekcji osób i kontroli stref bezpieczeństwa BHP (Edge AI)

**Autor:** Paweł Kołecki (nr indeksu: 84474)  
**Uczelnia:** Uniwersytet WSB Merito w Gdańsku  
**Przedmiot:** Projekt badawczo-wdrożeniowy (Przetwarzanie Równoległe)  
**Prowadzący:** S. Guzik  
**Termin oddania:** 23.01.2027 (Termin 0)

---

## 1. Opis projektu i architektura *Privacy by Design*
System realizuje monitorowanie ciągów komunikacyjnych i stref niebezpiecznych w hali produkcyjno-magazynowej (Wariant A) z wykorzystaniem przetwarzania brzegowego (**Edge Computing**):
- **Detekcja osób (`person`):** model głęboki **YOLOv8n** zoptymalizowany do formatu **ONNX (INT8)** (poprzedzony prototypem referencyjnym **OpenCV HOG + SVM**).
- **Rozpoznawanie znaków drogowych i BHP:** moduł wizyjny analizujący kolor (**HSV**) oraz geometrię konturu (`approxPolyDP`) dla znaków `STOP`, zakazu przejścia i ostrzegawczych.
- **Zgodność z RODO, Kodeksem pracy (art. $22^2$) i UE AI Act:** brak rozpoznawania twarzy/biometrii, przetwarzanie klatek wyłącznie w ulotnej pamięci RAM (`del frame`), **0 B zapisanego materiału wideo** na dysku oraz przesyłanie wyłącznie zanonimizowanej telemetrii JSON (`< 5 KB/min`).

## 2. Struktura repozytorium
```text
├── docs/
│   ├── 01_Karta_Projektu.docx                  # Konwersatorium 1: Karta Projektu, KPI, RODO, AI Act
│   ├── 02_Opis_Techniczny_i_Budzet_Edge.docx   # Konwersatorium 2-3: HOG vs YOLO, znaki, budżet Edge
│   ├── 03_Protokol_Pomiarow_i_Benchmark.xlsx   # Arkusz pomiarowy z formułami i wykresami
│   └── 04_Raport_Koncowy_i_Prezentacja.docx    # Konwersatorium 4: Raport końcowy, UAT, konspekt obrony
├── src/
│   ├── konw2_baseline_hog.py                   # Prototyp OpenCV HOG+SVM + benchmark 3 rozdzielczości
│   ├── konw3_znaki_i_yolo_edge.py              # Detekcja znaków (kolor+kształt) + budżet YOLOv8n ONNX
│   ├── konw4_mvp_system.py                     # Zintegrowany system MVP Edge (RAM-only + JSON)
│   └── konw4_dashboard_serwer.py               # Lokalny serwer HTTP i panel operatora BHP (port 8080)
├── requirements.txt
└── README.md
```

## 3. Uruchomienie krok po kroku
```bash
pip install -r requirements.txt

# Konwersatorium 2: Benchmark prototypu HOG + SVM
python src/konw2_baseline_hog.py --show

# Konwersatorium 3: Rozpoznawanie znaków (HSV + kształt) i budżet Edge
python src/konw3_znaki_i_yolo_edge.py

# Konwersatorium 4: Uruchomienie pełnego systemu MVP (w dwóch terminalach)
python src/konw4_dashboard_serwer.py
python src/konw4_mvp_system.py --show
```
