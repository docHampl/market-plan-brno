"""Načítání dat, kalendář a chování modelu."""

from datetime import date

import numpy as np
import pandas as pd
import pytest

from market_plan import backtest, load_data, planner
from market_plan.economics import Business
from market_plan.features import (
    advent_start,
    is_advent,
    make_calendar_features,
    make_training_table,
)
from market_plan.model import HistoricalAverage, make_tree_model


def write_measurements(folder, text):
    header = "lokalita,sensor,typ,cas,rada,pocet\n"
    (folder / "namesti_svobody_2026.csv").write_text(header + text, encoding="utf-8")


def test_loading_keeps_only_valid_pedestrians(tmp_path):
    write_measurements(
        tmp_path,
        "namesti_svobody,1852,pohyb,2026-01-01 10:00,chodci,120\n"
        "namesti_svobody,1852,pohyb,2026-01-01 10:00,osobní vozidla,7\n"
        "namesti_svobody,1852,pohyb,2026-01-01 11:00,chodci,nesmysl\n"
        "namesti_svobody,1852,pohyb,2026-01-01 13:00,chodci,90\n",
    )
    pedestrians = load_data.load_pedestrians(tmp_path)
    assert pedestrians.tolist() == [120, 90]
    # Chybějící dvanáctá hodina se nesmí změnit na nulu.
    assert pd.Timestamp("2026-01-01 12:00") not in pedestrians.index


def test_official_file_wins_over_dashboard(tmp_path):
    write_measurements(tmp_path, "namesti_svobody,1852,pohyb,2026-01-01 10:00,chodci,120\n")
    (tmp_path / "namesti_svobody_2026_dashboard.csv").write_text(
        "cas,rada,pocet\n2026-01-01 10:00,chodci,999\n2026-01-01 11:00,chodci,130\n"
    )
    assert load_data.load_pedestrians(tmp_path).tolist() == [120, 130]


def test_missing_files_give_clear_message(tmp_path):
    with pytest.raises(load_data.DataError, match="README"):
        load_data.load_pedestrians(tmp_path)


def test_wrong_columns_give_clear_message(tmp_path):
    (tmp_path / "namesti_svobody_2026.csv").write_text("a,b\n1,2\n")
    with pytest.raises(load_data.DataError, match="chybí sloupce"):
        load_data.load_pedestrians(tmp_path)


def test_no_internet_gives_clear_message(monkeypatch):
    def broken_connection(*args, **kwargs):
        raise load_data.requests.ConnectionError("bez připojení")

    monkeypatch.setattr(load_data.requests, "get", broken_connection)
    with pytest.raises(load_data.DataError, match="nepodařilo"):
        load_data.download_weather_forecast()


def test_advent():
    assert advent_start(2024) == date(2024, 12, 1)
    assert advent_start(2025) == date(2025, 11, 30)
    assert advent_start(2026) == date(2026, 11, 29)
    assert is_advent(date(2025, 12, 23))
    assert not is_advent(date(2025, 12, 24))


def test_czech_holiday_is_marked():
    times = pd.to_datetime(["2025-11-17 10:00", "2025-11-18 10:00"])
    assert make_calendar_features(times)["is_holiday"].tolist() == [1, 0]


@pytest.fixture
def artificial_table():
    """Umělé město: poslední čtyři týdny chodí dvakrát víc lidí než předtím."""
    hours = pd.date_range("2025-01-01", "2025-06-30 23:00", freq="h")
    pedestrians = pd.Series(1000.0, index=hours)
    pedestrians[hours >= "2025-06-03"] = 2000.0
    weather = pd.DataFrame({"temperature": 10.0, "rain": 0.0, "wind": 5.0}, index=hours)
    return make_training_table(pedestrians, weather)


def test_forecaster_adapts_to_new_level(artificial_table):
    model = make_tree_model().fit(artificial_table)
    assert model.level_ == pytest.approx(2.0, rel=0.02)
    assert model.predict(artificial_table.tail(5)) == pytest.approx(np.full(5, 2000), rel=0.02)


def test_average_uses_weekday_and_hour(artificial_table):
    model = HistoricalAverage().fit(artificial_table)
    assert not np.isnan(model.predict(artificial_table)).any()


def test_backtest_never_sees_the_future(artificial_table, monkeypatch):
    """Model se nesmí učit na dnech, které by tehdy ještě nebyly známé."""
    seen = []

    class Spy(HistoricalAverage):
        def fit(self, table):
            seen.append(table.index.max())
            return super().fit(table)

    monkeypatch.setattr(backtest, "HistoricalAverage", Spy)
    predictions = backtest.run_backtest(
        artificial_table, {}, start="2025-06-02", report=lambda text: None
    )
    week_starts = pd.date_range("2025-06-02", periods=len(seen), freq="7D")
    assert all(last < week - pd.Timedelta(days=14) for last, week in zip(seen, week_starts))
    assert predictions.index.min() >= pd.Timestamp("2025-06-02")


def test_plan_combines_everything(artificial_table):
    model = make_tree_model().fit(artificial_table)
    tested = pd.DataFrame(
        {
            backtest.ACTUAL: artificial_table["pedestrians"] * 0.9,
            backtest.APP_MODEL: artificial_table["pedestrians"],
        }
    )
    day = date(2025, 7, 2)
    weather = planner.constant_weather(day, temperature=10, rain=0, wind=5)
    stall = Business(0.01, 85, 30, 3500, 500)
    plan = planner.plan_day(day, weather, model, stall, tested)

    # Každá hodina má 2000 průchodů, takže se vyplatí celý den 6–22.
    assert plan.should_open
    assert (plan.first_hour, plan.closing_hour) == (6, 22)
    # Model v testu přestřeloval o 10 %, scénáře proto musí být opatrnější.
    assert plan.scenarios["běžný den"] < plan.expected_profit
    assert plan.loss_probability == 0
