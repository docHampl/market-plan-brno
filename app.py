"""Webová aplikace ve Streamlitu. Spuštění: streamlit run app.py

Tady je jen to, co uživatel vidí. Všechny výpočty jsou ve složce market_plan.
"""

from datetime import date, timedelta

import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

from market_plan import backtest, charts, config, economics, load_data, planner
from market_plan.features import make_training_table
from market_plan.model import make_tree_model

DAY_NAMES = ["pondělí", "úterý", "středa", "čtvrtek", "pátek", "sobota", "neděle"]


# --- Data a model -----------------------------------------------------------
# Streamlit spustí celý soubor znovu po každém kliknutí. Díky cache se data
# načtou a model naučí jen jednou.


@st.cache_resource(show_spinner="Načítám data a učím model...")
def prepare_model():
    """Načte data a naučí model na celé historii."""
    pedestrians = load_data.load_pedestrians()
    weather = load_data.load_weather()
    table = make_training_table(pedestrians, weather)
    return make_tree_model().fit(table), weather, table


@st.cache_data
def prepare_backtest():
    """Načte uložené předpovědi z testu na minulosti."""
    return backtest.load_backtest()


@st.cache_data(ttl=3600, show_spinner="Stahuji předpověď počasí...")
def get_forecast():
    """Vrátí předpověď počasí, nebo None, když není připojení."""
    try:
        return load_data.download_weather_forecast()
    except load_data.DataError:
        return None


# --- Pomocné funkce pro zobrazení -------------------------------------------


def money(value):
    """12500 zapíše jako 12 500 Kč."""
    return f"{value:,.0f} Kč".replace(",", "\u00a0").replace("-", "−")


def count(value):
    """12500 zapíše jako 12 500."""
    return f"{value:,.0f}".replace(",", "\u00a0")


def percent(value, decimals=0):
    """0.125 zapíše jako 12 % (nebo 12,5 % s jedním desetinným místem)."""
    return f"{value * 100:.{decimals}f} %".replace(".", ",")


def show_chart(figure):
    """Zobrazí graf a uvolní jeho paměť."""
    st.pyplot(figure)
    plt.close(figure)  # jinak by obrázky zůstávaly v paměti


def has_forecast(day, forecast):
    """Řekne, jestli máme předpověď počasí pro celý den."""
    if forecast is None:
        return False
    return planner.hours_of_day(day).isin(forecast.index).all()


# --- Postranní panel: zadání prodejce ---------------------------------------


def read_business():
    """Načte parametry stánku. Při nesmyslném zadání aplikaci zastaví."""
    st.sidebar.header("Tvůj stánek")
    conversion = st.sidebar.slider(
        "Kolik ze 100 průchodů nakoupí", 0.1, 5.0, config.DEFAULT_CONVERSION * 100, 0.1
    )
    price = st.sidebar.number_input("Průměrná útrata (Kč)", 1.0, value=config.DEFAULT_PRICE)
    unit_cost = st.sidebar.number_input(
        "Suroviny a obal na zákazníka (Kč)", 0.0, value=config.DEFAULT_UNIT_COST
    )
    fixed_cost = st.sidebar.number_input(
        "Náklady na den bez mezd (Kč)", 0.0, value=config.DEFAULT_FIXED_COST, step=100.0
    )
    hourly_cost = st.sidebar.number_input(
        "Mzdy za hodinu provozu (Kč)", 0.0, value=config.DEFAULT_HOURLY_COST, step=50.0
    )
    try:
        return economics.Business(conversion / 100, price, unit_cost, fixed_cost, hourly_cost)
    except ValueError as error:
        st.error(str(error))
        st.stop()


# --- Záložky ----------------------------------------------------------------


def show_day_tab(model, history, tested, forecast, business):
    """Plán jednoho dne: otevřít, kdy a s jakým rizikem."""
    day = st.date_input("Který den plánuješ?", date.today() + timedelta(days=1))

    if has_forecast(day, forecast):
        weather = forecast
        st.caption("Počasí: aktuální předpověď Open-Meteo.")
    else:
        st.caption("Pro tento den nemám předpověď počasí, zadej ji ručně.")
        usual_temperature, usual_wind = planner.typical_weather(day, history)
        left, middle, right = st.columns(3)
        temperature = left.slider("Teplota (°C)", -15, 40, round(usual_temperature))
        rain = middle.slider("Déšť (mm za hodinu)", 0.0, 5.0, 0.0, 0.1)
        wind = right.slider("Vítr (km/h)", 0, 60, round(usual_wind))
        weather = planner.constant_weather(day, temperature, rain, wind)

    plan = planner.plan_day(day, weather, model, business, tested)

    if plan.should_open:
        st.success(f"### Otevři {plan.first_hour}:00–{plan.closing_hour}:00")
    else:
        st.error("### Neotvírej. Ani nejlepší otevírací doba nepokryje náklady.")

    first, second, third, fourth = st.columns(4)
    first.metric("Očekávaný zisk", money(plan.expected_profit))
    second.metric("Riziko ztráty", percent(plan.loss_probability))
    third.metric("Průchody", count(plan.pedestrians))
    fourth.metric("Zákazníků na nulu", economics.break_even_customers(plan.open_hours, business))

    show_chart(charts.hourly_plan_chart(plan, business))

    st.subheader("Co když to vyjde jinak?")
    for column, (name, profit) in zip(st.columns(3), plan.scenarios.items()):
        column.metric(name.capitalize(), money(profit))
    st.caption(
        "Scénáře vycházejí z toho, jak se model spletl v testu na minulosti. Hůř než "
        "špatný den dopadl jeden den z deseti, líp než dobrý také jeden z deseti."
    )


def show_week_tab(model, tested, forecast, business):
    """Přehled nejbližších dní, pro které existuje předpověď počasí."""
    if forecast is None:
        st.warning("Předpověď počasí se nepodařilo stáhnout. Zkontroluj připojení k internetu.")
        return

    rows = []
    for offset in range(7):
        day = date.today() + timedelta(days=offset)
        if not has_forecast(day, forecast):
            continue
        plan = planner.plan_day(day, forecast, model, business, tested)
        advice = f"{plan.first_hour}:00–{plan.closing_hour}:00" if plan.should_open else "neotvírat"
        rows.append(
            {
                "Den": f"{DAY_NAMES[day.weekday()]} {day.day}. {day.month}.",
                "Rada": advice,
                "Průchody": count(plan.pedestrians),
                "Očekávaný zisk": money(plan.expected_profit),
                "Riziko ztráty": percent(plan.loss_probability),
            }
        )
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.caption("U dní s radou „neotvírat“ je uvedený výsledek nejméně špatné otevírací doby.")


def show_conversion_tab(table, business):
    """Konverze je nejslabší odhad v celém výpočtu. Tady jde prověřit a změřit."""
    st.subheader("Jak moc záleží na konverzi?")
    left, right = st.columns(2)
    pedestrians = left.number_input("Průchodů za otevírací dobu", 1, value=20000, step=500)
    hours = right.number_input("Hodin otevřeno", 1, 16, 9)
    show_chart(charts.conversion_chart(pedestrians, hours, business))

    st.subheader("Změř si vlastní konverzi")
    st.write("Zadej den, kdy jsi prodával, a kolik zákazníků přišlo.")
    first_day, last_day = table.index.min().date(), table.index.max().date()
    day = st.date_input("Den prodeje", last_day - timedelta(days=1), first_day, last_day)
    first, closing = st.slider(
        "Měl jsi otevřeno", config.FIRST_HOUR, config.LAST_HOUR + 1, (9, 18)
    )
    customers = st.number_input("Počet zákazníků", 0, value=150)

    start = pd.Timestamp(day)
    opened = table["pedestrians"].loc[
        start + pd.Timedelta(hours=first) : start + pd.Timedelta(hours=closing - 1)
    ]
    if closing <= first or len(opened) < closing - first:
        st.warning("Pro tyto hodiny chybí měření. Zkus jiný den nebo jiné hodiny.")
        return
    try:
        share, low, high = economics.estimate_conversion(customers, opened.sum())
    except ValueError as error:
        st.error(str(error))
        return
    st.metric(f"Konverze z {count(opened.sum())} průchodů", percent(share, 2))
    st.caption(
        f"S 95% spolehlivostí je mezi {percent(low, 2)} a {percent(high, 2)}. "
        "Platí to pro tento jeden den. Změř jich víc, než podle toho nastavíš posuvník."
    )


def show_trust_tab(tested, table, business):
    """Jak dobrý model je a kdy se spletl. Všechno na dnech, které neviděl."""
    st.subheader("Vyplatí se aplikaci poslouchat?")
    strategies = backtest.compare_strategies(
        tested, business, backtest.best_fixed_hours(table, business)
    )
    show_chart(
        charts.comparison_chart(strategies["zisk na den (Kč)"], "podle aplikace", "Kč na den")
    )
    st.dataframe(strategies, width="stretch")

    st.subheader("Přesnost modelů")
    st.dataframe(backtest.accuracy_table(tested), width="stretch")

    st.subheader("Podívej se na konkrétní den")
    days = backtest.complete_days(tested)
    chosen = st.selectbox(
        "Den z testu", days.index[::-1], format_func=lambda day: f"{day:%d. %m. %Y}"
    )
    hours = tested[tested.index.normalize() == chosen]
    hours = hours.set_index(hours.index.hour)
    show_chart(charts.tested_day_chart(hours[backtest.ACTUAL], hours[backtest.APP_MODEL]))

    st.subheader("Kdy se model spletl nejvíc")
    misses = days[[backtest.ACTUAL, backtest.APP_MODEL]].round(0)
    misses["rozdíl"] = misses[backtest.ACTUAL] - misses[backtest.APP_MODEL]
    biggest = misses.sort_values("rozdíl", key=abs, ascending=False).head(10)
    biggest.index = biggest.index.strftime("%d. %m. %Y")
    st.dataframe(biggest, width="stretch")
    st.caption("Velký kladný rozdíl bývá stopa akce ve městě, o které model neví.")


# --- Sestavení stránky ------------------------------------------------------


def main():
    """Připraví data a poskládá stránku ze záložek."""
    st.set_page_config(page_title="market-plan-brno", page_icon="🧭")
    st.title("Vyplatí se dnes otevřít stánek?")
    st.write(f"Měřené místo: {config.LOCATION_NAME}, Brno")

    try:
        model, history, table = prepare_model()
        tested = prepare_backtest()
    except load_data.DataError as error:
        st.error(str(error))
        st.stop()

    business = read_business()
    st.sidebar.caption(
        f"Poslední měření chodců: {table.index.max():%d. %m. %Y}. "
        "Novější stáhneš příkazem python main.py --download"
    )
    forecast = get_forecast()

    day_tab, week_tab, conversion_tab, trust_tab = st.tabs(
        ["Plán dne", "Týden dopředu", "Konverze", "Jak moc tomu věřit"]
    )
    with day_tab:
        show_day_tab(model, history, tested, forecast, business)
    with week_tab:
        show_week_tab(model, tested, forecast, business)
    with conversion_tab:
        show_conversion_tab(table, business)
    with trust_tab:
        show_trust_tab(tested, table, business)


main()
