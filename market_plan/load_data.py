"""Načtení dat: počty chodců, historie počasí a předpověď počasí."""

import io
import zipfile

import pandas as pd
import requests

from market_plan import config

PEDESTRIAN_COLUMNS = {"cas", "rada", "pocet"}
WEATHER_COLUMNS = ["temperature", "rain", "wind"]

# Vlevo název v Open-Meteo, vpravo kratší název, který používáme v projektu.
OPEN_METEO_NAMES = {
    "temperature_2m": "temperature",
    "precipitation": "rain",
    "wind_speed_10m": "wind",
}


# Balíčky městského portálu data.Brno: uzavřené roky a běžící rok.
SENSOR_ARCHIVES = [
    "https://www.arcgis.com/sharing/rest/content/items/b3bd49f307864497962634c6d936006a/data",
    "https://www.arcgis.com/sharing/rest/content/items/06c50cdcd35644f49496168df4badd7b/data",
]


class DataError(Exception):
    """Srozumitelná chyba: data chybí nebo nemají očekávaný tvar."""


def load_pedestrians(folder=config.RAW_DIR):
    """Načte hodinové počty chodců ze všech ročních souborů.

    Vrací řadu (Series), kde index je začátek hodiny a hodnota počet průchodů.
    Chybějící hodina v řadě chybí. Nedoplňujeme nulu, protože výpadek senzoru
    neznamená prázdnou ulici.
    """
    files = sorted(folder.glob("namesti_svobody_*.csv"))
    if not files:
        raise DataError(
            f"Ve složce {folder} nejsou soubory namesti_svobody_*.csv. "
            "Návod ke stažení je v README."
        )

    yearly_tables = []
    for file in files:
        table = pd.read_csv(file)
        missing = PEDESTRIAN_COLUMNS - set(table.columns)
        if missing:
            raise DataError(f"V souboru {file.name} chybí sloupce: {sorted(missing)}")
        yearly_tables.append(table)

    table = pd.concat(yearly_tables, ignore_index=True)
    table = table[table["rada"] == "chodci"]

    # Nečitelné hodnoty se změní na prázdné a hned je zahodíme.
    time = pd.to_datetime(table["cas"], errors="coerce")
    count = pd.to_numeric(table["pocet"], errors="coerce")
    pedestrians = pd.Series(count.values, index=time, name="pedestrians").dropna()
    pedestrians = pedestrians[pedestrians.index.notna() & (pedestrians >= 0)]

    # Stejná hodina může být v datech dvakrát: při přechodu na zimní čas, nebo když
    # ji má oficiální soubor i doplněk z dashboardu. Necháme první výskyt. Soubory
    # jdou podle abecedy, takže namesti_svobody_2026.csv má přednost před doplňkem
    # namesti_svobody_2026_dashboard.csv.
    pedestrians = pedestrians[~pedestrians.index.duplicated()].sort_index()
    if pedestrians.empty:
        raise DataError("Soubory se načetly, ale neobsahují žádná měření chodců.")
    return pedestrians.astype(float)


def download_pedestrians(folder=config.RAW_DIR):
    """Stáhne z data.Brno nejnovější měření a uloží je po rocích.

    Balíčky obsahují desítky míst. Uložíme jen náměstí Svobody. Existující
    soubory za stejný rok se přepíšou novější verzí. Vrací uložené cesty.
    """
    saved = []
    for url in SENSOR_ARCHIVES:
        try:
            response = requests.get(url, timeout=120)
            response.raise_for_status()
            archive = zipfile.ZipFile(io.BytesIO(response.content))
        except (requests.RequestException, zipfile.BadZipFile) as error:
            raise DataError(f"Měření se nepodařilo stáhnout: {error}") from error

        for name in archive.namelist():
            # Cesta v balíčku vypadá takto: data/tsb/2026/namesti_svobody_pocty.csv
            if name.endswith("/namesti_svobody_pocty.csv"):
                year = int(name.split("/")[-2])
                target = folder / f"namesti_svobody_{year}.csv"
                target.write_bytes(archive.read(name))
                saved.append(target)
    if not saved:
        raise DataError("V balíčcích z data.Brno chybí soubor pro náměstí Svobody.")
    return saved


def describe_quality(pedestrians):
    """Shrne kvalitu měření: období, počet hodin a podíl chybějících hodin."""
    all_hours = pd.date_range(pedestrians.index.min(), pedestrians.index.max(), freq="h")
    return {
        "first_hour": pedestrians.index.min(),
        "last_hour": pedestrians.index.max(),
        "measured_hours": len(pedestrians),
        "missing_share": 1 - len(pedestrians) / len(all_hours),
    }


def load_weather(file=config.WEATHER_FILE):
    """Načte uloženou historii počasí. Index je začátek hodiny."""
    if not file.exists():
        raise DataError(f"Chybí soubor {file.name}. Vytvoří ho příkaz: python main.py --download")
    weather = pd.read_csv(file, parse_dates=["time"], index_col="time")
    missing = set(WEATHER_COLUMNS) - set(weather.columns)
    if missing:
        raise DataError(f"V souboru {file.name} chybí sloupce: {sorted(missing)}")
    return weather[WEATHER_COLUMNS]


def load_forecast_archive(file=config.FORECAST_ARCHIVE_FILE):
    """Načte dřívější předpovědi počasí, jak byly vydané 1, 3 a 7 dní předem.

    Vrací slovník {počet dní předem: tabulka počasí}. Používá ho jen test na
    minulosti, aby model nedostal počasí, které tehdy nikdo neznal.
    """
    if not file.exists():
        raise DataError(f"Chybí soubor {file.name}. Je součástí repozitáře.")
    archive = pd.read_csv(file, parse_dates=["time"])
    return {
        lead: part.drop_duplicates("time").set_index("time")[WEATHER_COLUMNS]
        for lead, part in archive.groupby("lead_days")
    }


def download_weather_history(start, end):
    """Stáhne skutečné hodinové počasí v Brně mezi dvěma dny (včetně)."""
    return _call_open_meteo(
        "https://archive-api.open-meteo.com/v1/archive",
        {"start_date": str(start), "end_date": str(end)},
    )


def download_weather_forecast(days=7):
    """Stáhne aktuální předpověď počasí pro Brno na několik dní dopředu."""
    return _call_open_meteo(
        "https://api.open-meteo.com/v1/forecast", {"forecast_days": days}
    )


def _call_open_meteo(url, extra_parameters):
    """Společná část obou stahování: dotaz, kontrola odpovědi, převod na tabulku."""
    parameters = {
        "latitude": config.LATITUDE,
        "longitude": config.LONGITUDE,
        "timezone": config.TIMEZONE,
        "hourly": ",".join(OPEN_METEO_NAMES),
        **extra_parameters,
    }
    try:
        response = requests.get(url, params=parameters, timeout=60)
        response.raise_for_status()
        hourly = response.json()["hourly"]
    except (requests.RequestException, KeyError, ValueError) as error:
        raise DataError(f"Počasí se nepodařilo stáhnout: {error}") from error

    weather = pd.DataFrame(hourly).rename(columns=OPEN_METEO_NAMES)
    weather["time"] = pd.to_datetime(weather["time"])
    weather = weather.drop_duplicates("time").set_index("time")
    return weather[WEATHER_COLUMNS].dropna()
