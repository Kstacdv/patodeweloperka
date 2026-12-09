"""Silver: pomiary i stacje GIOŚ -> silver/air_stations (jeden wiersz na stację i rok).

Średnia roczna opisuje lokalizację lepiej niż pojedyncze pomiary, które są bardzo zmienne.
Liczymy ją ze średnich dobowych i tylko dla serii kompletnych w co najmniej 75%.
"""

import calendar

import pandas as pd

from config import (
    AIR_MIN_COMPLETENESS,
    BRONZE,
    CITY_NAMES,
    HOURS_PER_DAY_MIN,
    POLAND_LAT,
    POLAND_LON,
)
from src.common import get_logger, read_table, write_silver

log = get_logger(__name__)

INDICATORS = {"PM2.5": "pm25", "PM10": "pm10", "NO2": "no2"}
# Gdy stacja ma oba rodzaje pomiaru, bierzemy dobowy (24g): to oficjalna średnia GIOŚ.
SOURCE_PRIORITY = {"24g": 0, "1g": 1}
DAY_KEY = ["station_code", "indicator", "year", "day"]


def read_measurements() -> pd.DataFrame:
    cols = ["station_code", "indicator", "averaging", "measured_at", "value", "_source"]
    m = read_table(BRONZE, "gios_measurements", columns=cols)
    return m.assign(
        # Rok z nazwy pliku: ostatni pomiar godzinowy roku ma znacznik 1 stycznia 00:00 następnego roku.
        year=m["_source"].str[:4].astype(int),
        value=pd.to_numeric(m["value"]),
        measured_at=pd.to_datetime(m["measured_at"], format="%Y-%m-%d %H:%M:%S"),
    ).drop(columns="_source")


def daily_means(m: pd.DataFrame) -> pd.DataFrame:
    """Średnie dobowe: z pliku 24g wprost, z pliku 1g liczone z dni z co najmniej 18 godzinami."""
    daily = m[m["averaging"] == "24g"].assign(
        day=lambda d: d["measured_at"].dt.normalize()
    )
    daily = daily[DAY_KEY + ["value"]].assign(source="24g")

    hourly = m[m["averaging"] == "1g"]
    # Znacznik godzinowy oznacza koniec godziny pomiaru, więc 00:00 należy do poprzedniego dnia.
    hourly = hourly.assign(
        day=(hourly["measured_at"] - pd.Timedelta(hours=1)).dt.normalize()
    )
    from_hourly = hourly.groupby(DAY_KEY)["value"].agg(["mean", "size"]).reset_index()
    from_hourly = from_hourly[from_hourly["size"] >= HOURS_PER_DAY_MIN]
    from_hourly = from_hourly.rename(columns={"mean": "value"})[DAY_KEY + ["value"]]

    days = pd.concat([daily, from_hourly.assign(source="1g")], ignore_index=True)
    return days[days["day"].dt.year == days["year"]]


def annual_means(daily: pd.DataFrame) -> pd.DataFrame:
    """Średnia roczna dla każdej stacji, wskaźnika i roku z najlepszego kompletnego źródła."""
    key = ["station_code", "indicator", "year", "source"]
    annual = daily.groupby(key)["value"].agg(["mean", "size"]).reset_index()
    days_in_year = annual["year"].map(lambda y: 366 if calendar.isleap(y) else 365)
    annual = annual[annual["size"] >= AIR_MIN_COMPLETENESS * days_in_year]
    annual = annual.sort_values("source", key=lambda s: s.map(SOURCE_PRIORITY))
    annual = annual.drop_duplicates(["station_code", "indicator", "year"])

    wide = annual.pivot(
        index=["station_code", "year"], columns="indicator", values=["mean", "source"]
    )
    out = pd.DataFrame(index=wide.index)
    for indicator, short in INDICATORS.items():
        out[f"{short}_avg"] = wide["mean"].get(indicator).astype(float).round(2)
        if short != "no2":  # NO2 ma tylko pomiar godzinowy, źródło jest zawsze to samo
            out[f"{short}_source"] = wide["source"].get(indicator).astype("string")
    return out.reset_index()


def read_stations() -> pd.DataFrame:
    s = read_table(BRONZE, "gios_stations")
    # Arkusz STACJE zawiera powtórzone identyczne wiersze (np. OpKrap3Maja), więc zostawiamy
    # jeden wiersz na kod stacji.
    duplicated = s["Kod stacji"].duplicated()
    if duplicated.any():
        log.info("Powtórzone stacje w metadanych (usuwamy): %d", duplicated.sum())
    s = s[~duplicated]
    return pd.DataFrame(
        {
            "station_code": s["Kod stacji"],
            "station_name": s["Nazwa stacji"],
            "city": s["Miejscowość"],
            "voivodeship": s["Województwo"].str.lower(),
            "lat": pd.to_numeric(s["WGS84 φ N"], errors="coerce"),
            "lon": pd.to_numeric(s["WGS84 λ E"], errors="coerce"),
            "station_type": s["Typ stacji"],
            "area_type": s["Typ obszaru"],
            "closed": pd.to_datetime(s["Data zamknięcia"], format="%Y-%m-%d %H:%M:%S"),
        }
    )


def run() -> list[tuple[str, int]]:
    annual = annual_means(daily_means(read_measurements()))
    stations = read_stations()

    unknown = sorted(set(annual["station_code"]) - set(stations["station_code"]))
    if unknown:
        log.warning("Pomiary bez stacji w metadanych (pomijamy): %s", unknown)
    df = annual.merge(stations, on="station_code", how="inner")

    # Stacja czynna w danym roku: bez daty zamknięcia albo zamknięta najwcześniej 31 grudnia.
    year_end = pd.to_datetime(df["year"].astype(str) + "-12-31")
    active = df["closed"].isna() | (df["closed"] >= year_end)
    in_poland = df["lat"].between(*POLAND_LAT) & df["lon"].between(*POLAND_LON)
    df = df[active & in_poland].drop(columns="closed")

    cities = set(CITY_NAMES.values())
    pm25 = df[df["city"].isin(cities) & df["pm25_avg"].notna()]
    log.info(
        "Stacje z PM2.5 w 15 miastach (rok: liczba): %s",
        pm25.groupby("year").size().to_dict(),
    )
    return [("air_stations", write_silver(df, "air_stations"))]
