"""market-plan-brno: pomocník pro plánování stánku v centru Brna.

Moduly jdou za sebou ve stejném pořadí, v jakém data aplikací protékají:

    config     nastavení na jednom místě (cesty, souřadnice, výchozí hodnoty)
    load_data  načtení a kontrola měření chodců a počasí
    features   příprava vysvětlujících proměnných
    model      předpověď průchodů a její nejistota
    economics  zisk, bod zvratu a nejlepší otevírací doba
    backtest   poctivý test na minulosti
    charts     grafy
"""
