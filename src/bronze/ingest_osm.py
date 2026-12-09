"""Bronze: przystanki z OpenStreetMap (JSON) -> bronze/osm_stops.

Pliki pobrał wcześniej skrypt raw_data/openstreetmap/pobierz_przystanki.py; pipeline tylko je czyta.
"""

import json
from pathlib import Path

import pandas as pd

from config import OSM_DIR, OSM_SKIP
from src.common import get_logger, write_bronze

log = get_logger(__name__)


def read_file(path: Path) -> pd.DataFrame:
    """Jeden element listy stops to jeden wiersz; miasto bierzemy z nagłówka pliku."""
    data = json.loads(path.read_text(encoding="utf-8"))
    df = pd.DataFrame(data["stops"], columns=["id", "name", "type", "lat", "lon"])
    return df.assign(city=data["city"], osm_name=data["osm_name"], _source=path.name)


def run() -> list[tuple[str, int]]:
    files = sorted(p for p in OSM_DIR.glob("*.json") if p.name not in OSM_SKIP)
    if not files:
        raise FileNotFoundError(f"Brak plików JSON w {OSM_DIR}")
    df = pd.concat([read_file(p) for p in files], ignore_index=True)
    log.info("OSM: %d miast", len(files))
    return [("osm_stops", write_bronze(df, "osm_stops"))]
