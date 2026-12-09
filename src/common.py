"""Wspólne narzędzia warstw: logger, odczyt i zapis tabel Delta, odległość geograficzna."""

import logging
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
from deltalake import DeltaTable, write_deltalake

from config import BRONZE, CITY_CENTERS, SILVER

# Jeden znacznik czasu na całe uruchomienie: wszystkie tabele z jednego przebiegu mają ten sam _loaded_at.
RUN_TS = datetime.now(UTC).isoformat(timespec="seconds")

EARTH_RADIUS_KM = 6371.0


def get_logger(name: str) -> logging.Logger:
    """Zwraca logger; format logów ustawia run_pipeline.py."""
    return logging.getLogger(name)


def read_table(
    layer: Path, table: str, columns: list[str] | None = None
) -> pd.DataFrame:
    """Czyta tabelę Delta <layer>/<table> (opcjonalnie tylko wybrane kolumny)."""
    return DeltaTable(layer / table).to_pandas(columns=columns, engine="datafusion")


def write_delta(path: Path, df: pd.DataFrame) -> int:
    """Zapisuje ramkę jako tabelę Delta (tryb overwrite), sprząta stare pliki i zwraca liczbę wierszy."""
    write_deltalake(path, df, mode="overwrite", schema_mode="overwrite")
    remove_old_files(path)
    return len(df)


def write_bronze(df: pd.DataFrame, table: str) -> int:
    """Zapisuje tabelę bronze/<table>.

    Wszystkie kolumny trafiają jako tekst: błędna wartość w źródle nie może zatrzymać wczytywania,
    typy nadaje dopiero Silver.
    """
    return write_delta(BRONZE / table, df.assign(_loaded_at=RUN_TS).astype("string"))


def write_silver(df: pd.DataFrame, table: str) -> int:
    """Zapisuje tabelę silver/<table> z typami nadanymi w Silver."""
    return write_delta(SILVER / table, df.reset_index(drop=True))


def remove_old_files(path: Path) -> None:
    """Usuwa z dysku pliki Parquet, których nie używa już aktualna wersja tabeli.

    Overwrite tylko oznacza stare pliki w _delta_log jako nieaktualne. Tabele i tak
    odbudowujemy co uruchomienie, więc historii wersji (time travel) nie potrzebujemy
    i kasujemy je od razu, bez domyślnego 7-dniowego okna ochronnego.
    """
    DeltaTable(path).vacuum(
        retention_hours=0, dry_run=False, enforce_retention_duration=False
    )


def haversine_km(lat1, lon1, lat2, lon2) -> np.ndarray:
    """Odległość po powierzchni Ziemi w km (wzór haversine); działa na liczbach i kolumnach."""
    lat1, lon1, lat2, lon2 = (
        np.radians(np.asarray(x, dtype=float)) for x in (lat1, lon1, lat2, lon2)
    )
    a = (
        np.sin((lat2 - lat1) / 2) ** 2
        + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_KM * np.arcsin(np.sqrt(a))


def km_from_city_center(df: pd.DataFrame) -> pd.Series:
    """Odległość punktu (kolumny lat, lon) od centrum jego miasta (kolumna city) w km."""
    center_lat = df["city"].map({city: lat for city, (lat, _) in CITY_CENTERS.items()})
    center_lon = df["city"].map({city: lon for city, (_, lon) in CITY_CENTERS.items()})
    dist = haversine_km(df["lat"], df["lon"], center_lat, center_lon)
    return pd.Series(dist, index=df.index)
