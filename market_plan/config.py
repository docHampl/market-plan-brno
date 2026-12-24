"""Nastavení projektu na jednom místě.

Když chceš něco změnit (jiné město, jinou zásobu hodin, jinou cenu), stačí
upravit hodnotu tady. V ostatních souborech se čísla neopakují.
"""

from pathlib import Path

# --- Cesty k souborům -------------------------------------------------------
PROJECT_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_DIR / "data" / "raw"
PROCESSED_DIR = PROJECT_DIR / "data" / "processed"
OUTPUT_DIR = PROJECT_DIR / "outputs"

WEATHER_FILE = RAW_DIR / "weather_brno.csv"
FORECAST_ARCHIVE_FILE = RAW_DIR / "weather_forecast_archive_brno.csv"
BACKTEST_FILE = PROCESSED_DIR / "backtest_predictions.csv"

# --- Místo měření -----------------------------------------------------------
LOCATION_NAME = "Masarykova / náměstí Svobody"
LATITUDE = 49.1951
LONGITUDE = 16.6068
TIMEZONE = "Europe/Prague"

# --- Hodiny, se kterými pracujeme -------------------------------------------
# Hodina 6 znamená interval 6:00–7:00. Poslední modelovaná hodina je 21:00–22:00.
# Noc vynecháváme: stánek je zavřený a model by se učil zbytečnosti.
FIRST_HOUR = 6
LAST_HOUR = 21

# --- Oprava úrovně ----------------------------------------------------------
# Počet lidí v centru se během měsíců posouvá (v roce 2026 vyskočil o desítky
# procent). Posledních 28 naměřených dní proto model při učení nevidí a
# použijeme je jen k tomu, abychom předpověď posunuli na aktuální úroveň.
CALIBRATION_DAYS = 28

# --- Test na minulosti ------------------------------------------------------
# Město zveřejňuje měření se zpožděním. Při testu proto předstíráme, že
# posledních 14 dní před předpovídaným týdnem ještě neznáme.
BACKTEST_START = "2025-01-06"
DATA_DELAY_DAYS = 14

# --- Výchozí hodnoty podnikání ----------------------------------------------
DEFAULT_CONVERSION = 0.01      # nakoupí 1 ze 100 průchodů
DEFAULT_PRICE = 85.0           # průměrná útrata zákazníka v Kč
DEFAULT_UNIT_COST = 30.0       # suroviny a obal na zákazníka v Kč
DEFAULT_FIXED_COST = 3500.0    # pronájem, doprava, energie na den v Kč
DEFAULT_HOURLY_COST = 500.0    # mzdy za jednu hodinu provozu v Kč

RANDOM_SEED = 42
