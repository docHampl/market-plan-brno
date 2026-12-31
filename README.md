# market-plan-brno

Aplikace v Pythonu pro predikci pohybu chodců a optimalizaci provozu prodejních stánků v Brně
s využitím otevřených dat, předpovědi počasí a strojového učení.

**Vyplatí se dnes otevřít stánek v centru Brna? A od kolika do kolika?**

Aplikace předpoví počet lidí, kteří projdou kolem stánku na rozhraní Masarykovy ulice
a náměstí Svobody. Spojí to s cenami a náklady prodejce a poradí, kdy otevřít,
kolik to nejspíš vynese a jaké je riziko ztráty.

![Plán dne v aplikaci](docs/app.png)

## Rychlý start

Potřebuješ Python 3.11 nebo novější. Všechna data jsou součástí repozitáře, takže
aplikace funguje i bez internetu. Jen si pak počasí zadáš ručně.

```bash
git clone https://github.com/docHampl/market-plan-brno.git
cd market-plan-brno
python -m venv .venv
.venv\Scripts\activate          # Windows
source .venv/bin/activate       # macOS a Linux
pip install -r requirements.txt
streamlit run app.py
```

| Příkaz | Co udělá |
|---|---|
| `streamlit run app.py` | spustí aplikaci |
| `python main.py` | znovu otestuje modely a uloží výsledky do `outputs/` (asi 2 minuty) |
| `python main.py --download` | nejdřív stáhne nejnovější měření a počasí |
| `python -m pytest` | spustí testy |

## Co aplikace umí

- **Plán dne:** otevřít, nebo ne, nejlepší otevírací doba, očekávaný zisk a riziko ztráty.
- **Týden dopředu:** stejná rada pro nejbližších sedm dní podle předpovědi počasí.
- **Konverze:** jak zisk závisí na podílu kolemjdoucích, kteří nakoupí. Z vlastního
  prodejního dne jde konverzi i změřit.
- **Jak moc tomu věřit:** přesnost modelů, porovnání s jinými pravidly a dny, kdy se model
  spletl nejvíc.

## Jak to funguje

1. **Načtení** (`load_data.py`). Hodinové počty chodců a počasí. Chybějící hodina zůstane
   chybějící, protože výpadek senzoru neznamená prázdnou ulici.
2. **Proměnné** (`features.py`). Hodina, den v týdnu, roční období, svátek, advent,
   teplota, déšť a vítr.
3. **Předpověď** (`model.py`). Rozhodovací stromy, kde každý další opravuje chyby
   předchozích. Podle posledních 28 dní se předpověď posune na aktuální úroveň.
4. **Ekonomika** (`economics.py`). Hodina se vyplatí, když marže z ní zaplatí mzdu.
   Program vyzkouší všechny otevírací doby a vybere tu s nejvyšším ziskem.
5. **Riziko** (`planner.py`). Scénáře nejsou tipnuté. Vycházejí z toho, jak se model
   opravdu pletl na dnech, které neviděl.

## Výsledky

Test běží po týdnech od ledna 2025 do prosince 2026. Model pokaždé zná jen to, co by tehdy
bylo známé, a posledních 14 dní před předpovídaným týdnem nevidí, protože město zveřejňuje
data se zpožděním.

| Model | Chyba za hodinu (MAE) | Chyba za den |
|---|---:|---:|
| historický průměr | 466 | 22,4 % |
| lineární regrese | 429 | 17,8 % |
| stromy bez počasí | 350 | 15,5 % |
| **stromy s předpovědí počasí 1 den předem** | **307** | **11,7 %** |
| stromy s předpovědí počasí 7 dní předem | 338 | 13,6 % |

Co to znamená v korunách (636 dní, konverze 1 %, útrata 85 Kč, suroviny 30 Kč, 3 500 Kč
na den a 500 Kč na hodinu):

| Pravidlo | Zisk na den | Ztrátových dní |
|---|---:|---:|
| vždy 9–18 | 2 467 Kč | 121 |
| vždy 10–21 (nejlepší stálá doba podle roku 2024) | 3 467 Kč | 113 |
| **podle aplikace** | **3 827 Kč** | **34** |
| dokonalá předpověď | 4 035 Kč | 0 |

## Omezení

- **Konverze je odhad prodejce.** Prodejní data nemáme. Při konverzi 0,5 % se nevyplatí
  otevřít skoro nikdy, při 1,5 % skoro vždy.
- **Senzor počítá průchody, ne lidi.** Kdo jde tam a zpět, je započítaný dvakrát.
- **Konverze je v celém dni stejná.** Ve skutečnosti lidé večer kupují kávu méně, takže
  večerní hodiny může aplikace přeceňovat.
- **O akcích ve městě model neví.** Mimořádné dny neumí předpovědět dopředu.
- **Leden 2025 vyšel špatně** (nadhodnocení o 46 %). Model tehdy znal jen jeden rok dat a
  vycházel z prosincové úrovně. V lednu 2026 už byl průměrně jen 3 % nad skutečností.
- **Rozpětí scénářů je spíš úzké.** Osmdesátiprocentní rozpětí určené z roku 2025 pokrylo
  v roce 2026 jen asi 70 % dní.
- **Štědrý den model přecení.** V roce 2026 čekal přes 21 tisíc průchodů, přišlo jich
  asi 10 tisíc. Zkrácenou otevírací dobu obchodů nezná.
- **Chybí 10,7 % hodin.** Nejdelší výpadek senzoru trval 33 dní od 1. května 2025.

## Struktura

```
market-plan-brno/
├── app.py                  webová aplikace
├── main.py                 celý výpočet a test modelů
├── market_plan/
│   ├── config.py           nastavení na jednom místě
│   ├── load_data.py        načtení, kontrola a stahování dat
│   ├── features.py         vysvětlující proměnné
│   ├── model.py            předpovědní modely
│   ├── economics.py        zisk, bod zvratu, otevírací doba
│   ├── backtest.py         test na minulosti
│   ├── planner.py          plán jednoho dne
│   └── charts.py           grafy
├── data/raw/               původní data
├── data/processed/         předpovědi z testu
├── outputs/                výsledné tabulky a grafy
└── tests/                  testy
```

## Autoři

- Matěj Hampl
- Filip Jančo
- Roman Mičko
- Vojtěch Šabatka

Týmový projekt do předmětu Analýza dat a modelování v Pythonu, zimní semestr 2026/2027,
Provozně ekonomická fakulta Mendelovy univerzity v Brně.

## Zdroje dat

- Chodci: [data.Brno, Brněnské dopravní senzory](https://data.brno.cz/pages/dopravniscitace),
  senzor 1852. Soubory `namesti_svobody_2024.csv` až `2026.csv` jsou v původní podobě
  a končí 13. 12. 2026 ve 20 hodin.
- Chodci od 13. do 30. 12. 2026: [veřejný dashboard města](https://portal.visioncraft.cz/dev/apps/dashboard/8sSDMket9TzpnIxVDg/svobodak)
  pro stejný senzor, soubor `namesti_svobody_2026_dashboard.csv`. Dashboard má časy v UTC,
  proto jsou převedené na místní čas. Ze 68 hodin, které jsou v obou zdrojích, jich 67 sedí
  přesně a jedna se liší o jediný průchod. Jakmile město vydá novější balíček, dostanou
  jeho čísla přednost.
- Počasí a archiv předpovědí: [Open-Meteo](https://open-meteo.com/), licence CC BY 4.0.
