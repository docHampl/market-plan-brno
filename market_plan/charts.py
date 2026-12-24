"""Grafy. Každá funkce dostane hotová čísla a vrátí obrázek matplotlib."""

import matplotlib.pyplot as plt
import numpy as np

from market_plan import economics

BLUE = "#1f5fa8"      # otevřeno, předpověď, aplikace
ORANGE = "#d9782d"    # skutečnost, důležitá hranice
GREY = "#c9ced6"      # zavřeno, ostatní modely
INK = "#1b2430"
MUTED = "#5f6b7a"


def _new_chart(height=4.0):
    """Založí graf ve společném stylu: bez rámečku a s jemnou mřížkou."""
    figure, axis = plt.subplots(figsize=(9, height), layout="constrained")
    axis.spines[["top", "right", "left"]].set_visible(False)
    axis.spines["bottom"].set_color(GREY)
    axis.tick_params(colors=MUTED, length=0)
    axis.set_axisbelow(True)
    return figure, axis


def _czech_number(value):
    """Zapíše číslo s mezerou mezi tisíci: 12 500."""
    return f"{value:,.0f}".replace(",", "\u00a0")


def hourly_plan_chart(plan, business):
    """Průchody po hodinách. Modré hodiny má být otevřeno, šedé zavřeno."""
    figure, axis = _new_chart()
    hours = plan.pedestrians_by_hour.index
    is_open = (hours >= plan.first_hour) & (hours < plan.closing_hour) & plan.should_open
    axis.bar(hours, plan.pedestrians_by_hour, width=0.82, color=np.where(is_open, BLUE, GREY))

    # Kolik lidí musí za hodinu projít, aby se zaplatila mzda za tu hodinu.
    needed = business.hourly_cost / (business.conversion * business.margin)
    axis.axhline(
        needed, color=ORANGE, linewidth=2, linestyle="--",
        label=f"hodina se zaplatí od {_czech_number(needed)} průchodů",
    )
    axis.legend(frameon=False, loc="lower left", bbox_to_anchor=(0, 1), labelcolor=INK)
    axis.set_xticks(hours, [f"{hour}:00" for hour in hours], fontsize=9)
    axis.yaxis.set_major_formatter(lambda value, _: _czech_number(value))
    axis.grid(axis="y", color="#e8ebef")
    axis.set_ylabel("očekávané průchody za hodinu", color=MUTED)
    return figure


def conversion_chart(pedestrians, hours, business):
    """Zisk podle toho, jaká část kolemjdoucích nakoupí."""
    figure, axis = _new_chart()
    highest = max(0.02, business.conversion * 1.5)
    conversions = np.linspace(0.001, highest, 100)
    costs = business.fixed_cost + hours * business.hourly_cost
    profits = pedestrians * conversions * business.margin - costs
    axis.plot(conversions * 100, profits, color=BLUE, linewidth=2)
    axis.axhline(0, color=INK, linewidth=1)

    current = float(economics.daily_profit(pedestrians, hours, business))
    axis.scatter([business.conversion * 100], [current], color=BLUE, s=70, zorder=3)
    axis.annotate(
        f"tvoje zadání: {_czech_number(current)} Kč",
        (business.conversion * 100, current), xytext=(-10, 10),
        textcoords="offset points", ha="right", color=INK, fontsize=10,
    )

    needed = economics.break_even_conversion(pedestrians, hours, business) * 100
    if needed <= highest * 100:
        axis.scatter([needed], [0], color=ORANGE, s=70, zorder=3)
        axis.annotate(
            f"nula při {needed:.2f} %".replace(".", ","),
            (needed, 0), xytext=(10, -18), textcoords="offset points",
            color=INK, fontsize=10,
        )
    axis.xaxis.set_major_formatter(lambda value, _: f"{value:.2f} %".replace(".", ","))
    axis.set_xlabel("kolik procent kolemjdoucích nakoupí", color=MUTED)
    axis.set_ylabel("zisk za den (Kč)", color=MUTED)
    axis.yaxis.set_major_formatter(lambda value, _: _czech_number(value))
    axis.grid(axis="y", color="#e8ebef")
    return figure


def tested_day_chart(actual, predicted):
    """Jeden den z testu: co model čekal a co se opravdu stalo."""
    figure, axis = _new_chart()
    axis.plot(actual.index, actual, color=ORANGE, linewidth=2, marker="o", label="skutečnost")
    axis.plot(predicted.index, predicted, color=BLUE, linewidth=2, marker="o", label="předpověď")
    axis.set_xticks(actual.index, [f"{hour}:00" for hour in actual.index], fontsize=9)
    axis.set_ylim(bottom=0)
    axis.yaxis.set_major_formatter(lambda value, _: _czech_number(value))
    axis.grid(axis="y", color="#e8ebef")
    axis.set_ylabel("průchody za hodinu", color=MUTED)
    axis.legend(frameon=False, loc="upper left")
    return figure


def comparison_chart(values, highlighted, unit):
    """Vodorovné sloupce pro porovnání pojmenovaných čísel (modely, pravidla)."""
    figure, axis = _new_chart(height=0.55 * len(values) + 0.6)
    colors = [BLUE if name == highlighted else GREY for name in values.index]
    axis.barh(values.index, values, color=colors, height=0.68)
    axis.invert_yaxis()
    axis.bar_label(
        axis.containers[0],
        labels=[f"{_label(value)} {unit}" for value in values],
        padding=6, color=INK, fontsize=11,
    )
    axis.set_xticks([])
    axis.spines["bottom"].set_visible(False)
    axis.tick_params(axis="y", labelsize=11, labelcolor=INK)
    axis.margins(x=0.18)
    return figure


def _label(value):
    """Malá čísla s desetinnou čárkou, velká s mezerou mezi tisíci."""
    return _czech_number(value) if abs(value) >= 100 else f"{value:.1f}".replace(".", ",")
