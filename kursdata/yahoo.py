"""yahoo.py – henting av daglige kurser fra Yahoo Finance (yfinance).

Vi henter UJUSTERTE priser (auto_adjust=False). Yahoo sin "Close" er da kun
justert for splitter, ikke for utbytte – det samme som TradingView viser som
standard. Utbytte lagres i egen kolonne, så utbyttejustert serie kan regnes ut
ved lesing (lager.les_priser(justert=True)). Fordelen er at gammel historikk
ikke endrer seg hver gang et selskap betaler utbytte, så de månedlige filene
forblir stabile og git-historikken liten.
"""
from __future__ import annotations

import time

import numpy as np
import pandas as pd

KOLONNER = ["Date", "Ticker", "Open", "High", "Low", "Close", "Volume", "Dividends", "Splits"]


def tom() -> pd.DataFrame:
    return pd.DataFrame({k: pd.Series(dtype="float64") for k in KOLONNER}).astype(
        {"Date": "datetime64[ns]", "Ticker": "object"})


def til_langt_format(raa: pd.DataFrame, tickere: list[str]) -> pd.DataFrame:
    """yfinance gir bredt format (ticker, felt) – vi vil ha én rad per dato+ticker."""
    if raa is None or len(raa) == 0:
        return tom()
    rammer = []
    if isinstance(raa.columns, pd.MultiIndex):
        tilgj = set(raa.columns.get_level_values(0))
        for t in tickere:
            if t in tilgj:
                d = raa[t].copy()
                d["Ticker"] = t
                rammer.append(d)
    else:
        d = raa.copy()
        d["Ticker"] = tickere[0]
        rammer.append(d)
    if not rammer:
        return tom()
    ut = pd.concat(rammer)
    ut.index.name = "Date"
    ut = ut.reset_index().rename(columns={"Stock Splits": "Splits", "Datetime": "Date"})
    for k in KOLONNER:
        if k not in ut.columns:
            ut[k] = np.nan
    dato = pd.to_datetime(ut["Date"])
    if dato.dt.tz is not None:
        dato = dato.dt.tz_convert("Europe/Oslo").dt.tz_localize(None)
    ut["Date"] = dato.dt.normalize()
    return ut[KOLONNER]


def _last_ned(tickere: list[str], periode: str) -> pd.DataFrame:
    import yfinance as yf

    for forsok in range(4):
        try:
            raa = yf.download(tickers=tickere, period=periode, interval="1d",
                              auto_adjust=False, actions=True, group_by="ticker",
                              threads=True, progress=False)
            return til_langt_format(raa, tickere)
        except Exception as feil:  # noqa: BLE001
            vent = 5 * (forsok + 1)
            print(f"   Yahoo feilet ({feil}), prøver igjen om {vent}s")
            time.sleep(vent)
    print("   Ga opp bunten etter 4 forsøk")
    return tom()


def hent(tickere: list[str], periode: str, bunt: int = 40) -> pd.DataFrame:
    """Henter mange tickere i bunter (skåner Yahoo og gir færre timeouts)."""
    deler = []
    for i in range(0, len(tickere), bunt):
        del_ = tickere[i:i + bunt]
        print(f"   {periode}: {i + 1}-{i + len(del_)} av {len(tickere)}")
        d = _last_ned(del_, periode)
        if not d.empty:
            deler.append(d)
        time.sleep(1)
    if not deler:
        return tom()
    return pd.concat(deler, ignore_index=True)
