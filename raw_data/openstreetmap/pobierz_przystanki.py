"""
Pobiera przystanki komunikacji miejskiej z OpenStreetMap (Overpass API)
dla listy miast i zapisuje je do plików JSON.

Dla każdego przystanku zapisywane są:
  id   – identyfikator węzła OSM
  name – nazwa przystanku
  type – bus | tram | subway | train
  lat  – szerokość geograficzna
  lon  – długość geograficzna

Użycie:
    pip install requests
    python pobierz_przystanki.py                      # miasta z listy MIASTA
    python pobierz_przystanki.py Krakow Gdansk        # wybrane miasta
    python pobierz_przystanki.py --out dane Poznań    # inny katalog wyjściowy
"""

import argparse
import json
import re
import sys
import time
import random
from pathlib import Path

import requests

OVERPASS_URLS = [
    "https://overpass-api.de/api/interpreter",
]
# Nazwa pliku -> nazwa w OSM
MIASTA = {
    "Warszawa": "Warszawa",
    "Krakow": "Kraków",
    "Gdansk": "Gdańsk",
    "Wroclaw": "Wrocław",
    "Lodz": "Łódź",
    "Bydgoszcz": "Bydgoszcz",
    "Gdynia": "Gdynia",
    "Poznan": "Poznań",
    "Lublin": "Lublin",
    "Szczecin": "Szczecin",
    "Katowice": "Katowice",
    "Radom": "Radom",
    "Bialystok": "Białystok",
    "Rzeszow": "Rzeszów",
    "Czestochowa": "Częstochowa",
}

# Zapytanie Overpass QL: obszar miasta (granica administracyjna) i wszystkie
# węzły będące przystankami autobusowymi, tramwajowymi, metra lub kolejowymi.
QUERY_TEMPLATE = """
[out:json][timeout:60];
area["name"="{city}"]["boundary"="administrative"]["admin_level"~"^(6|7|8)$"]->.miasto;
(
  node(area.miasto)["highway"="bus_stop"];
  node(area.miasto)["railway"="tram_stop"];
  node(area.miasto)["railway"~"^(station|halt)$"];
  node(area.miasto)["station"="subway"];
  node(area.miasto)["public_transport"="platform"]["bus"="yes"];
  node(area.miasto)["public_transport"="platform"]["tram"="yes"];
);
out body;
"""


def stop_type(tags: dict) -> str | None:
    """Określa typ przystanku na podstawie tagów OSM."""
    if tags.get("station") == "subway" or tags.get("subway") == "yes":
        return "subway"
    if tags.get("railway") == "tram_stop" or tags.get("tram") == "yes":
        return "tram"
    if tags.get("railway") in ("station", "halt") or tags.get("train") == "yes":
        return "train"
    if tags.get("highway") == "bus_stop" or tags.get("bus") == "yes":
        return "bus"
    return None


def _error_text(r: requests.Response) -> str:
    """Krótki opis błędu z odpowiedzi serwera (Overpass zwraca błędy jako HTML)."""
    m = re.search(r"Error</strong>:\s*([^<]+)", r.text)
    if m:
        return m.group(1).strip()[:120]
    return f"HTTP {r.status_code}"


def overpass(query: str, retries: int = 60) -> dict:
    """Wysyła zapytanie do Overpass API, ponawiając je przy przeciążeniu serwera."""
    last_err = None
    for attempt in range(retries):
        url = OVERPASS_URLS[attempt % len(OVERPASS_URLS)]
        host = url.split("/")[2]
        try:
            r = requests.post(
                url,
                data={"data": query},
                headers={"User-Agent": "przystanki-osm/1.0"},
                timeout=240,
            )
            if r.ok and "json" in r.headers.get("content-type", ""):
                return r.json()
            if r.status_code == 429:  # jesli limit API dla mojego IP, poczekaj dluzej
                wait = 60
            else:                     # 502/504 – serwer pełny
                wait = 15 + random.uniform(0, 5)
            raise RuntimeError(_error_text(r))
        except (requests.RequestException, ValueError) as e:
            wait = 15 + random.uniform(0, 5)
            last_err = f"{host}: {e}"
        except RuntimeError as e:
            last_err = f"{host}: {e}"
        print(f"  błąd ({last_err}), ponawiam za {wait:.0f} s...", file=sys.stderr, flush=True)
        time.sleep(wait)
    raise RuntimeError(f"Nie udało się pobrać danych: {last_err}")


def fetch_city(city: str) -> list[dict]:
    data = overpass(QUERY_TEMPLATE.format(city=city.replace('"', '\\"')))
    stops = {}
    for el in data.get("elements", []):
        if el.get("type") != "node":
            continue
        tags = el.get("tags", {})
        typ = stop_type(tags)
        if typ is None:
            continue
        stops[el["id"]] = {
            "id": el["id"],
            "name": tags.get("name"),
            "type": typ,
            "lat": el["lat"],
            "lon": el["lon"],
        }
    return sorted(stops.values(), key=lambda s: (s["type"], s["name"] or "", s["id"]))


def main() -> None:
    p = argparse.ArgumentParser(description="Pobieranie przystanków z OSM (Overpass API)")
    p.add_argument("miasta", nargs="*", help="nazwy miast (domyślnie lista MIASTA)")
    p.add_argument("--out", default="przystanki", help="katalog na pliki JSON")
    p.add_argument("--pause", type=float, default=5, help="przerwa między miastami [s]")
    p.add_argument("--force", action="store_true", help="pobierz ponownie istniejące pliki")
    args = p.parse_args()

    cities = args.miasta or list(MIASTA)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    summary = {}
    for i, city in enumerate(cities):
        osm_name = MIASTA.get(city, city)
        path = out_dir / f"{city}.json"
        if path.exists() and not args.force:
            print(f"[{i + 1}/{len(cities)}] {city}: plik już jest, pomijam (--force, by pobrać ponownie)")
            continue
        print(f"[{i + 1}/{len(cities)}] {city} ({osm_name})...", flush=True)
        try:
            stops = fetch_city(osm_name)
            if not stops:
                raise RuntimeError(f"brak wyników – sprawdź nazwę '{osm_name}' w OSM")
        except RuntimeError as e:
            print(f"  POMINIĘTO: {e}", file=sys.stderr)
            continue

        counts = {}
        for s in stops:
            counts[s["type"]] = counts.get(s["type"], 0) + 1
        summary[city] = {"total": len(stops), **counts}
        print(f"  {len(stops)} przystanków: {counts}", flush=True)

        path.write_text(
            json.dumps(
                {"city": city, "osm_name": osm_name, "stops": stops},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        if i < len(cities) - 1:
            time.sleep(args.pause)

    (out_dir / "_podsumowanie.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Gotowe. Pliki w: {out_dir.resolve()}")


if __name__ == "__main__":
    main()
