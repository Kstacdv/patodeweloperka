""""Wspólne narzędzia warstw: logger i zapis tabel Bronze do Delta Lake."""

import logging
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
from deltalake import DeltaTable, write_deltalake

from config import BRONZE

# Jeden znacznik czasu na całe uruchomienie: wszystkie tabele z jednego przebiegu mają ten sam _loaded_at.
RUN_TS = datetime.now(UTC).isoformat(timespec="seconds")


def get_logger(name: str) -> logging.Logger:
    """Zwraca logger; format logów ustawia run_pipeline.py."""
    return logging.getLogger(name)


def write_bronze(df: pd.DataFrame, table: str) -> int:
    """Zapisuje ramkę jako tabelę Delta bronze/<table> (tryb overwrite) i zwraca liczbę wierszy.

    Wszystkie kolumny trafiają jako tekst: błędna wartość w źródle nie może zatrzymać wczytywania,
    typy nadaje dopiero Silver.
    """
    path = BRONZE / table
    df = df.assign(_loaded_at=RUN_TS).astype("string")
    write_deltalake(path, df, mode="overwrite", schema_mode="overwrite")
    remove_old_files(path)
    return len(df)


def remove_old_files(path: Path) -> None:
    """Usuwa z dysku pliki Parquet, których nie używa już aktualna wersja tabeli.

    Overwrite tylko oznacza stare pliki w _delta_log jako nieaktualne. Tabele i tak
    odbudowujemy co uruchomienie, więc historii wersji (time travel) nie potrzebujemy
    i kasujemy je od razu, bez domyślnego 7-dniowego okna ochronnego.
    """
    DeltaTable(path).vacuum(
        retention_hours=0, dry_run=False, enforce_retention_duration=False
    )
