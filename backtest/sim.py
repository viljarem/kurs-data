"""
sim.py – simulerer hver handel fra et signal.

Regler (antakelser, se rapporten):
  * Kjøp på ÅPNING dagen etter signalet (signal er kjent først ved close).
  * Initial stop = max(basens laveste Low, kjøpskurs·(1 − stop_pct)) – altså den
    strammeste av basebunnen og en maks %-stop (Minervini: aldri mer enn ~7–8 %).
  * Stop treffes intradag: ut på min(åpning, stop) (gap ned gir dårligere kurs).
  * Trailing: close under valgt snitt (EMA10/EMA21/SMA50) -> selg på neste åpning.
  * Maks holdetid MAX_DAGER handelsdager.
  * Kurtasje + spread: KOST per handel (tur/retur) trekkes fra.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from numba import njit

KOST = 0.003          # 0,3 % tur/retur (antakelse: kurtasje + spread Oslo)
MAX_DAGER = 250


@njit(cache=True)
def _sim(o, h, l, c, ma, i_sig, base_lav, stop_pct, max_dager, kost):
    n_ev = len(i_sig)
    n = len(c)
    R = np.full(n_ev, np.nan)
    pct = np.full(n_ev, np.nan)
    dager = np.zeros(n_ev, np.int64)
    ut_i = np.full(n_ev, -1, np.int64)
    aapen = np.zeros(n_ev, np.bool_)
    for e in range(n_ev):
        i = i_sig[e]
        if i + 1 >= n:
            continue
        inn = o[i + 1]
        stop = max(base_lav[e], inn * (1 - stop_pct))
        if not (inn > stop) or not np.isfinite(stop):
            continue
        risiko = inn - stop
        ut = np.nan
        j = i + 1
        while True:
            if l[j] <= stop:
                ut = min(o[j], stop) if j > i + 1 else stop
                break
            if c[j] < ma[j]:
                if j + 1 < n:
                    ut = o[j + 1]
                    j = j + 1
                else:
                    ut = c[j]
                    aapen[e] = True
                break
            if j - (i + 1) >= max_dager or j + 1 >= n:
                ut = c[j]
                aapen[e] = j + 1 >= n
                break
            j += 1
        p = ut / inn - 1 - kost
        pct[e] = p
        R[e] = p * inn / risiko
        dager[e] = j - i
        ut_i[e] = j
    return R, pct, dager, ut_i, aapen


def simuler(data: dict[str, pd.DataFrame], ev: pd.DataFrame, stop_pct: float,
            trail: str) -> pd.DataFrame:
    """Legger til kolonnene R, pct, dager, ut_i, aapen for valgt exit-regel."""
    ut = []
    for t, g in ev.groupby("ticker", sort=False):
        d = data[t]
        R, p, dg, ui, ap = _sim(d["Open"].to_numpy(), d["High"].to_numpy(),
                                d["Low"].to_numpy(), d["Close"].to_numpy(),
                                d[trail].to_numpy(), g["i"].to_numpy(np.int64),
                                g["base_lav"].to_numpy(np.float64), stop_pct,
                                MAX_DAGER, KOST)
        ut.append(pd.DataFrame({"R": R, "pct": p, "dager": dg, "ut_i": ui,
                                "aapen": ap}, index=g.index))
    return ev.join(pd.concat(ut))
