"""Bronze: dane GIOŚ (XLSX) -> bronze/gios_stations, bronze/gios_stands, bronze/gios_measurements.

Arkusz pomiarów ma układ szeroki: kilka wierszy nagłówka (Nr, Kod stacji, Wskaźnik, Czas uśredniania,
Jednostka, Kod stanowiska), potem jeden wiersz na datę i jedna kolumna na stanowisko.
Obracamy go do postaci długiej: jeden wiersz = jeden pomiar.
"""

from datetime import datetime
from pathlib import Path

import pandas as pd

from config import GIOS_DIR, GIOS_FILES, GIOS_META, GIOS_YEARS
from src.common import get_logger, write_bronze

log = get_logger(__name__)

# Etykieta wiersza nagłówka (kolumna A arkusza) -> nazwa pola w Bronze
HEADER_LABELS = {
    "Kod stacji": "station_code",
    "Wskaźnik": "indicator",
    "Czas uśredniania": "averaging",
    "Jednostka": "unit",
}
MEASUREMENT_COLUMNS = [
    "station_code",
    "stand_code",
    "indicator",
    "averaging",
    "unit",
    "measured_at",
    "value",
]


def read_meta_sheet(sheet: str) -> pd.DataFrame:
    """Czyta arkusz metadanych bez zmian; usuwa tylko puste kolumny bez nagłówka (artefakt Excela)."""
    df = pd.read_excel(GIOS_META, sheet_name=sheet, dtype=object)
    unnamed = [
        c for c in df.columns if str(c).startswith("Unnamed:") and df[c].isna().all()
    ]
    return df.drop(columns=unnamed).assign(_source=GIOS_META.name)


def read_measurements(path: Path) -> pd.DataFrame:
    """Zamienia arkusz pomiarów z układu szerokiego na długi i pomija puste komórki (brak pomiaru)."""
    raw = pd.read_excel(path, header=None, dtype=object)
    # Nagłówek kończy się na pierwszym wierszu z datą w kolumnie A. Zwykle ma 6 wierszy,
    # ale np. 2023_NO2_1g.xlsx ma 7: w wierszu „Kod stanowiska” jest rok, a kody
    # stanowisk są w dodatkowym wierszu „Czas pomiaru”. Dlatego kod stanowiska bierzemy
    # z ostatniego wiersza nagłówka, a pozostałe pola po etykietach.
    is_date = raw[0].map(lambda v: isinstance(v, datetime))
    if not is_date.any():
        raise ValueError(f"{path.name}: nie znaleziono wierszy z datą pomiaru")
    n_header = int(is_date.to_numpy().argmax())
    labels = {str(v): i for i, v in enumerate(raw.iloc[:n_header, 0])}
    header = pd.DataFrame(
        {field: raw.iloc[labels[label], 1:] for label, field in HEADER_LABELS.items()}
    ).assign(stand_code=raw.iloc[n_header - 1, 1:])
    data = raw.iloc[n_header:].rename(columns={0: "measured_at"})
    long = data.melt(id_vars="measured_at", var_name="col", value_name="value").dropna(
        subset=["value"]
    )
    long = long.join(header, on="col")
    return long[MEASUREMENT_COLUMNS].assign(_source=path.name)


def run() -> list[tuple[str, int]]:
    results = [
        ("gios_stations", write_bronze(read_meta_sheet("STACJE"), "gios_stations")),
        ("gios_stands", write_bronze(read_meta_sheet("STANOWISKA"), "gios_stands")),
    ]
    frames = []
    for year in GIOS_YEARS:
        for name in GIOS_FILES:
            path = GIOS_DIR / str(year) / f"{year}_{name}.xlsx"
            frames.append(read_measurements(path))
            log.info("GIOŚ: %s -> %d pomiarów", path.name, len(frames[-1]))
    measurements = pd.concat(frames, ignore_index=True)
    results.append(
        ("gios_measurements", write_bronze(measurements, "gios_measurements"))
    )
    return results
