"""lager.py – lesing og skriving av kursdata.

Data ligger som én parquet-fil per måned i data/<børs>/priser/ (f.eks. 2026-12.parquet),
i langt format: én rad per (Date, Ticker) med kolonnene
Open, High, Low, Close, Volume, Dividends, Splits.

Hvorfor måned for måned? Roboten committer data til git hver dag. Med én stor
fil ville hele fila (15+ MB) blitt lagret på nytt hver dag, og repoet ville
vokst med flere GB i året. Nå skrives normalt bare inneværende måned.

Bruk fra annen kode:
    from kursdata import les_priser
    df = les_priser("oslo")                  # som TradingView (kun splittjustert)
    df = les_priser("oslo", justert=True)    # også utbyttejustert (som Yahoo auto_adjust)
    df = les_priser("oslo", fra="2020-01-01", tickere=["EQNR.OL"])
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from . import konfig
from .yahoo import KOLONNER


def _filer(mappe: Path) -> list[Path]:
    return sorted(mappe.glob("*.parquet"))


def _mappe(bors) -> Path:
    if isinstance(bors, Path):
        return bors
    if isinstance(bors, str):
        bors = konfig.BORSER[bors]
    return bors.priser


def les_priser(bors="oslo", justert: bool = False, fra: str | None = None,
               tickere: list[str] | None = None) -> pd.DataFrame:
    """Leser kurser for én børs ("oslo", et konfig.Bors-objekt eller en mappe)."""
    filer = _filer(_mappe(bors))
    if fra:
        maaned = pd.Timestamp(fra).strftime("%Y-%m")
        filer = [f for f in filer if f.stem >= maaned]
    if not filer:
        return pd.DataFrame(columns=KOLONNER)
    filtre = [("Ticker", "in", list(tickere))] if tickere else None
    df = pd.concat([pd.read_parquet(f, filters=filtre) for f in filer], ignore_index=True)
    df["Date"] = pd.to_datetime(df["Date"])
    if fra:
        df = df[df["Date"] >= pd.Timestamp(fra)]
    df = df.sort_values(["Ticker", "Date"]).reset_index(drop=True)
    if justert:
        df = utbyttejuster(df)
    return df


def utbyttejuster(df: pd.DataFrame) -> pd.DataFrame:
    """Bakoverjusterer OHLC for utbytte (samme metode som Yahoo sin Adj Close).

    For hvert utbytte D med ex-dato t: alle priser før t ganges med
    (1 - D / Close[t-1]). Volum røres ikke.
    NB: Justeres fra første rad i df, så les gjerne hele historikken først.
    """
    df = df.sort_values(["Ticker", "Date"]).copy()
    forrige = df.groupby("Ticker")["Close"].shift(1)
    faktor = (1 - df["Dividends"].fillna(0) / forrige).where(df["Dividends"] > 0, 1.0)
    faktor = faktor.clip(lower=0.01).fillna(1.0)
    # Faktoren på ex-dato gjelder alle FORUTGÅENDE dager: kumulativt produkt bakfra
    snu = faktor[::-1].groupby(df["Ticker"][::-1]).cumprod()[::-1]
    juster = (snu / faktor)
    for k in ("Open", "High", "Low", "Close"):
        df[k] = df[k] * juster
    return df


def skriv_priser(bors, df: pd.DataFrame, maaneder: set[str] | None = None) -> list[str]:
    """Skriver data til månedsfiler. Bare måneder i `maaneder` (eller alle hvis None)
    skrives, og bare hvis innholdet faktisk er endret. Returnerer endrede måneder."""
    mappe = _mappe(bors)
    mappe.mkdir(parents=True, exist_ok=True)
    df = df[KOLONNER].copy()
    df["Date"] = pd.to_datetime(df["Date"]).astype("datetime64[ms]")
    df["Ticker"] = df["Ticker"].astype(str)
    for k in KOLONNER[2:]:
        df[k] = df[k].astype("float64")
    m = df["Date"].dt.strftime("%Y-%m")
    endret = []
    for maaned, del_ in df.groupby(m):
        if maaneder is not None and maaned not in maaneder:
            continue
        del_ = del_.sort_values(["Date", "Ticker"]).reset_index(drop=True)
        sti = mappe / f"{maaned}.parquet"
        if sti.exists():
            gammel = pd.read_parquet(sti)
            gammel["Date"] = gammel["Date"].astype("datetime64[ms]")
            if gammel.equals(del_):
                continue
        del_.to_parquet(sti, index=False, compression="zstd")
        endret.append(maaned)
    return endret
