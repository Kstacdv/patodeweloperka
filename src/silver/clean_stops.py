"""Silver: przystanki OSM -> silver/stops.

Nadaje typy, tłumaczy typ przystanku na polski i scala duplikaty: jeden przystanek bywa
zmapowany w OSM kilka razy (np. osobno każdy słupek), więc punkty o tej samej nazwie i typie
leżące bliżej niż 30 m traktujemy jako jeden przystanek.
"""

import pandas as pd

from config import (
    BRONZE,
    CITY_NAMES,
    MAX_CENTER_DIST_KM,
    POLAND_LAT,
    POLAND_LON,
    STOP_MERGE_M,
    STOP_TYPES,
)
from src.common import (
    get_logger,
    haversine_km,
    km_from_city_center,
    read_table,
    write_silver,
)

log = get_logger(__name__)

MERGE_KEY = ["city", "name", "stop_type"]


def cast_types(o: pd.DataFrame) -> pd.DataFrame:
    unknown_cities = set(o["city"].str.lower()) - set(CITY_NAMES)
    unknown_types = set(o["type"]) - set(STOP_TYPES)
    if unknown_cities or unknown_types:
        raise ValueError(f"Nieznane miasta {unknown_cities} lub typy {unknown_types}")
    return pd.DataFrame(
        {
            "stop_id": pd.to_numeric(o["id"]).astype("Int64"),
            "name": o["name"],
            "stop_type": o["type"].map(STOP_TYPES).astype("string"),
            "city": o["city"].str.lower().map(CITY_NAMES).astype("string"),
            "lat": pd.to_numeric(o["lat"], errors="coerce"),
            "lon": pd.to_numeric(o["lon"], errors="coerce"),
        }
    )


def is_valid(df: pd.DataFrame) -> pd.Series:
    """Współrzędne w Polsce i nie dalej niż 25 km od centrum miasta."""
    in_poland = df["lat"].between(*POLAND_LAT) & df["lon"].between(*POLAND_LON)
    return in_poland & (km_from_city_center(df) <= MAX_CENTER_DIST_KM)


def cluster_ids(df: pd.DataFrame) -> pd.Series:
    """Numer grupy dla każdego przystanku; domyślnie każdy punkt jest osobną grupą.

    W obrębie tej samej nazwy, typu i miasta punkt dołącza do pierwszej grupy, której
    pierwszy punkt leży bliżej niż 30 m. Przystanków bez nazwy nie scalamy, bo nie wiemy,
    czy to ten sam przystanek (groupby pomija puste nazwy).
    """
    cluster = df["stop_id"].copy()
    for _, group in df.groupby(MERGE_KEY):
        if len(group) < 2:
            continue
        anchors: list[tuple[int, float, float]] = []
        for row in group.sort_values("stop_id").itertuples():
            for anchor_id, lat, lon in anchors:
                if haversine_km(row.lat, row.lon, lat, lon) * 1000 < STOP_MERGE_M:
                    cluster[row.Index] = anchor_id
                    break
            else:
                anchors.append((row.stop_id, row.lat, row.lon))
    return cluster


def run() -> list[tuple[str, int]]:
    df = cast_types(read_table(BRONZE, "osm_stops"))
    valid = is_valid(df)
    log.info("Przystanki poza obszarem miasta (pomijamy): %d", (~valid).sum())
    df = df[valid]

    stops = (
        df.assign(cluster=cluster_ids(df))
        .groupby("cluster")
        .agg(
            stop_id=("stop_id", "min"),
            name=("name", "first"),
            stop_type=("stop_type", "first"),
            city=("city", "first"),
            lat=("lat", "mean"),
            lon=("lon", "mean"),
            merged_points=("stop_id", "size"),
        )
    )
    log.info("Przystanki: %d punktów OSM -> %d po scaleniu", len(df), len(stops))
    return [("stops", write_silver(stops, "stops"))]
