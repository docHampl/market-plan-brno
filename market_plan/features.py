"""Příprava vysvětlujících proměnných pro model.

Jeden řádek tabulky popisuje jednu hodinu: kdy je, jaký je den a jaké je počasí.
"""

from datetime import date, timedelta

import holidays
import numpy as np
import pandas as pd

from market_plan import config
from market_plan.load_data import WEATHER_COLUMNS

CALENDAR_COLUMNS = ["hour", "weekday", "season_sin", "season_cos", "is_holiday", "is_advent"]
FEATURE_COLUMNS = CALENDAR_COLUMNS + WEATHER_COLUMNS


def advent_start(year):
    """Vrátí datum první adventní neděle.

    Je to čtvrtá neděle před 25. prosincem. Čtvrtá adventní neděle je
    poslední neděle do 24. prosince a první je o tři týdny dřív.
    """
    christmas_eve = date(year, 12, 24)
    days_since_sunday = (christmas_eve.weekday() + 1) % 7
    fourth_sunday = christmas_eve - timedelta(days=days_since_sunday)
    return fourth_sunday - timedelta(weeks=3)


def is_advent(day):
    """Řekne, jestli den spadá do adventu (první neděle až 23. prosince)."""
    return advent_start(day.year) <= day <= date(day.year, 12, 23)


def make_calendar_features(times):
    """Vytvoří proměnné, které známe jen z data a času."""
    czech_holidays = holidays.CZ(years=range(times.min().year, times.max().year + 1))
    days = pd.Series(times.date, index=times)

    # Roční období zapisujeme jako bod na kružnici. Díky tomu model ví, že
    # 31. prosinec a 1. leden jsou sousedé, a ne opačné konce roku.
    angle = 2 * np.pi * times.dayofyear / 365.25

    return pd.DataFrame(
        {
            "hour": times.hour,
            "weekday": times.dayofweek,
            "season_sin": np.sin(angle),
            "season_cos": np.cos(angle),
            "is_holiday": days.map(lambda day: day in czech_holidays).astype(int),
            "is_advent": days.map(is_advent).astype(int),
        },
        index=times,
    )


def make_features(times, weather):
    """Spojí kalendář s počasím podle hodiny.

    Hodina bez počasí v tabulce zůstane s prázdnou hodnotou. O tom, co s ní,
    rozhoduje až ten, kdo tabulku používá.
    """
    return make_calendar_features(times).join(weather, how="left")[FEATURE_COLUMNS]


def make_training_table(pedestrians, weather):
    """Připraví tabulku pro učení: proměnné a skutečný počet průchodů."""
    daytime = pedestrians[
        pedestrians.index.hour.isin(range(config.FIRST_HOUR, config.LAST_HOUR + 1))
    ]
    table = make_features(daytime.index, weather)
    table["pedestrians"] = daytime
    return table.dropna()


def hours_of_day(day):
    """Vrátí všechny modelované hodiny jednoho dne."""
    start = pd.Timestamp(day) + pd.Timedelta(hours=config.FIRST_HOUR)
    return pd.date_range(start, periods=config.LAST_HOUR - config.FIRST_HOUR + 1, freq="h")
