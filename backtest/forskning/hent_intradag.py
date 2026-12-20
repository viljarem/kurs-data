"""hent_intradag.py – timeskurser (730 dager) og 5-minutterskurser (60 dager) fra Yahoo for de mest
omsatte aksjene. Lagres i /tmp/forskning/intradag_<marked>_<intervall>.pkl som {ticker: DataFrame}."""
from __future__ import annotations
import sys, time, pickle
import numpy as np, pandas as pd
from backtest.forskning.kjerne import last_panel, UT


def likvide(marked: str, min_oms: float, maks: int) -> list[str]:
    P = last_panel(marked)
    oms = (P["Raa"].astype("float64") * P["Volume"].astype("float64")).iloc[-250:].median()
    return oms[oms >= min_oms].sort_values(ascending=False).index[:maks].tolist()


def hent(tk: list[str], intervall: str, periode: str, tz: str) -> dict[str, pd.DataFrame]:
    import yfinance as yf
    ut = {}
    for i in range(0, len(tk), 25):
        for forsok in range(4):
            try:
                raa = yf.download(tk[i:i + 25], period=periode, interval=intervall, auto_adjust=True,
                                  group_by="ticker", threads=True, progress=False)
                break
            except Exception as feil:  # noqa: BLE001
                print("feil", str(feil)[:80], flush=True); time.sleep(10 * (forsok + 1)); raa = None
        if raa is None or len(raa) == 0:
            continue
        for t in tk[i:i + 25]:
            if t in raa.columns.get_level_values(0):
                d = raa[t].dropna(subset=["Close"])
                if len(d) > 100:
                    d.index = d.index.tz_convert(tz).tz_localize(None)
                    ut[t] = d[["Open", "High", "Low", "Close", "Volume"]].astype("float64")
        print(f"   {intervall}: {min(i + 25, len(tk))}/{len(tk)} ({len(ut)} ok)", flush=True)
        time.sleep(2)
    return ut


if __name__ == "__main__":
    for marked, min_oms, maks, tz in (("oslo", 5e6, 90, "Europe/Oslo"), ("usa", 3e8, 200, "America/New_York")):
        tk = likvide(marked, min_oms, maks)
        print(marked, len(tk), "tickere", flush=True)
        for intervall, periode in (("1h", "730d"), ("5m", "60d")):
            d = hent(tk, intervall, periode, tz)
            pickle.dump(d, open(f"{UT}/intradag_{marked}_{intervall}.pkl", "wb"), protocol=4)
            n = sum(len(x) for x in d.values())
            print(f"{marked} {intervall}: {len(d)} tickere, {n:,} barer", flush=True)
