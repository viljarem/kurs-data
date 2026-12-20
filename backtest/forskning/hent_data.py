"""hent_data.py – laster ned lang kurshistorikk for forskningsløpet (ikke lagret i repoet).

    python -m backtest.forskning.hent_data oslo stockholm kobenhavn helsinki usa

Kilde: Yahoo Finance (ujustert + utbytte, som kursdata). Renses med kursdata.kvalitet
(OHLC-retting, utbyttefeil, bad ticks) og utbyttejusteres. Lagres som brede paneler
(dato × ticker, float32) i /tmp/forskning/<marked>.pkl:
    {"Open","High","Low","Close": utbyttejustert, "Raa": ujustert close, "Volume"}
"""
from __future__ import annotations
import sys, time, pickle, os
import numpy as np, pandas as pd
from kursdata import kvalitet, lager, yahoo

UT = "/tmp/forskning"
UNIV = os.path.join(os.path.dirname(__file__), "univers")
START = {"oslo": "2000-01-01", "stockholm": "2000-01-01", "kobenhavn": "2000-01-01",
         "helsinki": "2000-01-01", "usa": "2004-01-01"}


def tickere(marked: str) -> list[str]:
    if marked == "oslo":
        return pd.read_csv("data/oslo/tickere.csv")["ticker"].tolist()
    if marked == "usa":
        s = pd.read_csv(f"{UNIV}/usa.csv")["symbol"].astype(str)
        return sorted(set(s.str.replace(".", "-", regex=False)))
    return open(f"{UNIV}/{marked}.txt").read().split()


def last_ned(tk: list[str], start: str) -> pd.DataFrame:
    import yfinance as yf
    for forsok in range(5):
        try:
            raa = yf.download(tickers=tk, start=start, interval="1d", auto_adjust=False, actions=True,
                              group_by="ticker", threads=True, progress=False)
            d = yahoo.til_langt_format(raa, tk)
            if len(d): return d
        except Exception as feil:  # noqa: BLE001
            print("   feil:", str(feil)[:100], flush=True)
        time.sleep(10 * (forsok + 1))
    return yahoo.tom()


def hent(marked: str, bunt: int = 100) -> None:
    tk = tickere(marked); deler = []
    naa = pd.Timestamp.now().normalize() + pd.Timedelta(hours=23)
    for i in range(0, len(tk), bunt):
        d = last_ned(tk[i:i + bunt], START[marked])
        if d.empty: print(f"   {marked} bunt {i}: tom", flush=True); continue
        d = d.dropna(subset=["Close"])
        d, _ = kvalitet.grunnrens(d, naa)
        d, _ = kvalitet.fjern_spikes(d)
        d = lager.utbyttejuster(d.assign(Raa=d["Close"]))
        deler.append(d)
        print(f"   {marked}: {min(i + bunt, len(tk))}/{len(tk)}  rader {sum(len(x) for x in deler):,}", flush=True)
        time.sleep(1.5)
    df = pd.concat(deler, ignore_index=True)
    ut = {k: df.pivot(index="Date", columns="Ticker", values=k).astype("float32")
          for k in ["Open", "High", "Low", "Close", "Raa", "Volume"]}
    os.makedirs(UT, exist_ok=True)
    pickle.dump(ut, open(f"{UT}/{marked}.pkl", "wb"), protocol=4)
    c = ut["Close"]
    print(f"{marked}: {c.shape[1]} tickere, {c.index[0].date()} – {c.index[-1].date()}, "
          f"{int(c.notna().sum().sum()):,} kursdager", flush=True)


if __name__ == "__main__":
    for m in sys.argv[1:]:
        hent(m)
