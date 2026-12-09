"""Bronze: oferty mieszkań z Kaggle (CSV) -> bronze/apartments.

Każdy miesięczny plik sprzedaży i najmu jest czytany jako tekst i dostaje kolumny
offer_type i snapshot_month wyciągnięte z nazwy pliku.
"""

from pathlib import Path

import pandas as pd

from config import KAGGLE_DIR, KAGGLE_GLOB, KAGGLE_PATTERN
from src.common import get_logger, write_bronze

log = get_logger(__name__)


def read_file(path: Path) -> pd.DataFrame:
    """Czyta jeden plik CSV i dokłada pola z nazwy pliku."""
    match = KAGGLE_PATTERN.fullmatch(path.name)
    if match is None:
        raise ValueError(f"Nieoczekiwana nazwa pliku Kaggle: {path.name}")
    rent, year, month = match.groups()
    df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")
    return df.assign(
        offer_type="rent" if rent else "sale",
        snapshot_month=f"{year}_{month}",
        _source=path.name,
    )


def run() -> list[tuple[str, int]]:
    files = sorted(KAGGLE_DIR.glob(KAGGLE_GLOB))
    if not files:
        raise FileNotFoundError(f"Brak plików {KAGGLE_GLOB} w {KAGGLE_DIR}")
    df = pd.concat([read_file(p) for p in files], ignore_index=True)
    log.info("Kaggle: %d plików", len(files))
    return [("apartments", write_bronze(df, "apartments"))]
