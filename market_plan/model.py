"""Předpověď průchodů: tři modely se stejným ovládáním.

Každý model umí dvě věci: fit (nauč se z historie) a predict (předpověz).
Díky tomu je jde v testu na minulosti poměřit za stejných podmínek.
"""

import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from market_plan import config
from market_plan.features import CALENDAR_COLUMNS, FEATURE_COLUMNS


class HistoricalAverage:
    """Nejjednodušší soupeř: průměr pro stejný den v týdnu a stejnou hodinu.

    Kdyby ho složitější model neporazil, nemělo by smysl ho používat.
    """

    def fit(self, table):
        """Spočítá průměr pro každou kombinaci dne v týdnu a hodiny."""
        self.averages_ = table.groupby(["weekday", "hour"])["pedestrians"].mean()
        return self

    def predict(self, features):
        """Pro každou hodinu vrátí odpovídající průměr z historie."""
        keys = list(zip(features["weekday"], features["hour"]))
        return self.averages_.reindex(keys).to_numpy()


class CalibratedForecaster:
    """Model ze scikit-learn doplněný o opravu na aktuální úroveň.

    Učení má dva kroky:
      1. Model se naučí, jak návštěvnost závisí na čase a počasí. Posledních
         28 dní přitom nevidí.
      2. Na těchto 28 dnech porovnáme skutečnost s předpovědí. Když chodí
         o 20 % víc lidí, než model čeká, level_ je 1.2 a každou další
         předpověď tímto číslem vynásobíme.
    """

    def __init__(self, estimator, columns=FEATURE_COLUMNS):
        """estimator je model ze scikit-learn, columns proměnné, které dostane."""
        self.estimator = estimator
        self.columns = list(columns)

    def fit(self, table):
        """Naučí model na starších dnech a z posledních 28 určí level_."""
        days = table.index.normalize().unique()
        if len(days) <= config.CALIBRATION_DAYS:
            raise ValueError("Na naučení modelu je potřeba víc než 28 dní měření.")
        first_calibration_day = days[-config.CALIBRATION_DAYS]

        older = table[table.index < first_calibration_day]
        recent = table[table.index >= first_calibration_day]

        self.estimator.fit(older[self.columns], older["pedestrians"])
        expected = self._raw_prediction(recent).sum()
        self.level_ = recent["pedestrians"].sum() / expected
        return self

    def predict(self, features):
        """Vrátí předpověď posunutou na aktuální úroveň."""
        return self._raw_prediction(features) * self.level_

    def _raw_prediction(self, features):
        """Předpověď před posunem. Záporný počet lidí změní na nulu."""
        return np.clip(self.estimator.predict(features[self.columns]), 0, None)


def make_linear_model():
    """Lineární regrese. Každá hodina a každý den v týdnu má vlastní koeficient."""
    categories = ["hour", "weekday"]
    numbers = [column for column in FEATURE_COLUMNS if column not in categories]
    preparation = ColumnTransformer(
        [
            ("categories", OneHotEncoder(handle_unknown="ignore"), categories),
            ("numbers", StandardScaler(), numbers),
        ]
    )
    # Ridge je lineární regrese s jemnou brzdou proti přehnaným koeficientům.
    return CalibratedForecaster(Pipeline([("prepare", preparation), ("model", Ridge())]))


def make_tree_model(use_weather=True):
    """Rozhodovací stromy, kde každý další opravuje chyby těch předchozích.

    Na rozdíl od lineární regrese sám pozná, že déšť vadí jinak v sobotu
    odpoledne než v úterý ráno. Učíme ho zmenšovat absolutní chybu (MAE),
    aby ho nerozhodilo pár mimořádných dní.
    """
    trees = HistGradientBoostingRegressor(
        loss="absolute_error",
        learning_rate=0.06,
        max_iter=200,
        random_state=config.RANDOM_SEED,
    )
    columns = FEATURE_COLUMNS if use_weather else CALENDAR_COLUMNS
    return CalibratedForecaster(trees, columns)
