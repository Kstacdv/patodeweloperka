"""Konfiguracja pipeline'u: ścieżki, wzorce nazw plików i listy źródeł.

Wszystkie stałe są w jednym miejscu, żeby skrypty warstw nie zawierały „magicznych” ścieżek.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "raw_data"
LAKE = ROOT / "data" / "lake"
BRONZE = LAKE / "bronze"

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
# Wiersze nagłówka arkusza pomiarów: Nr, Kod stacji, Wskaźnik, Czas uśredniania, Jednostka, Kod stanowiska
GIOS_HEADER_ROWS = 6

# OpenStreetMap: jeden plik JSON na miasto
OSM_DIR = RAW / "openstreetmap" / "przystanki"
OSM_SKIP = frozenset({"_podsumowanie.json"})
