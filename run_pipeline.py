"""Orkiestracja pipeline'u: bronze -> silver -> gold -> export.

Uruchomienie (z katalogu projektu, w aktywnym .venv):
    python run_pipeline.py           # wszystkie warstwy po kolei
    python run_pipeline.py silver    # tylko wybrane warstwy (czytają wynik poprzedniej z dysku)
"""

import argparse
import logging
import sys
import time
from collections.abc import Callable
from pathlib import Path

from config import BRONZE
from src.bronze import ingest_gios, ingest_kaggle, ingest_osm
from src.checks import BRONZE_REQUIRED, check_bronze, check_silver
from src.silver import clean_air, clean_apartments, clean_stops

log = logging.getLogger("pipeline")


def run_bronze() -> None:
    log.info("=== BRONZE ===")
    for ingest in (ingest_kaggle, ingest_gios, ingest_osm):
        for table, rows in ingest.run():
            log.info("bronze/%s: %d wierszy", table, rows)
    check_bronze()


def run_silver() -> None:
    log.info("=== SILVER ===")
    require_tables(BRONZE, BRONZE_REQUIRED, "bronze")
    for clean in (clean_apartments, clean_air, clean_stops):
        for table, rows in clean.run():
            log.info("silver/%s: %d wierszy", table, rows)
    check_silver()


# Kolejność ma znaczenie: każda warstwa czyta wynik poprzedniej.
STAGES: dict[str, Callable[[], None]] = {"bronze": run_bronze, "silver": run_silver}


def require_tables(layer: Path, tables: dict, stage: str) -> None:
    """Przerywa z czytelnym komunikatem, gdy brakuje tabel poprzedniej warstwy."""
    missing = [t for t in tables if not (layer / t / "_delta_log").exists()]
    if missing:
        sys.exit(
            f"Brak tabel {stage}/{', '.join(missing)}. "
            f"Najpierw uruchom: python run_pipeline.py {stage}"
        )


def parse_args() -> list[str]:
    parser = argparse.ArgumentParser(description="Pipeline Big Data: Bronze -> Silver")
    parser.add_argument(
        "stages",
        nargs="*",
        choices=list(STAGES),
        help="warstwy do uruchomienia (domyślnie wszystkie)",
    )
    chosen = parser.parse_args().stages or list(STAGES)
    return [s for s in STAGES if s in chosen]  # zawsze w kolejności warstw


def main() -> None:
    stages = parse_args()
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    start = time.perf_counter()
    for stage in stages:
        STAGES[stage]()
    # GOLD i EXPORT powstaną w kolejnych krokach.
    log.info("Gotowe (%s) w %.1f s", ", ".join(stages), time.perf_counter() - start)


if __name__ == "__main__":
    main()
