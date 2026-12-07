"""Runde 5B: exit-modeller (Oslo). Velg på 2017–22, bekreft på 2023–26, også per år.
    PYTHONPATH=. python -m backtest.k3dev.runde5_exit
"""
import warnings; warnings.filterwarnings("ignore")
import os
import numpy as np, pandas as pd
from . import felles as F, data as D, kandidater as K
from .wf_portefolje import p3_maske

UT = os.path.join(os.path.dirname(__file__), "resultater")
EX = {
    "SMA50 (K2)": dict(),
    "SMA50 ukentlig": dict(ukentlig=True),
    "EMA21": dict(trail="EMA21"),
    "SMA20": dict(trail="SMA20"),
    "chand3": dict(trail=None, chand=3),
    "chand4": dict(trail=None, chand=4),
    "chand5": dict(trail=None, chand=5),
    "chand6": dict(trail=None, chand=6),
    "chand8": dict(trail=None, chand=8),
    "chand5 ukentlig": dict(trail=None, chand=5, ukentlig=True),
    "chand8 ukentlig": dict(trail=None, chand=8, ukentlig=True),
    "SMA50 → chand3 etter +3R": dict(stram_R=3, stram_chand=3),
    "SMA50 → EMA21 etter +3R": dict(stram_R=3, stram_ma="EMA21"),
    "SMA50 → EMA10 etter +5R": dict(stram_R=5, stram_ma="EMA10"),
    "chand5 → chand3 etter +3R": dict(trail=None, chand=5, stram_R=3, stram_chand=3),
    "chand6 → chand3 etter +5R": dict(trail=None, chand=6, stram_R=5, stram_chand=3),
    "chand5 → EMA10 etter +5R": dict(trail=None, chand=5, stram_R=5, stram_ma="EMA10"),
    "SMA50 + chand5": dict(chand=5),
}


def main():
    data = D.aksjer(D.last("oslo"), "oslo"); e = F.ev("oslo")
    sett = {"K2": e[K.k2(e)],
            "P3": e[p3_maske(e, dict(volratio=1.4, tt=5, close_pos=0, atr_kontr=.9, ext=.05, sma50_pct=9, rs=90, dybde=1))],
            "Bred (40d TT≥5)": e[(e.type == "40d") & (e.n == 40) & (e.ext <= .05) & (e.tt >= 5)]}
    rows = []
    for sn, s in sett.items():
        for xn, kw in EX.items():
            r = F.kjor(data, s, **kw); y = r.dato.dt.year
            pa = r.groupby(y).R.mean()
            rows.append(dict(sett=sn, exit=xn, n=len(r), R=r.R.mean(), R_17_22=r.R[y <= 2022].mean(), R_23=r.R[y > 2022].mean(),
                             win=(r.R > 0).mean(), dager=r.dager.median(), R_per_100dager=r.R.sum() / r.dager.sum() * 100,
                             aar_pos=int((pa > 0).sum()), verste_aar=pa.min()))
    t = pd.DataFrame(rows); t.to_csv(f"{UT}/runde5_exit.csv", index=False)
    pd.set_option("display.width", 250)
    for sn in sett:
        print(t[t.sett == sn].sort_values("R_17_22", ascending=False).round(2).to_string())


if __name__ == "__main__":
    main()
