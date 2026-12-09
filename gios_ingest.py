"""
Ingest GIOŚ (API v1) -> warstwa bronze.

Tryby:
  python gios_ingest.py stations            # stacje + stanowiska (PM10, PM2.5, NO2) dla 15 miast
  python gios_ingest.py current             # bieżące pomiary (ostatnie ~3 dni) – "strumień", odpalać cyklicznie
  python gios_ingest.py archive 2024-06-01 2024-06-30   # dane archiwalne z API (wolne: limit 2 żądania/min)

Bronze = surowy JSON bez zmian; każdy plik z datą pobrania w nazwie.
Wymaga: pip install requests
"""
import json
import sys
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

import requests

BASE = "https://api.gios.gov.pl/pjp-api/v1/rest"
OUT = Path("bronze/gios")
PARAMS = {"PM10", "PM2.5", "NO2"}

# miasta z datasetu Kaggle "Apartment Prices in Poland"
CITIES = {
    "warszawa", "krakow", "wroclaw", "lodz", "poznan", "gdansk", "gdynia",
    "szczecin", "bydgoszcz", "lublin", "katowice", "bialystok",
    "czestochowa", "radom", "rzeszow",
}

session = requests.Session()
# API v1 zwraca JSON-LD (application/ld+json); samo "application/json" daje 406
session.headers["Accept"] = "application/ld+json, application/json;q=0.9, */*;q=0.8"


def norm(s: str) -> str:
    """'Kraków' -> 'krakow' (ł nie rozkłada się przez NFKD, więc osobno)."""
    s = (s or "").lower().replace("ł", "l")
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def get(url, params=None, min_interval=1.0, retries=5):
    """GET z prostym throttlingiem i backoffem na 429/5xx."""
    for attempt in range(retries):
        r = session.get(url, params=params, timeout=60)
        if r.status_code == 200:
            time.sleep(min_interval)
            return r.json()
        if r.status_code in (429, 500, 502, 503, 504):
            wait = int(r.headers.get("Retry-After", 30 * (attempt + 1)))
            print(f"  {r.status_code} -> czekam {wait}s", file=sys.stderr)
            time.sleep(wait)
            continue
        time.sleep(min_interval)
        try:
            body = r.json()
        except ValueError:
            body = {"raw": r.text[:500]}
        raise ApiError(r.status_code, r.url, body)
    raise RuntimeError(f"Nie udało się pobrać {url}")


class ApiError(Exception):
    def __init__(self, status, url, body):
        self.status, self.url, self.body = status, url, body
        self.code = body.get("error_code") if isinstance(body, dict) else None
        super().__init__(f"HTTP {status} {self.code or ''} dla {url}: {body}")


# stanowiska manualne (np. grawimetryczne PM) nie mają danych bieżących,
# tylko archiwalne po 4–8 tygodniach -> API-ERR-100003
MANUAL_ERR = "API-ERR-100003"
MANUAL_FILE = OUT / "manual_sensors.json"


def first_list(payload: dict) -> list:
    """Odpowiedzi v1 mają listę pod polskim kluczem (np. 'Lista stacji pomiarowych').
    Bierzemy pierwszą wartość-listę, żeby nie zależeć od dokładnej nazwy klucza."""
    for k, v in payload.items():
        if isinstance(v, list):
            return v
    return []


def get_all_pages(url, params=None, min_interval=1.0):
    """Paginacja v1: parametry page/size, w odpowiedzi 'links.next' i 'totalPages'."""
    params = dict(params or {}, page=0, size=500)
    items = []
    while True:
        payload = get(url, params, min_interval)
        items.extend(first_list(payload))
        total = payload.get("totalPages", 1)
        params["page"] += 1
        if params["page"] >= total:
            return items


def pick(d: dict, *candidates):
    """Pobiera pole po jednej z możliwych nazw (polskie klucze v1)."""
    for c in candidates:
        if c in d:
            return d[c]
    return None


def save(name: str, data):
    OUT.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = OUT / f"{name}_{ts}.json"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"zapisano {path}")
    return path


# ---------------------------------------------------------------- tryby

def cmd_stations():
    stations = get_all_pages(f"{BASE}/station/findAll")
    print(f"wszystkich stacji: {len(stations)}; przykładowe klucze: {list(stations[0].keys())}")
    save("stations_all", stations)  # bronze: pełna lista, filtr dopiero w silver

    ours = [s for s in stations if norm(pick(s, "Nazwa miasta", "city", "cityName")) in CITIES]
    print(f"stacji w naszych miastach: {len(ours)}")

    sensors = []
    for s in ours:
        sid = pick(s, "Identyfikator stacji", "id")
        for sen in get_all_pages(f"{BASE}/station/sensors/{sid}"):
            code = pick(sen, "Wskaźnik - kod", "Wskaźnik - wzór", "paramCode")
            if code in PARAMS:
                sensors.append(sen)
    print(f"stanowisk PM10/PM2.5/NO2: {len(sensors)}")
    save("sensors", sensors)


def latest(prefix: str) -> list:
    files = sorted(OUT.glob(f"{prefix}_*.json"))
    if not files:
        sys.exit(f"Brak {prefix}_*.json – najpierw uruchom: python gios_ingest.py stations")
    return json.loads(files[-1].read_text(encoding="utf-8"))


def cmd_current():
    manual = set(json.loads(MANUAL_FILE.read_text())) if MANUAL_FILE.exists() else set()
    out, errors, ok = [], [], 0
    for sen in latest("sensors"):
        sid = pick(sen, "Identyfikator stanowiska", "id")
        if sid in manual:
            continue
        try:
            payload = get(f"{BASE}/data/getData/{sid}", {"size": 500})
        except ApiError as e:
            if e.code == MANUAL_ERR:
                manual.add(sid)  # zapamiętujemy, kolejne uruchomienia je pominą
            else:
                print(f"  pomijam sensor {sid}: {e}", file=sys.stderr)
                errors.append({"sensor_id": sid, "status": e.status, "body": e.body})
            continue
        out.append({"sensor_id": sid, "response": payload})
        ok += 1
    MANUAL_FILE.parent.mkdir(parents=True, exist_ok=True)
    MANUAL_FILE.write_text(json.dumps(sorted(manual)))
    print(f"pobrano: {ok}, manualne (pominięte): {len(manual)}, inne błędy: {len(errors)}")
    save("current", {"data": out, "errors": errors})


def cmd_archive(date_from: str, date_to: str):
    # limit API: 2 żądania/min -> co najmniej 31 s między żądaniami
    out = []
    for sen in latest("sensors"):
        sid = pick(sen, "Identyfikator stanowiska", "id")
        try:
            rows = get_all_pages(
                f"{BASE}/archivalData/getDataBySensor/{sid}",
                {"dateFrom": f"{date_from} 00:00", "dateTo": f"{date_to} 23:00"},
                min_interval=31,
            )
        except ApiError as e:
            print(f"  pomijam sensor {sid}: {e}", file=sys.stderr)
            continue
        out.append({"sensor_id": sid, "rows": rows})
        print(f"  sensor {sid}: {len(rows)} wierszy")
    save(f"archive_{date_from}_{date_to}", out)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    mode = sys.argv[1]
    if mode == "stations":
        cmd_stations()
    elif mode == "current":
        cmd_current()
    elif mode == "archive" and len(sys.argv) == 4:
        cmd_archive(sys.argv[2], sys.argv[3])
    else:
        sys.exit(__doc__)
