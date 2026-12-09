"""Orkiestracja pipeline'u: bronze -> silver -> gold -> export.

Uruchomienie: python run_pipeline.py (z katalogu projektu, w aktywnym .venv).
"""

import logging
import time

from src.bronze import ingest_gios, ingest_kaggle, ingest_osm
from src.checks import check_bronze

log = logging.getLogger("pipeline")


def run_bronze() -> None:
    log.info("=== BRONZE ===")
    for ingest in (ingest_kaggle, ingest_gios, ingest_osm):
        for table, rows in ingest.run():
            log.info("bronze/%s: %d wierszy", table, rows)
    check_bronze()


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    start = time.perf_counter()
    run_bronze()
    # SILVER, GOLD i EXPORT powstaną w kolejnych krokach
    log.info("Gotowe w %.1f s", time.perf_counter() - start)


if __name__ == "__main__":
    main()
