"""Silver: oferty mieszkań -> silver/apartments (poprawne) i silver/rejected (odrzucone z powodem).

Nadaje typy, ujednolica nazwy miast, sprawdza współrzędne i reguły jakości, oznacza najnowszy
zrzut każdej oferty i dodaje klasy cech mieszkania (powierzchnia, wiek, pokoje, piętro).
"""

from datetime import date

import numpy as np
import pandas as pd

from config import (
    AGE_BINS,
    AGE_LABELS,
    AREA_BINS,
    AREA_LABELS,
    AREA_RANGE,
    BRONZE,
    BUILD_YEAR_MIN,
    CITY_NAMES,
    FLOOR_BINS,
    FLOOR_LABELS,
    MAX_CENTER_DIST_KM,
    NO_DATA,
    POLAND_LAT,
    POLAND_LON,
    PRICE_M2_RANGE,
    ROOMS_BINS,
    ROOMS_LABELS,
)
from src.common import get_logger, km_from_city_center, read_table, write_silver

log = get_logger(__name__)

# Nazwy kolumn Kaggle -> snake_case. Odległości w danych Kaggle są w km.
RENAME = {
    "id": "offer_id",
    "type": "building_type",
    "squareMeters": "area_m2",
    "floorCount": "floor_count",
    "buildYear": "build_year",
    "latitude": "lat",
    "longitude": "lon",
    "centreDistance": "centre_distance_km",
    "poiCount": "poi_count",
    "schoolDistance": "school_distance_km",
    "clinicDistance": "clinic_distance_km",
    "postOfficeDistance": "post_office_distance_km",
    "kindergartenDistance": "kindergarten_distance_km",
    "restaurantDistance": "restaurant_distance_km",
    "collegeDistance": "college_distance_km",
    "pharmacyDistance": "pharmacy_distance_km",
    "buildingMaterial": "building_material",
    "hasParkingSpace": "has_parking",
    "hasBalcony": "has_balcony",
    "hasElevator": "has_elevator",
    "hasSecurity": "has_security",
    "hasStorageRoom": "has_storage_room",
}
INT_COLS = ["rooms", "floor", "floor_count", "build_year", "poi_count"]
FLOAT_COLS = ["area_m2", "lat", "lon", "price", "centre_distance_km"] + [
    c
    for c in RENAME.values()
    if c.endswith("_distance_km") and c != "centre_distance_km"
]
BOOL_COLS = [
    "has_parking",
    "has_balcony",
    "has_elevator",
    "has_security",
    "has_storage_room",
]
TEXT_COLS = ["building_type", "ownership", "building_material", "condition"]


def cast_types(bronze: pd.DataFrame) -> pd.DataFrame:
    """Tekst z Bronze -> typy. Niepoprawna liczba staje się NULL zamiast przerywać działanie."""
    df = bronze.drop(columns="_loaded_at").rename(columns=RENAME)
    for col in FLOAT_COLS + INT_COLS:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    for col in INT_COLS:
        df[col] = df[col].astype("Int64")
    for col in BOOL_COLS:
        df[col] = df[col].map({"yes": True, "no": False}).astype("boolean")
    for col in TEXT_COLS:
        df[col] = df[col].replace("", pd.NA)

    unknown = set(df["city"]) - set(CITY_NAMES)
    if unknown:
        raise ValueError(f"Nieznane miasta w danych Kaggle: {sorted(unknown)}")
    df["city"] = df["city"].map(CITY_NAMES)
    df["price_m2"] = (df["price"] / df["area_m2"]).round(2)
    return df


def reject_reason(df: pd.DataFrame) -> pd.Series:
    """Zwraca powód odrzucenia (pierwsza niespełniona reguła) albo pusty tekst dla poprawnego wiersza."""
    price_m2_min = df["offer_type"].map(lambda t: PRICE_M2_RANGE[t][0])
    price_m2_max = df["offer_type"].map(lambda t: PRICE_M2_RANGE[t][1])
    year_max = date.today().year

    rules = {
        "brak_wspolrzednych": df["lat"].isna() | df["lon"].isna(),
        "poza_polska": ~(
            df["lat"].between(*POLAND_LAT) & df["lon"].between(*POLAND_LON)
        ),
        # Punkt daleko od centrum swojego miasta to zwykle zamienione współrzędne.
        "daleko_od_centrum": km_from_city_center(df) > MAX_CENTER_DIST_KM,
        "cena": ~(df["price"] > 0),
        "powierzchnia": ~df["area_m2"].between(*AREA_RANGE),
        "rok_budowy": df["build_year"].notna()
        & ~df["build_year"].between(BUILD_YEAR_MIN, year_max),
        "pietro_ponad_liczbe_pieter": df["floor"].notna()
        & df["floor_count"].notna()
        & (df["floor"] > df["floor_count"]),
        "cena_m2": ~df["price_m2"].between(price_m2_min, price_m2_max),
    }
    conditions = [mask.fillna(False).to_numpy(dtype=bool) for mask in rules.values()]
    reason = np.select(conditions, list(rules), default="")
    return pd.Series(reason, index=df.index, dtype="string")


def classify(series: pd.Series, bins: list[float], labels: list[str]) -> pd.Series:
    """Przypisuje klasę z przedziałów; brak wartości -> „brak danych”."""
    classes = pd.cut(series.astype("float"), bins=bins, labels=labels)
    return classes.astype("string").fillna(NO_DATA)


def add_features(df: pd.DataFrame) -> pd.DataFrame:
    """Dodaje znacznik najnowszego zrzutu i klasy cech mieszkania."""
    # Ta sama oferta pojawia się w wielu miesiącach. Do analiz przekrojowych bierzemy ostatni
    # zrzut (osobno sprzedaż i najem), a wszystkie zrzuty zostają do analizy trendu cen.
    latest = df.groupby(["offer_id", "offer_type"])["snapshot_month"].transform("max")
    return df.assign(
        is_latest=df["snapshot_month"] == latest,
        area_class=classify(df["area_m2"], AREA_BINS, AREA_LABELS),
        age_class=classify(df["build_year"], AGE_BINS, AGE_LABELS),
        rooms_class=classify(df["rooms"], ROOMS_BINS, ROOMS_LABELS),
        floor_class=classify(df["floor"], FLOOR_BINS, FLOOR_LABELS),
    )


def run() -> list[tuple[str, int]]:
    df = cast_types(read_table(BRONZE, "apartments"))
    reason = reject_reason(df)
    rejected = df[reason != ""].assign(reason=reason[reason != ""])
    clean = add_features(df[reason == ""])
    for name, count in rejected["reason"].value_counts().items():
        log.info("Odrzucone oferty: %s = %d", name, count)
    return [
        ("apartments", write_silver(clean, "apartments")),
        ("rejected", write_silver(rejected, "rejected")),
    ]
