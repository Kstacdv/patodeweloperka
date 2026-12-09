"""Testy jakości danych dla każdej warstwy. Niespełniony warunek przerywa pipeline (AssertionError)."""

import json

import pandas as pd

from config import (
    BRONZE,
    CITY_NAMES,
    KAGGLE_DIR,
    KAGGLE_GLOB,
    OSM_DIR,
    OSM_SKIP,
    POLAND_LAT,
    POLAND_LON,
    SILVER,
    STOP_TYPES,
)
from src.common import get_logger, read_table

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
        df = read_table(BRONZE, table)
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

    # Pomiary: każdy wiersz to data i liczba (wyłapuje wiersze nagłówka wczytane jako dane).
    m = tables["gios_measurements"]
    dates = pd.to_datetime(
        m["measured_at"], format="%Y-%m-%d %H:%M:%S", errors="coerce"
    )
    values = pd.to_numeric(m["value"], errors="coerce")
    assert dates.notna().all(), "bronze/gios_measurements: measured_at nie jest datą"
    assert values.notna().all(), "bronze/gios_measurements: value nie jest liczbą"

    log.info("Testy Bronze: OK (%d tabel)", len(tables))


def assert_unique(df: pd.DataFrame, key: list[str], name: str) -> None:
    assert not df.duplicated(key).any(), f"{name}: zduplikowany klucz {key}"


def assert_in_poland(df: pd.DataFrame, name: str) -> None:
    ok = df["lat"].between(*POLAND_LAT) & df["lon"].between(*POLAND_LON)
    assert ok.all(), f"{name}: współrzędne poza Polską"


def check_silver() -> None:
    apartments = read_table(SILVER, "apartments")
    rejected = read_table(SILVER, "rejected")
    air = read_table(SILVER, "air_stations")
    stops = read_table(SILVER, "stops")
    for name, df in [
        ("apartments", apartments),
        ("air_stations", air),
        ("stops", stops),
    ]:
        assert len(df) > 0, f"silver/{name}: tabela jest pusta"

    name = "silver/apartments"
    assert_unique(apartments, ["offer_id", "offer_type", "snapshot_month"], name)
    required = ["city", "lat", "lon", "price", "area_m2", "price_m2"]
    nulls = apartments[required].isna().sum()
    assert nulls.sum() == 0, f"{name}: puste wartości {nulls[nulls > 0].to_dict()}"
    assert_in_poland(apartments, name)
    latest = apartments[apartments["is_latest"]]
    assert_unique(latest, ["offer_id", "offer_type"], f"{name} (is_latest)")
    assert (
        latest.groupby(["offer_id", "offer_type"]).ngroups
        == apartments.groupby(["offer_id", "offer_type"]).ngroups
    ), f"{name}: oferta bez najnowszego zrzutu"

    # Zgodność liczności: nic nie ginie po drodze.
    n_bronze = len(read_table(BRONZE, "apartments", columns=["id"]))
    assert len(apartments) + len(rejected) == n_bronze, (
        f"{name}: {len(apartments)} + {len(rejected)} odrzuconych != {n_bronze} w Bronze"
    )

    name = "silver/air_stations"
    assert_unique(air, ["station_code", "year"], name)
    assert_in_poland(air, name)
    for col in ("pm25_avg", "pm10_avg", "no2_avg"):
        assert air[col].dropna().between(0, 200).all(), f"{name}: {col} poza 0–200"
    years = set(air.loc[air["pm25_avg"].notna(), "year"])
    assert years == {2023, 2024}, f"{name}: brak PM2.5 dla lat {years}"

    name = "silver/stops"
    assert_unique(stops, ["stop_id"], name)
    assert_in_poland(stops, name)
    assert set(stops["city"]) == set(CITY_NAMES.values()), f"{name}: brak części miast"
    assert set(stops["stop_type"]) <= set(STOP_TYPES.values()), f"{name}: nieznany typ"

    log.info(
        "Testy Silver: OK (oferty %d, odrzucone %d, stacje×rok %d, przystanki %d)",
        len(apartments),
        len(rejected),
        len(air),
        len(stops),
    )
