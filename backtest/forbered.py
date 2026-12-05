"""
forbered.py – laster kurser fra kurs-data og regner alle indikatorer per ticker én gang.

Alt regnes "as-of" dagens close (ingen framtidsdata). Snittvolum bruker shift(1)
slik som i appen. RS-rating regnes tverrsnittlig per dato (IBD-vekting, persentil
mot hele Oslo-universet), samme som motor/konfig.py.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import parametre as konfig


def last_priser(bors: str = "oslo", justert: bool = True) -> pd.DataFrame:
    """Kurser fra kurs-data. Utbyttejustert som standard, så avkastning inkluderer
    utbytte (samme som Minervinis-dataene backtesten først ble kjørt på)."""
    from kursdata import les_priser

    df = les_priser(bors, justert=justert)
    df = df.drop(columns=["Dividends", "Splits"])
    df = df.dropna(subset=["Close", "High", "Low", "Open"])
    df = df[(df["Close"] > 0) & (df["High"] >= df["Low"])]
    df = df.sort_values(["Ticker", "Date"]).drop_duplicates(["Ticker", "Date"])
    return df.reset_index(drop=True)


def _rs_rating(df: pd.DataFrame) -> pd.Series:
    """IBD-RS (1–99) per (dato, ticker) – vektet 3/6/9/12 mnd-avkastning, persentil per dato."""
    g = df.groupby("Ticker")["Close"]
    score = 0.0
    for p, w in zip(konfig.RS_PERIODER, konfig.RS_VEKTER):
        score = score + w * (df["Close"] / g.shift(p) - 1)
    score = pd.Series(score, index=df.index)
    rank = score.groupby(df["Date"]).rank(pct=True)
    return (rank * 98 + 1).where(score.notna())


def forbered(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Returnerer {ticker: DataFrame med OHLCV + indikatorer}."""
    df = df.copy()
    df["RS"] = _rs_rating(df)
    ut: dict[str, pd.DataFrame] = {}
    for t, d in df.groupby("Ticker", sort=True):
        d = d.set_index("Date").drop(columns="Ticker")
        if len(d) < 260:
            continue
        c, v = d["Close"], d["Volume"]
        for p in (10, 20, 50, 150, 200):
            d[f"SMA{p}"] = c.rolling(p).mean()
        d["EMA10"] = c.ewm(span=10, adjust=False).mean()
        d["EMA21"] = c.ewm(span=21, adjust=False).mean()
        d["Hi52"] = d["High"].rolling(konfig.VINDU_52U, min_periods=200).max()
        d["Lo52"] = d["Low"].rolling(konfig.VINDU_52U, min_periods=200).min()
        d["Vsnitt50"] = v.rolling(50, min_periods=10).mean().shift(1)
        d["Omsetning20"] = (c * v).rolling(konfig.OMSETNING_VINDU).mean()
        # Minervini trend template (7 kriterier, standard-preset 30 % / 25 %)
        s50, s150, s200 = d["SMA50"], d["SMA150"], d["SMA200"]
        k = np.vstack([
            ((c > s150) & (c > s200)).to_numpy(),
            (s150 > s200).to_numpy(),
            (s200 > s200.shift(konfig.SMA200_STIGNING_DAGER)).to_numpy(),
            ((s50 > s150) & (s150 > s200)).to_numpy(),
            (c > s50).to_numpy(),
            (c >= d["Lo52"] * 1.30).to_numpy(),
            (c >= d["Hi52"] * 0.75).to_numpy(),
        ])
        d["TT"] = k.sum(axis=0)
        ut[t] = d
    return ut
