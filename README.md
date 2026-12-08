# Patodeweloperka
System analityczny rynku nieruchomości i jakości życia miejskiego

Cel projektu: określenie danych rynkowych mieszkań oraz skojarzenie danych środowiskowych (jakość powietrza - dane z GIOŚ) i infrastrukturalnych (bliskość do komunikacji miejskiej)

## Wymagania wstępne
- Python 3.14 (wszystko po 3.11 w górę będzie działać ale lepiej trzymać się jednej wersji)
- System operacyjny środowiska pracy: Windows

## Co zrobić po git clone?
W projekcie użyliśmy środowiska wirtualnego (`.venv`) dla potrzebnych bibliotek.

1. Tworzenie środowiska wirtualnego (w katalogu projektu!):
```powershell
py -3.14 -m venv .venv
```

2. Aktywacja środowiska:
```powershell
.venv\Scripts\Activate.ps1
```

3. Instalacja bibliotek:
 ```powershell
pip install -r requirements.txt
```

**Ważne**:  
Aktywację (krok 2) powtarzamy w każdym nowym terminalu. W PyCharmie wystarczy raz ustawić interpreter projektu na `.venv\Scripts\python.exe` (Settings → Project → Python Interpreter).

Mały tip:  
Jeśli chcemy wyjść z aktywowanego środowiska w tym samym oknie terminala to wystarczy wpisać `deactivate`.

## Biblioteki
| Biblioteka | Do czego |
|---|---|
| pandas | wczytywanie i przekształcanie danych |
| deltalake + pyarrow | zapis i odczyt tabel Delta Lake|
| openpyxl | odczyt plików XLSX z archiwum GIOŚ |
| requests | pobieranie przystanków z Overpass API |
| sqlalchemy + psycopg | ładowanie danych do PostgreSQL|
| ruff | lint i formatowanie kodu |