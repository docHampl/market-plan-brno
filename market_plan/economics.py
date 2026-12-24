"""Ekonomika stánku: zisk, bod zvratu a nejlepší otevírací doba.

Všechny funkce jsou obyčejné výpočty bez dat a bez modelu. Dají se proto
zkontrolovat ručně na papíře (viz tests/test_economics.py).
"""

from dataclasses import dataclass
from math import ceil, sqrt

import numpy as np


@dataclass(frozen=True)
class Business:
    """Parametry stánku, které zná jen prodejce."""

    conversion: float      # podíl průchodů, které skončí nákupem (0.01 = 1 %)
    price: float           # průměrná útrata zákazníka v Kč
    unit_cost: float       # náklady na jednoho zákazníka v Kč
    fixed_cost: float      # náklady na den, i kdyby nikdo nepřišel, v Kč
    hourly_cost: float     # mzdy za hodinu provozu v Kč

    def __post_init__(self):
        """Zastaví nesmyslné zadání dřív, než se s ním začne počítat."""
        if not 0 < self.conversion <= 1:
            raise ValueError("Konverze musí být větší než 0 a nejvýš 100 %.")
        if min(self.unit_cost, self.fixed_cost, self.hourly_cost) < 0:
            raise ValueError("Náklady nemohou být záporné.")
        if self.price <= self.unit_cost:
            raise ValueError("Cena musí být vyšší než náklady na zákazníka.")

    @property
    def margin(self):
        """Kolik Kč zbude z jednoho zákazníka na mzdy, pronájem a zisk."""
        return self.price - self.unit_cost


def daily_profit(pedestrians, hours, business):
    """Spočítá zisk za den.

    pedestrians: celkový počet průchodů za otevřené hodiny (číslo nebo pole)
    hours:       počet otevřených hodin
    """
    customers = np.asarray(pedestrians) * business.conversion
    costs = business.fixed_cost + hours * business.hourly_cost
    return customers * business.margin - costs


def break_even_customers(hours, business):
    """Nejmenší počet zákazníků, se kterým den neskončí ve ztrátě."""
    costs = business.fixed_cost + hours * business.hourly_cost
    return ceil(costs / business.margin)


def break_even_conversion(pedestrians, hours, business):
    """Jaká konverze by při daném počtu průchodů stačila na nulový zisk."""
    if pedestrians <= 0:
        return float("inf")
    costs = business.fixed_cost + hours * business.hourly_cost
    return costs / business.margin / pedestrians


def hour_contribution(pedestrians_by_hour, business):
    """Kolik každá hodina přidá k zisku po zaplacení mzdy za tu hodinu.

    Kladné číslo: vyplatí se mít v tu hodinu otevřeno. Fixní náklady tu
    nejsou, protože se platí jednou za den bez ohledu na počet hodin.
    """
    return pedestrians_by_hour * business.conversion * business.margin - business.hourly_cost


def best_opening_hours(pedestrians_by_hour, business, min_hours=3):
    """Najde souvislou otevírací dobu s nejvyšším očekávaným ziskem.

    Vyzkouší všechny začátky a konce. Možností je jen asi sto, takže není
    potřeba nic chytřejšího a výpočet zůstává čitelný.

    Vrací trojici (začátek, konec, zisk). Konec 17 znamená zavřít v 17:00.
    Zisk může být záporný. Pak je nejlepší vůbec neotevírat.
    """
    contribution = hour_contribution(pedestrians_by_hour, business)
    hours = list(pedestrians_by_hour.index)
    if len(hours) < min_hours:
        raise ValueError("Předpověď má méně hodin, než je nejkratší směna.")

    best = None
    for first in range(len(hours)):
        for last in range(first + min_hours - 1, len(hours)):
            profit = contribution.iloc[first : last + 1].sum() - business.fixed_cost
            if best is None or profit > best[2]:
                best = (hours[first], hours[last] + 1, float(profit))
    return best


def estimate_conversion(customers, pedestrians):
    """Odhadne skutečnou konverzi z jednoho odprodaného dne.

    Vrací (odhad, dolní mez, horní mez). Meze jsou 95% Wilsonův interval,
    který funguje i pro malé podíly kolem jednoho procenta.
    """
    if pedestrians <= 0 or not 0 <= customers <= pedestrians:
        raise ValueError("Zákazníků nemůže být víc než průchodů a průchody musí být kladné.")
    z = 1.96
    share = customers / pedestrians
    denominator = 1 + z**2 / pedestrians
    centre = (share + z**2 / (2 * pedestrians)) / denominator
    half_width = (
        z / denominator
        * sqrt(share * (1 - share) / pedestrians + z**2 / (4 * pedestrians**2))
    )
    return share, max(0.0, centre - half_width), centre + half_width
