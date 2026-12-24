"""Plán jednoho dne: spojí předpověď, ekonomiku a nejistotu do jedné rady."""

from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd

from market_plan import backtest, economics
from market_plan.features import hours_of_day, make_features


@dataclass
class DayPlan:
    """Všechno, co aplikace o jednom dni ukazuje."""

    day: date
    pedestrians_by_hour: pd.Series   # očekávané průchody, index je hodina
    first_hour: int                  # doporučené otevření
    closing_hour: int                # doporučené zavření
    expected_profit: float
    scenarios: dict                  # název scénáře -> zisk v Kč
    loss_probability: float          # 0 až 1

    @property
    def should_open(self):
        """Otevřít se vyplatí, jen když čekáme kladný zisk."""
        return self.expected_profit > 0

    @property
    def open_hours(self):
        """Délka doporučené otevírací doby v hodinách."""
        return self.closing_hour - self.first_hour

    @property
    def pedestrians(self):
        """Očekávané průchody během doporučené otevírací doby."""
        return self.pedestrians_by_hour.loc[self.first_hour : self.closing_hour - 1].sum()


def plan_day(day, weather, model, business, tested_predictions, min_hours=3):
    """Vytvoří plán pro jeden den.

    1. Předpoví průchody po hodinách.
    2. Najde otevírací dobu s nejvyšším očekávaným ziskem.
    3. Podle toho, jak se model pletl v minulosti, dopočítá scénáře a riziko.
    """
    times = hours_of_day(day)
    predicted = pd.Series(model.predict(make_features(times, weather)), index=times.hour)
    first, closing, profit = economics.best_opening_hours(predicted, business, min_hours)

    expected = predicted.loc[first : closing - 1].sum()
    ratios = backtest.error_ratios(tested_predictions, first, closing)
    possible_profits = economics.daily_profit(expected * ratios, closing - first, business)

    return DayPlan(
        day=day,
        pedestrians_by_hour=predicted,
        first_hour=first,
        closing_hour=closing,
        expected_profit=profit,
        scenarios={
            "špatný den": float(np.quantile(possible_profits, 0.10)),
            "běžný den": float(np.quantile(possible_profits, 0.50)),
            "dobrý den": float(np.quantile(possible_profits, 0.90)),
        },
        loss_probability=float((possible_profits < 0).mean()),
    )


def constant_weather(day, temperature, rain, wind):
    """Vytvoří počasí, které je celý den stejné. Slouží pro ruční zadání."""
    times = hours_of_day(day)
    return pd.DataFrame({"temperature": temperature, "rain": rain, "wind": wind}, index=times)


def typical_weather(day, history):
    """Vrátí průměrnou denní teplotu a vítr pro měsíc, do kterého den patří."""
    same_month = history[(history.index.month == day.month) & history.index.hour.isin(range(9, 19))]
    return same_month["temperature"].mean(), same_month["wind"].mean()
