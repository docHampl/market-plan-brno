"""Poctivý test na minulosti (backtest).

Každý týden se vrátíme v čase, model naučíme jen na tom, co by tehdy bylo
známé, a necháme ho předpovědět následujících sedm dní. Pak se podíváme,
o kolik se spletl a kolik by stánek podle jeho rad vydělal.
"""

import pandas as pd

from market_plan import config, economics
from market_plan.features import make_features
from market_plan.load_data import DataError
from market_plan.model import HistoricalAverage, make_linear_model, make_tree_model

ACTUAL = "skutečnost"
APP_MODEL = "stromy, předpověď 1 den předem"


def run_backtest(table, forecast_archive, start=config.BACKTEST_START, report=print):
    """Projde historii týden po týdnu a vrátí předpovědi všech modelů.

    table:            výstup make_training_table
    forecast_archive: výstup load_forecast_archive
    Výsledek má řádek pro každou hodinu a sloupec pro každý model.
    """
    results = []
    for week_start in pd.date_range(start, table.index.max(), freq="7D"):
        week_end = week_start + pd.Timedelta(days=7)
        week = table[(table.index >= week_start) & (table.index < week_end)]
        known_until = week_start - pd.Timedelta(days=config.DATA_DELAY_DAYS)
        history = table[table.index < known_until]
        if week.empty:
            continue  # celý týden vypadl senzor

        with_weather = make_tree_model().fit(history)
        prediction = pd.DataFrame({ACTUAL: week["pedestrians"]})
        prediction["historický průměr"] = HistoricalAverage().fit(history).predict(week)
        prediction["lineární regrese"] = make_linear_model().fit(history).predict(week)
        prediction["stromy bez počasí"] = (
            make_tree_model(use_weather=False).fit(history).predict(week)
        )
        prediction["stromy, skutečné počasí"] = with_weather.predict(week)

        # Tentýž model, ale s počasím tak, jak ho tehdy hlásila předpověď.
        for lead, weather in forecast_archive.items():
            name = f"stromy, předpověď {lead} {_day_word(lead)} předem"
            prediction[name] = with_weather.predict(make_features(week.index, weather))

        results.append(prediction)
        report(f"  týden od {week_start:%d. %m. %Y} hotový")
    return pd.concat(results)


def _day_word(count):
    """Vybere správný tvar slova: 1 den, 3 dny, 7 dní."""
    if count == 1:
        return "den"
    return "dny" if count < 5 else "dní"


def complete_days(predictions, first_hour=config.FIRST_HOUR, closing_hour=config.LAST_HOUR + 1):
    """Sečte hodiny do dní. Dny, kdy v otevírací době chybí měření, vynechá."""
    hours = predictions[
        (predictions.index.hour >= first_hour) & (predictions.index.hour < closing_hour)
    ]
    by_day = hours.groupby(hours.index.normalize())
    return by_day.sum()[by_day.size() == closing_hour - first_hour]


def accuracy_table(predictions):
    """Porovná modely: chyba za hodinu, chyba za den a systematické vychýlení."""
    hourly_error = predictions.drop(columns=ACTUAL).sub(predictions[ACTUAL], axis=0)
    days = complete_days(predictions)
    daily_error = days.drop(columns=ACTUAL).sub(days[ACTUAL], axis=0)
    return pd.DataFrame(
        {
            "chyba za hodinu (MAE)": hourly_error.abs().mean().round(0),
            "chyba za den v %": (
                100 * daily_error.abs().mean() / days[ACTUAL].mean()
            ).round(1),
            "vychýlení za hodinu": hourly_error.mean().round(0),
        }
    )


def error_ratios(predictions, first_hour, closing_hour):
    """Pro každý testovaný den vrátí poměr skutečnost / předpověď.

    Hodnota 0.8 znamená, že přišlo o 20 % méně lidí, než jsme čekali. Z těchto
    poměrů skládáme scénáře: nejsou vymyšlené, takhle se model opravdu pletl.
    """
    days = complete_days(predictions, first_hour, closing_hour)
    return (days[ACTUAL] / days[APP_MODEL]).to_numpy()


def best_fixed_hours(table, business, before=config.BACKTEST_START):
    """Najde nejlepší stálou otevírací dobu podle průměrného dne před testem.

    Je to férový soupeř aplikace: takhle by se rozhodl zkušený prodejce,
    který zná svoje město, ale nesleduje předpověď.
    """
    past = table[table.index < before]
    average_day = past.groupby("hour")["pedestrians"].mean()
    first, closing, _ = economics.best_opening_hours(average_day, business)
    return first, closing


def compare_strategies(predictions, business, fixed_hours):
    """Spočítá, kolik by stánek vydělal podle různých pravidel.

    Všechna pravidla hodnotíme na stejných dnech a podle skutečných průchodů.
    fixed_hours je výstup best_fixed_hours.
    """
    days = complete_days(predictions).index
    usable = predictions[predictions.index.normalize().isin(days)]
    fixed_name = f"vždy {fixed_hours[0]}–{fixed_hours[1]}"

    rows = []
    for _, day in usable.groupby(usable.index.normalize()):
        day = day.set_index(day.index.hour)
        actual = day[ACTUAL]
        rows.append(
            {
                "vždy 9–18": _profit_in_window(actual, 9, 18, business),
                fixed_name: _profit_in_window(actual, *fixed_hours, business),
                "podle aplikace": _profit_when_advised(day[APP_MODEL], actual, business),
                "dokonalá předpověď": _profit_when_advised(actual, actual, business),
            }
        )

    profits = pd.DataFrame(rows, index=days)
    return pd.DataFrame(
        {
            "zisk celkem (Kč)": profits.sum().round(0),
            "zisk na den (Kč)": profits.mean().round(0),
            "otevřených dní": (profits != 0).sum(),
            "ztrátových dní": (profits < 0).sum(),
        }
    )


def _profit_when_advised(expected_by_hour, actual_by_hour, business):
    """Otevírací dobu vybere podle očekávání, zisk spočítá podle skutečnosti."""
    first, closing, expected_profit = economics.best_opening_hours(expected_by_hour, business)
    if expected_profit <= 0:
        return 0.0  # aplikace radí neotevírat
    return _profit_in_window(actual_by_hour, first, closing, business)


def _profit_in_window(actual_by_hour, first, closing, business):
    """Skutečný zisk, kdyby měl stánek otevřeno od first do closing."""
    pedestrians = actual_by_hour.loc[first : closing - 1].sum()
    return float(economics.daily_profit(pedestrians, closing - first, business))


def load_backtest(file=config.BACKTEST_FILE):
    """Načte uložený výsledek testu, aby aplikace nemusela minutu počítat."""
    if not file.exists():
        raise DataError(f"Chybí {file.name}. Vytvoří ho příkaz: python main.py")
    return pd.read_csv(file, parse_dates=["time"], index_col="time")
