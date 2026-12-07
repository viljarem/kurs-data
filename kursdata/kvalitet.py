"""kvalitet.py – datakvalitetssjekker.

Hver sjekk returnerer rensede data + en liste "hendelser" som logges til
data/kvalitet_logg.csv, slik at alt som fjernes eller rettes kan etterprøves.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import konfig


def _hendelse(ticker, dato, type_, detalj) -> dict:
    return {"ticker": ticker, "dato": "" if dato is None else str(pd.Timestamp(dato).date()),
            "type": type_, "detalj": detalj}


def grunnrens(df: pd.DataFrame, naa: pd.Timestamp, stenger: str = "16:45") -> tuple[pd.DataFrame, list[dict]]:
    """Fjerner ugyldige rader og retter OHLC.

    naa: nåtid i børsens lokale tid (tz-naiv). Dagens bar fjernes hvis klokka
    er før `stenger` (ufullstendig dag).
    """
    hend: list[dict] = []
    if df.empty:
        return df, hend
    df = df.copy()

    ugyldig = df["Close"].isna() | (df["Close"] <= 0)
    df = df[~ugyldig]

    helg = df["Date"].dt.dayofweek >= 5
    for r in df[helg].itertuples():
        hend.append(_hendelse(r.Ticker, r.Date, "helgedato_fjernet", ""))
    df = df[~helg]

    idag = naa.normalize()
    grense = pd.Timestamp(f"{idag.date()} {stenger}")
    framtid = df["Date"] > idag
    if naa < grense:
        framtid |= df["Date"] == idag
    df = df[~framtid]

    df = df.sort_values(["Ticker", "Date"]).reset_index(drop=True)
    df, h = rett_close_for_utbytte(df)
    hend += h

    # Manglende O/H/L fylles med Close (skjer på dager uten handel)
    for k in ("Open", "High", "Low"):
        df[k] = df[k].where(df[k] > 0, df["Close"])
    ohlc = df[["Open", "High", "Low", "Close"]]
    hoy, lav = ohlc.max(axis=1), ohlc.min(axis=1)
    feil = (df["High"] < hoy - 1e-9) | (df["Low"] > lav + 1e-9)
    for r in df[feil].itertuples():
        hend.append(_hendelse(r.Ticker, r.Date, "ohlc_rettet", f"H={r.High} L={r.Low} C={r.Close}"))
    df["High"], df["Low"] = hoy, lav
    df["Volume"] = df["Volume"].fillna(0).clip(lower=0)
    df["Dividends"] = df["Dividends"].fillna(0)
    df["Splits"] = df["Splits"].fillna(0)

    df = df.sort_values(["Ticker", "Date"]).drop_duplicates(["Ticker", "Date"], keep="last")
    return df.reset_index(drop=True), hend


def rett_close_for_utbytte(df: pd.DataFrame) -> tuple[pd.DataFrame, list[dict]]:
    """Retter Yahoo-feil der Close dagen FØR ex-dato allerede er trukket for utbyttet.

    Mønster i Oslo-data (eks. 2020.OL 15.04.2024: H 173,2 L 167,4 C 152,2, utbytte
    17,74 neste dag): Close ligger under dagens Low med omtrent utbyttebeløpet.
    Hvis Close + utbytte havner innenfor dagens Low–High, settes Close til det.
    Uten rettingen gir slike dager falske brudd ned og feil 40d-pivoter.
    """
    df = df.sort_values(["Ticker", "Date"]).reset_index(drop=True)
    neste_utb = df.groupby("Ticker")["Dividends"].shift(-1).fillna(0)
    rettet = df["Close"] + neste_utb
    treff = ((neste_utb > 0) & (df["Close"] < df["Low"] - 1e-9)
             & (rettet >= df["Low"] * 0.995) & (rettet <= df["High"] * 1.005))
    hend = [_hendelse(r.Ticker, r.Date, "utbytte_close_rettet",
                      f"C {r.Close:.4g} -> {r.Close + u:.4g} (utbytte {u:.4g})")
            for r, u in zip(df[treff].itertuples(), neste_utb[treff])]
    df.loc[treff, "Close"] = rettet[treff]
    return df, hend


def fjern_spikes(df: pd.DataFrame) -> tuple[pd.DataFrame, list[dict]]:
    """Fjerner enkeltdager med hopp som reverserer neste dag (Yahoo "bad ticks").

    Kriterium: close/forrige >= 1+SPIKE_OPP eller <= 1+SPIKE_NED, OG neste close
    er innenfor SPIKE_REVERS av forrige close. Ekte kursbevegelser i den
    størrelsen reverserer nesten aldri fullt dagen etter.
    """
    if df.empty:
        return df, []
    df = df.sort_values(["Ticker", "Date"]).reset_index(drop=True)
    g = df.groupby("Ticker")["Close"]
    forrige, neste = g.shift(1), g.shift(-1)
    r = df["Close"] / forrige - 1
    revers = (neste / forrige - 1).abs() <= konfig.SPIKE_REVERS
    spike = ((r >= konfig.SPIKE_OPP) | (r <= konfig.SPIKE_NED)) & revers
    # utbytte-/splittdager er ikke feil
    spike &= (df["Splits"].fillna(0) == 0)
    hend = [_hendelse(x.Ticker, x.Date, "spike_fjernet",
                      f"close={x.Close:.4g} endring={rr:+.0%}")
            for x, rr in zip(df[spike].itertuples(), r[spike])]
    return df[~spike].reset_index(drop=True), hend


def overlapp_avvik(gammel: pd.DataFrame, ny: pd.DataFrame) -> dict[str, float]:
    """Finner tickere der Yahoo har endret historiske priser (splitt, rettelse).

    Sammenligner Close på datoer som finnes både i lagret og nytt datasett.
    Returnerer {ticker: største relative avvik} for tickere over terskelen.
    Siste overlappende dag ignoreres ikke – en rettet sluttkurs er også et avvik,
    men et enkelt avvik på kun siste dag (sen rettelse av dagens bar) godtas.
    """
    if gammel.empty or ny.empty:
        return {}
    m = gammel[["Ticker", "Date", "Close"]].merge(
        ny[["Ticker", "Date", "Close"]], on=["Ticker", "Date"], suffixes=("_g", "_n"))
    if m.empty:
        return {}
    m["avvik"] = (m["Close_n"] / m["Close_g"] - 1).abs()
    m = m.sort_values(["Ticker", "Date"])
    m["siste"] = m.groupby("Ticker")["Date"].transform("max") == m["Date"]
    store = m[(m["avvik"] > konfig.MAX_OVERLAPP_AVVIK) & ~m["siste"]]
    return store.groupby("Ticker")["avvik"].max().round(4).to_dict()


def stabiliser_utbytte(gammel: pd.DataFrame, ny: pd.DataFrame, toleranse: float = 0.05) -> pd.DataFrame:
    """Beholder lagret utbyttebeløp når Yahoo bare gir et litt annet tall.

    Utbytte i utenlandsk valuta regnes om til NOK med dagskurs hver gang det
    hentes, så beløpet vandrer litt fra kjøring til kjøring (7. des 2026: 5 rader
    i november endret seg i hver kjøring). Uten dette skrives månedsfila på nytt
    hver gang. Avvik under `toleranse` regnes som samme utbytte.
    """
    if gammel.empty or ny.empty:
        return ny
    g = gammel.loc[gammel["Dividends"] > 0, ["Ticker", "Date", "Dividends"]]
    m = ny.merge(g, on=["Ticker", "Date"], how="left", suffixes=("", "_g"))
    behold = (m["Dividends_g"] > 0) & (m["Dividends"] > 0) & \
             ((m["Dividends"] / m["Dividends_g"] - 1).abs() < toleranse)
    ny = ny.copy()
    ny.loc[behold.to_numpy(), "Dividends"] = m.loc[behold, "Dividends_g"].to_numpy()
    return ny


def dekning(df: pd.DataFrame, dato: pd.Timestamp, tickere: list[str] | None = None) -> tuple[float, list[str]]:
    """Andel "levende" tickere som har bar på `dato`, + lista over de som mangler.

    Levende = hadde minst én bar MED OMSETNING (volum > 0) de 5 foregående
    handelsdagene. Illikvide tickere som ikke har handlet på en uke teller ikke
    med: for dem lager Yahoo ofte ikke dagens bar før dagen etter.
    Historisk (2017–2026) er dette 99–100 % på vanlige dager.
    """
    if tickere is not None:
        df = df[df["Ticker"].isin(set(tickere))]
    dager = np.sort(df.loc[df["Date"] < dato, "Date"].unique())[-5:]
    levende = set(df.loc[df["Date"].isin(dager) & (df["Volume"] > 0), "Ticker"])
    if not levende:
        return 1.0, []
    har = set(df.loc[df["Date"] == dato, "Ticker"])
    mangler = sorted(levende - har)
    return 1 - len(mangler) / len(levende), mangler


def stille_tickere(df: pd.DataFrame, aktive: list[str], siste_dag: pd.Timestamp) -> list[str]:
    """Aktive tickere der siste bar er mer enn STILLE_DAGER handelsdager gammel."""
    if df.empty:
        return []
    dager = np.sort(df["Date"].unique())
    if len(dager) <= konfig.STILLE_DAGER:
        return []
    grense = dager[-1 - konfig.STILLE_DAGER]
    siste = df.groupby("Ticker")["Date"].max()
    return sorted(t for t in aktive if t in siste.index and siste[t] <= grense)
