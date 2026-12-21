"""korte.py – kortsiktige teknikker på daglige data: tilbakefall (mean reversion), gap og dagshandel.

Daglige OHLC-data dekker alt som kan handles i auksjonene (åpning 09:00 og slutt 16:25 på Oslo):
  inngang  C   = sluttauksjon signaldagen          O   = åpningsauksjon dagen etter
           L05 = limitordre dagen etter på close − 0,5 × ATR (fylles bare hvis Low går under)
           L10 = limitordre dagen etter på close − 1,0 × ATR
           L15 = limitordre dagen etter på close − 1,5 × ATR
  utgang   X5  = første close over SMA5 (maks 10 dager)   XH = første close over gårsdagens High
           X5o = som X5, men selges på åpning dagen etter (ren kveldsrutine)
           XL5 = salgslimit på gårsdagens SMA5 fra dagen etter kjøp (ren kveldsrutine)
           ...s = samme med katastrofestopp 15 % under kjøpskurs
           T1/T2/T3/T5 = close etter N dager (for O/L er T1 samme dag = ren dagshandel)
           N1  = neste åpning (bare C-inngang: over natten)

Kandidatdager (bredt, filtreres i analysen): RSI2 < 15, dagsfall ≥ 3 %, 3-dagersfall ≥ 6 %,
eller gap på minst ±2 % neste morgen. Egenskapen gap_neste er først kjent ved åpning dagen etter og
kan derfor bare brukes sammen med O-inngang.
"""
from __future__ import annotations

import pickle

import numpy as np
import pandas as pd
from numba import njit

from backtest.forskning.kjerne import DROPP, MIN_KURS, MIN_OMS, UT, _datafeil, indikatorer, last_panel

INNGANGER = {"C": (0, 0.0), "O": (1, 0.0), "L05": (2, 0.5), "L10": (2, 1.0), "L15": (2, 1.5)}
UTGANGER = {"X5": (0, 10), "XH": (1, 10), "T1": (2, 1), "T2": (2, 2), "T3": (2, 3), "T5": (2, 5)}


@njit(cache=True)
def _sim_kort(o, h, l, c, sma5, i_sig, atr, inn_modus, k, ut_modus, nd, stop_pct, marg=0.0, forb=1):
    """Returnerer pct, antall dager holdt (0 = ut samme dag som inn), ut_i.
    marg: strengere krav til at limitordre fylles – kursen må gå så mye (andel) gjennom limiten, både ved kjøp og salg.
    forb: 1 = åpner aksjen under kjøpslimiten (over salgslimiten), handles det på åpningskursen (bedre enn limiten).
          2 = kjøp gir aldri bedre kurs enn limiten (vår egen ordre kan flytte en tynn åpningsauksjon); salg som 1.
          0 = verken kjøp eller salg gir bedre kurs enn limiten."""
    n_ev = len(i_sig)
    n = len(c)
    pct = np.full(n_ev, np.nan)
    dager = np.full(n_ev, -1, np.int64)
    ut_i = np.full(n_ev, -1, np.int64)
    for e in range(n_ev):
        i = i_sig[e]
        if inn_modus == 0:
            j0 = i
            inn = c[i]
        else:
            if i + 1 >= n:
                continue
            j0 = i + 1
            if inn_modus == 1:
                inn = o[j0]
            else:
                lim = c[i] - k * atr[i]
                if not (lim > 0) or not (l[j0] < lim * (1 - marg)):
                    continue
                inn = min(o[j0], lim) if forb == 1 else lim
        if not (inn > 0):
            continue
        stop = inn * (1 - stop_pct)
        j = j0
        ut = np.nan
        while True:
            samme = (j == j0)
            # stopp: ikke på inngangsdagen ved C-inngang; ved O/L regnes hele dagen (forsiktig)
            if stop_pct < 0.9 and not (inn_modus == 0 and samme):
                if l[j] <= stop:
                    ut = min(o[j], stop) if not samme else stop
                    break
            holdt = j - j0 + (0 if inn_modus == 0 else 1)
            if not (inn_modus == 0 and samme):
                if ut_modus == 0:
                    if (sma5[j] == sma5[j] and c[j] > sma5[j]) or holdt >= nd:
                        ut = c[j]
                        break
                elif ut_modus == 1:
                    if c[j] > h[j - 1] or holdt >= nd:
                        ut = c[j]
                        break
                elif ut_modus == 2:
                    if holdt >= nd:
                        ut = c[j]
                        break
                elif ut_modus == 4:
                    # kveldsrutine: close over SMA5 (eller tidsgrense) -> selg på neste åpning
                    if (sma5[j] == sma5[j] and c[j] > sma5[j]) or holdt >= nd:
                        if j + 1 < n:
                            ut = o[j + 1]
                            j = j + 1
                        else:
                            ut = c[j]
                        break
                elif ut_modus == 6:
                    # trendexit etter limitkjøp: close under glidende snitt (sma5-argumentet) -> selg neste åpning
                    if (sma5[j] == sma5[j] and c[j] < sma5[j]) or holdt >= nd:
                        if j + 1 < n:
                            ut = o[j + 1]
                            j = j + 1
                        else:
                            ut = c[j]
                        break
                elif ut_modus == 5:
                    # kveldsrutine: salgslimit på gårsdagens SMA5 fra dagen etter kjøp
                    if j > j0:
                        tgt = sma5[j - 1]
                        if tgt == tgt:
                            if o[j] >= tgt:
                                ut = o[j] if forb != 0 else tgt
                                break
                            if h[j] > tgt * (1 + marg):
                                ut = tgt
                                break
                        if holdt >= nd:
                            ut = c[j]
                            break
            if j + 1 >= n:
                ut = c[j]
                break
            if ut_modus == 3 and inn_modus == 0:
                ut = o[j + 1]
                j = j + 1
                break
            j += 1
        pct[e] = ut / inn - 1
        dager[e] = j - j0
        ut_i[e] = j
    return pct, dager, ut_i


def ticker_korte(ticker: str, d: pd.DataFrame, marked: str, min_oms: float) -> pd.DataFrame | None:
    if len(d) < 300:
        return None
    d = indikatorer(d)
    o, h, l, c = (d[k].to_numpy(np.float64) for k in ("Open", "High", "Low", "Close"))
    n = len(c)
    r1 = np.full(n, np.nan); r1[1:] = c[1:] / c[:-1] - 1
    r3 = np.full(n, np.nan); r3[3:] = c[3:] / c[:-3] - 1
    r5 = np.full(n, np.nan); r5[5:] = c[5:] / c[:-5] - 1
    gap_n = np.full(n, np.nan); gap_n[:-1] = o[1:] / c[:-1] - 1
    rsi2 = d["RSI2"].to_numpy()
    atr = d["ATR20"].to_numpy(np.float64)
    kand = (rsi2 < 15) | (r1 <= -0.03) | (r3 <= -0.06) | (np.abs(gap_n) >= 0.02)
    oms = d["Oms20"].to_numpy()
    raa = d["Raa"].to_numpy()
    ok = kand & (oms >= min_oms) & (raa >= MIN_KURS[marked]) & (np.arange(n) >= 260) & (np.arange(n) < n - 1)
    # åpningskursen dagen etter må ligge innenfor dagens intervall og gapet være rimelig
    on, hn, ln = np.roll(o, -1), np.roll(h, -1), np.roll(l, -1)
    ok &= (on <= hn * 1.0001) & (on >= ln * 0.9999) & (np.abs(np.nan_to_num(gap_n)) < 0.4)
    i = np.flatnonzero(ok)
    if len(i) == 0:
        return None
    i = i[~_datafeil(c, i, 20, 20)]
    if len(i) == 0:
        return None
    ned = pd.Series(c).diff().lt(0)
    rekke = ned.groupby((~ned).cumsum()).cumsum().to_numpy()
    vr = d["Volume"].to_numpy() / np.where(d["Vsnitt50"].to_numpy() > 0, d["Vsnitt50"].to_numpy(), np.nan)
    s5, s20, s50, s200 = (d[f"SMA{p}"].to_numpy() for p in (5, 20, 50, 200))
    ev = pd.DataFrame({
        "ticker": ticker, "i": i, "dato": d.index[i], "rsi2": rsi2[i], "r1": r1[i], "r3": r3[i], "r5": r5[i],
        "gap_neste": gap_n[i], "ned_dager": rekke[i], "ibs": ((c - l) / np.maximum(h - l, 1e-12))[i],
        "d5": (c / s5 - 1)[i], "d20": (c / s20 - 1)[i], "d50": (c / s50 - 1)[i], "d200": (c / s200 - 1)[i],
        "tt": d["TT"].to_numpy()[i], "rs": d["RS"].to_numpy()[i], "atr_pct": (atr / c)[i], "oms": oms[i],
        "kurs": raa[i], "volratio": vr[i], "d52": (c / d["Hi52"].to_numpy() - 1)[i],
    })
    sma5 = d["SMA5"].to_numpy(np.float64)
    for inn, (im, k) in INNGANGER.items():
        for ut, (um, nd) in UTGANGER.items():
            if inn in ("L05", "L10", "L15") and ut in ("T2", "T3", "T5", "XH"):
                continue
            pct, dg, ui = _sim_kort(o, h, l, c, sma5, i, atr, im, k, um, nd, 0.99)
            ev[f"p_{inn}_{ut}"] = pct.astype(np.float32)
            if ut == "X5":
                ev[f"dg_{inn}"] = dg.astype(np.int16)
                ev[f"ui_{inn}_X5"] = ui.astype(np.int32)
    # kveldsrutine-varianter og katastrofestopp (15 % under kjøpskurs)
    for inn in ("L05", "L10", "L15"):
        im, k = INNGANGER[inn]
        for ut, um, stop in (("X5o", 4, 0.99), ("XL5", 5, 0.99), ("X5s", 0, 0.15), ("X5os", 4, 0.15), ("XL5s", 5, 0.15)):
            pct, dg, ui = _sim_kort(o, h, l, c, sma5, i, atr, im, k, um, 10, stop)
            ev[f"p_{inn}_{ut}"] = pct.astype(np.float32)
            ev[f"ui_{inn}_{ut}"] = ui.astype(np.int32)
    # forsiktige varianter: i = kjøp aldri bedre enn limiten, n = verken kjøp eller salg bedre enn limiten
    for inn in ("L05", "L10", "L15"):
        im, k = INNGANGER[inn]
        for ut, um, fb in (("X5oi", 4, 2), ("XL5i", 5, 2), ("XL5n", 5, 0)):
            pct, dg, ui = _sim_kort(o, h, l, c, sma5, i, atr, im, k, um, 10, 0.99, 0.0, fb)
            ev[f"p_{inn}_{ut}"] = pct.astype(np.float32)
            ev[f"ui_{inn}_{ut}"] = ui.astype(np.int32)
    pct, dg, ui = _sim_kort(o, h, l, c, sma5, i, atr, 0, 0.0, 3, 1, 0.99)
    ev["p_C_N1"] = pct.astype(np.float32)
    # følsomhet for fyllingsantakelsen: kursen må gå 0,3 % / 0,5 % / 1 % gjennom limiten (kjøp og salg); og kortere tidsgrense
    for inn in ("L10",):
        im, k = INNGANGER[inn]
        for navn, mg, nd_, fb in (("XL5m3", 0.003, 10, 1), ("XL5m5", 0.005, 10, 1), ("XL5m10", 0.010, 10, 1), ("XL5k", 0.0, 5, 1),
                                  ("XL5im3", 0.003, 10, 2), ("XL5im5", 0.005, 10, 2)):
            pct, dg, ui = _sim_kort(o, h, l, c, sma5, i, atr, im, k, 5, nd_, 0.99, mg, fb)
            ev[f"p_{inn}_{navn}"] = pct.astype(np.float32)
            ev[f"ui_{inn}_{navn}"] = ui.astype(np.int32)
    # «kjøp tilbakefallet, behold trenden»: limitkjøp + salg når close går under SMA20/50/100, stopp 8 %
    for inn in ("L05", "L10"):
        im, k = INNGANGER[inn]
        for p_ in (20, 50, 100):
            arr = d[f"SMA{p_}"].to_numpy(np.float64)
            pct, dg, ui = _sim_kort(o, h, l, c, arr, i, atr, im, k, 6, 500, 0.08)
            ev[f"p_{inn}_S{p_}"] = pct.astype(np.float32)
            ev[f"ui_{inn}_S{p_}"] = ui.astype(np.int32)
    for k_ in ev.columns:
        if ev[k_].dtype == np.float64:
            ev[k_] = ev[k_].astype(np.float32)
    return ev


def _arbeid(marked: str, tickere: list[str], min_oms: float) -> pd.DataFrame | None:
    P = last_panel(marked)
    rs = pickle.load(open(f"{UT}/rs_{marked}.pkl", "rb"))
    deler = []
    for t in tickere:
        d = pd.DataFrame({k: P[k][t] for k in ("Open", "High", "Low", "Close", "Raa", "Volume")}).dropna(subset=["Close"]).astype("float64")
        if len(d) < 300:
            continue
        d["RS"] = rs[t].reindex(d.index).to_numpy()
        e = ticker_korte(t, d, marked, min_oms)
        if e is not None:
            deler.append(e)
    return pd.concat(deler, ignore_index=True) if deler else None


def bygg(marked: str, n_jobber: int = 4, min_oms: float | None = None) -> pd.DataFrame:
    from joblib import Parallel, delayed
    P = last_panel(marked)
    tk = [t for t in P["Close"].columns if t not in DROPP.get(marked, ())]
    del P
    mo = MIN_OMS[marked] if min_oms is None else min_oms
    biter = [tk[k::n_jobber * 4] for k in range(n_jobber * 4)]
    deler = Parallel(n_jobs=n_jobber)(delayed(_arbeid)(marked, b, mo) for b in biter)
    ev = pd.concat([x for x in deler if x is not None], ignore_index=True)
    ev["marked"] = marked
    ev.to_pickle(f"{UT}/kort_{marked}.pkl")
    return ev


if __name__ == "__main__":
    import sys, time
    for m in sys.argv[1:]:
        t0 = time.time()
        ev = bygg(m, min_oms=2e7 if m == "usa" else None)
        print(f"{m}: {len(ev):,} kandidatdager på {time.time() - t0:.0f} s", flush=True)
