"""Výpočty zisku ověřené na číslech, která jde spočítat ručně."""

import pandas as pd
import pytest

from market_plan import economics
from market_plan.economics import Business

# Z jednoho zákazníka zbude 85 - 30 = 55 Kč.
STALL = Business(conversion=0.01, price=85, unit_cost=30, fixed_cost=3500, hourly_cost=500)


def test_daily_profit():
    # 20 000 průchodů = 200 zákazníků = 11 000 Kč. Náklady 3500 + 9 * 500 = 8000.
    assert economics.daily_profit(20_000, 9, STALL) == pytest.approx(3000)


def test_break_even_customers_is_rounded_up():
    # 8000 / 55 = 145,45. Se 145 zákazníky je den ještě ztrátový.
    assert economics.break_even_customers(9, STALL) == 146


def test_break_even_conversion_gives_zero_profit():
    needed = economics.break_even_conversion(20_000, 9, STALL)
    exact = Business(needed, 85, 30, 3500, 500)
    assert economics.daily_profit(20_000, 9, exact) == pytest.approx(0)


def test_best_hours_leave_out_weak_morning_and_evening():
    # Hodina se zaplatí od 500 / 0,55 = 909 průchodů.
    pedestrians = pd.Series([100, 3000, 4000, 3000, 100], index=[8, 9, 10, 11, 12])
    first, closing, profit = economics.best_opening_hours(pedestrians, STALL)
    assert (first, closing) == (9, 12)
    assert profit == pytest.approx(10_000 * 0.55 - 3500 - 3 * 500)


def test_empty_street_means_loss():
    pedestrians = pd.Series([0.0] * 5, index=range(8, 13))
    assert economics.best_opening_hours(pedestrians, STALL)[2] < 0


def test_estimated_conversion_lies_inside_interval():
    share, low, high = economics.estimate_conversion(150, 15_000)
    assert share == pytest.approx(0.01)
    assert low < share < high


@pytest.mark.parametrize(
    "values",
    [
        (0, 85, 30, 3500, 500),      # nikdo nenakoupí
        (1.5, 85, 30, 3500, 500),    # konverze přes 100 %
        (0.01, 30, 30, 3500, 500),   # na zákazníkovi se nevydělá
        (0.01, 85, 30, -1, 500),     # záporné náklady
    ],
)
def test_nonsense_business_is_rejected(values):
    with pytest.raises(ValueError):
        Business(*values)
