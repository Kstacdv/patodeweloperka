"""Testy jakości danych dla każdej warstwy. Niespełniony warunek przerywa pipeline (AssertionError)."""

import json

import pandas as pd
from deltalake import DeltaTable

from config import BRONZE, KAGGLE_DIR, KAGGLE_GLOB, OSM_DIR, OSM_SKIP
from src.common import get_logger

log = get_logger(__name__)

BRONZE_REQUIRED = {
    "apartments": [
        "id",
        "city",
        "price",
        "latitude",
        "longitude",
        "offer_type",
        "snapshot_month",
    ],
    "gios_stations": ["Kod stacji", "Miejscowość", "WGS84 φ N", "WGS84 λ E"],
    "gios_stands": ["Kod stanowiska", "Kod stacji"],
    "gios_measurements": ["station_code", "stand_code", "measured_at", "value"],
    "osm_stops": ["id", "type", "lat", "lon", "city"],
}


def check_bronze() -> None:
    tables = {}
    for table, required in BRONZE_REQUIRED.items():
        df = DeltaTable(BRONZE / table).to_pandas(engine="datafusion")
        assert len(df) > 0, f"bronze/{table}: tabela jest pusta"
        missing = set(required + ["_source", "_loaded_at"]) - set(df.columns)
        assert not missing, f"bronze/{table}: brak kolumn {sorted(missing)}"
        for col in ("_source", "_loaded_at"):
            assert df[col].notna().all(), f"bronze/{table}: puste wartości w {col}"
        tables[table] = df

    # Zgodność 1:1 ze źródłem: każdy plik CSV obecny i z tą samą liczbą wierszy.
    expected = {
        p.name: len(pd.read_csv(p, usecols=[0], dtype=str))
        for p in KAGGLE_DIR.glob(KAGGLE_GLOB)
    }
    actual = tables["apartments"]["_source"].value_counts().to_dict()
    assert actual == expected, (
        "bronze/apartments: liczba wierszy per plik różni się od CSV"
    )

    expected = {}
    for p in OSM_DIR.glob("*.json"):
        if p.name not in OSM_SKIP:
            data = json.loads(p.read_text(encoding="utf-8"))
            expected[data["city"]] = len(data["stops"])
    actual = tables["osm_stops"]["city"].value_counts().to_dict()
    assert actual == expected, (
        "bronze/osm_stops: liczba przystanków per miasto różni się od JSON"
    )

    log.info("Testy Bronze: OK (%d tabel)", len(tables))
