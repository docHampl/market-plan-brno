"""Celý výpočet od surových dat po výsledky. Aplikaci spouští app.py.

    python main.py              otestuje modely a uloží tabulky a grafy
    python main.py --download   nejdřív stáhne nejnovější měření a počasí
"""

import argparse
import sys

from market_plan import backtest, charts, config, load_data
from market_plan.economics import Business
from market_plan.features import make_training_table


def download_data():
    """Stáhne měření chodců a k nim počasí za stejné období."""
    print("Stahuji měření chodců z data.Brno...")
    for file in load_data.download_pedestrians():
        print(f"  {file.name}")
    pedestrians = load_data.load_pedestrians()

    print("Stahuji historii počasí z Open-Meteo...")
    weather = load_data.download_weather_history(
        pedestrians.index.min().date(), pedestrians.index.max().date()
    )
    weather.to_csv(config.WEATHER_FILE)


def print_quality(pedestrians):
    """Vypíše, jaká data máme a kolik jich chybí."""
    quality = load_data.describe_quality(pedestrians)
    print(f"Měření: {quality['first_hour']:%d. %m. %Y} až {quality['last_hour']:%d. %m. %Y}")
    print(f"Hodin s měřením: {quality['measured_hours']}, chybí {quality['missing_share']:.1%}")


def save_results(predictions, table):
    """Uloží předpovědi z testu, dvě výsledné tabulky a grafy."""
    config.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    config.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    predictions.round(1).to_csv(config.BACKTEST_FILE, index_label="time")

    accuracy = backtest.accuracy_table(predictions)
    accuracy.to_csv(config.OUTPUT_DIR / "model_accuracy.csv", index_label="model")
    charts.comparison_chart(
        accuracy["chyba za den v %"], backtest.APP_MODEL, "%"
    ).savefig(config.OUTPUT_DIR / "model_accuracy.png", dpi=150)

    business = Business(
        conversion=config.DEFAULT_CONVERSION,
        price=config.DEFAULT_PRICE,
        unit_cost=config.DEFAULT_UNIT_COST,
        fixed_cost=config.DEFAULT_FIXED_COST,
        hourly_cost=config.DEFAULT_HOURLY_COST,
    )
    fixed_hours = backtest.best_fixed_hours(table, business)
    strategies = backtest.compare_strategies(predictions, business, fixed_hours)
    strategies.to_csv(config.OUTPUT_DIR / "strategies.csv", index_label="pravidlo")
    charts.comparison_chart(
        strategies["zisk na den (Kč)"], "podle aplikace", "Kč"
    ).savefig(config.OUTPUT_DIR / "strategies.png", dpi=150)

    print("\nPřesnost modelů:\n", accuracy.to_string())
    print("\nZisk podle pravidel při výchozím nastavení:\n", strategies.to_string())


def main():
    """Přečte příkazovou řádku a provede celý výpočet."""
    parser = argparse.ArgumentParser(description="Výpočet pro market-plan-brno")
    parser.add_argument("--download", action="store_true", help="stáhnout nejnovější data")
    arguments = parser.parse_args()

    try:
        if arguments.download:
            download_data()
        pedestrians = load_data.load_pedestrians()
        print_quality(pedestrians)
        table = make_training_table(pedestrians, load_data.load_weather())
        print("Testuji modely týden po týdnu (asi dvě minuty)...")
        predictions = backtest.run_backtest(table, load_data.load_forecast_archive())
    except load_data.DataError as error:
        sys.exit(f"Chyba: {error}")

    save_results(predictions, table)
    print(f"\nHotovo. Výsledky jsou ve složce {config.OUTPUT_DIR.name}/")


if __name__ == "__main__":
    main()
