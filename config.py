"""Konfiguracja pipeline'u: ścieżki, wzorce nazw plików i listy źródeł.

Wszystkie stałe są w jednym miejscu, żeby skrypty warstw nie zawierały „magicznych” ścieżek.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "raw_data"
LAKE = ROOT / "data" / "lake"
BRONZE = LAKE / "bronze"
SILVER = LAKE / "silver"

# Kaggle: apartments_pl_2024_05.csv (sprzedaż), apartments_rent_pl_2024_05.csv (najem)
KAGGLE_DIR = RAW / "mieszkania"
KAGGLE_GLOB = "apartments_*.csv"
KAGGLE_PATTERN = re.compile(r"apartments_(?:(rent)_)?pl_(\d{4})_(\d{2})\.csv")

# GIOŚ: archiwum Banku Danych Pomiarowych
GIOS_DIR = RAW / "gios_bank_danych"
GIOS_META = GIOS_DIR / "Metadane oraz kody stacji i stanowisk pomiarowych.xlsx"
GIOS_YEARS = (2023, 2024)
# O3 i NO2_24g pomijamy: O3 nie wchodzi do analizy, a NO2_24g ma tylko 2–3 stanowiska.
# PM 1g wczytujemy, bo część stacji nie ma pomiaru dobowego (wybór robi Silver).
GIOS_FILES = ("PM25_24g", "PM25_1g", "PM10_24g", "PM10_1g", "NO2_1g")

# OpenStreetMap: jeden plik JSON na miasto
OSM_DIR = RAW / "openstreetmap" / "przystanki"
OSM_SKIP = frozenset({"_podsumowanie.json"})

# --- Silver ---------------------------------------------------------------------

# Nazwa ASCII małymi literami (Kaggle: "krakow", OSM: "Krakow".lower()) -> nazwa polska.
# Polskie znaki są potrzebne do połączenia z miejscowościami GIOŚ.
CITY_NAMES = {
    "warszawa": "Warszawa",
    "krakow": "Kraków",
    "wroclaw": "Wrocław",
    "lodz": "Łódź",
    "poznan": "Poznań",
    "gdansk": "Gdańsk",
    "gdynia": "Gdynia",
    "szczecin": "Szczecin",
    "bydgoszcz": "Bydgoszcz",
    "lublin": "Lublin",
    "katowice": "Katowice",
    "bialystok": "Białystok",
    "czestochowa": "Częstochowa",
    "radom": "Radom",
    "rzeszow": "Rzeszów",
}

# Przybliżone centra miast (WGS84: szerokość, długość) - do walidacji GPS i dim_city w Gold.
CITY_CENTERS = {
    "Warszawa": (52.2297, 21.0122),
    "Kraków": (50.0614, 19.9366),
    "Wrocław": (51.1079, 17.0385),
    "Łódź": (51.7592, 19.4560),
    "Poznań": (52.4064, 16.9252),
    "Gdańsk": (54.3520, 18.6466),
    "Gdynia": (54.5189, 18.5305),
    "Szczecin": (53.4285, 14.5528),
    "Bydgoszcz": (53.1235, 18.0084),
    "Lublin": (51.2465, 22.5684),
    "Katowice": (50.2649, 19.0238),
    "Białystok": (53.1325, 23.1688),
    "Częstochowa": (50.8118, 19.1203),
    "Radom": (51.4027, 21.1471),
    "Rzeszów": (50.0412, 21.9991),
}

# Walidacja współrzędnych: prostokąt obejmujący Polskę i maksymalna odległość od centrum miasta.
POLAND_LAT = (49.0, 54.9)
POLAND_LON = (14.1, 24.2)
MAX_CENTER_DIST_KM = 25

# Reguły jakości ofert
AREA_RANGE = (15, 300)  # m²
BUILD_YEAR_MIN = 1850
PRICE_M2_RANGE = {
    "sale": (2_000, 60_000),
    "rent": (10, 300),
}  # zł za m² (najem: miesięcznie)

# Klasy cech mieszkania: granice dla pd.cut (przedziały prawostronnie domknięte) i etykiety
AREA_BINS = [0, 35, 50, 70, 90, float("inf")]
AREA_LABELS = ["do 35 m²", "35–50 m²", "50–70 m²", "70–90 m²", "ponad 90 m²"]
AGE_BINS = [0, 1944, 1970, 1989, 2010, float("inf")]
AGE_LABELS = ["przed 1945", "1945–1970", "1971–1989", "1990–2010", "po 2010"]
ROOMS_BINS = [0, 1, 2, 3, float("inf")]
ROOMS_LABELS = ["1", "2", "3", "4 i więcej"]
# W danych nie ma piętra 0 (parter), więc klasy zaczynamy od 1.
FLOOR_BINS = [0, 3, 10, float("inf")]
FLOOR_LABELS = ["1–3", "4–10", "powyżej 10"]
NO_DATA = "brak danych"

# Powietrze: standardowe kryterium kompletności serii pomiarowej (75%)
AIR_MIN_COMPLETENESS = 0.75
HOURS_PER_DAY_MIN = 18  # 75% z 24 godzin, żeby z pomiarów 1g policzyć średnią dobową

# Przystanki
STOP_MERGE_M = 30  # punkty o tej samej nazwie bliżej niż 30 m to jeden przystanek
STOP_TYPES = {"bus": "autobus", "tram": "tramwaj", "subway": "metro", "train": "kolej"}
