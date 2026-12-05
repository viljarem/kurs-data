"""
signaler.py – finner rå bruddhendelser (40d-base og VCP) med alle egenskaper som
senere filtreres i parameter-sweepen. Ingen framtidsdata: alt som avgjør et signal
på dag t er kjent ved close dag t. Kjøp skjer på åpning dag t+1 (se sim.py).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from numba import njit

from . import parametre as konfig


def _felles(d: pd.DataFrame, i: np.ndarray) -> dict:
    """Egenskaper som er felles for alle signaltyper på signaldagen i."""
    c = d["Close"].to_numpy()
    return {
        "volratio": (d["Volume"].to_numpy() / d["Vsnitt50"].to_numpy())[i],
        "tt": d["TT"].to_numpy()[i],
        "rs": d["RS"].to_numpy()[i],
        "over_sma50": (c > d["SMA50"].to_numpy())[i],
        "sma50_over_200": (d["SMA50"].to_numpy() > d["SMA200"].to_numpy())[i],
        "omsetning": d["Omsetning20"].to_numpy()[i],
        "dag_avk": (c[i] / c[i - 1] - 1),
        "close_pos": ((c - d["Low"].to_numpy()) /
                      np.maximum(d["High"].to_numpy() - d["Low"].to_numpy(), 1e-12))[i],
    }


# ---------------------------------------------------------------------------
# 40d-base (motstandsbrudd)
# ---------------------------------------------------------------------------
def brudd_hendelser(data: dict[str, pd.DataFrame], vinduer=(20, 30, 40, 50, 60)) -> pd.DataFrame:
    rader = []
    for t, d in data.items():
        c = d["Close"]
        for n in vinduer:
            mot = d["High"].rolling(n).max().shift(1)
            bunn = d["Low"].rolling(n).min().shift(1)
            kryss = (c > mot) & (c.shift(1) <= mot.shift(1))
            i = np.flatnonzero(kryss.to_numpy())
            i = i[i > 0]
            if len(i) == 0:
                continue
            m, b = mot.to_numpy()[i], bunn.to_numpy()[i]
            rad = pd.DataFrame({
                "ticker": t, "type": "40d", "n": n, "i": i, "dato": d.index[i],
                "pivot": m, "base_lav": b, "dybde": (m - b) / m,
                "ext": c.to_numpy()[i] / m - 1,
                **_felles(d, i),
            })
            rader.append(rad)
    return pd.concat(rader, ignore_index=True)


# ---------------------------------------------------------------------------
# VCP – samme logikk som motor/vcp.py, men regnet for HVER dag (as-of) med numba
# ---------------------------------------------------------------------------
@njit(cache=True)
def _sving(hoy, lav, w):
    n = len(hoy)
    topp = np.zeros(n, np.bool_)
    bunn = np.zeros(n, np.bool_)
    for i in range(w, n - w):
        if hoy[i] == hoy[i - w:i + w + 1].max():
            topp[i] = True
        if lav[i] == lav[i - w:i + w + 1].min():
            bunn[i] = True
    return topp, bunn


@njit(cache=True)
def _vcp_per_dag(hoy, lav, vol, lookback, w, stoy, toleranse, maks_kontr):
    """For hver dag t: VCP-serien slik finn_vcp() ville sett den på dag t.

    Returnerer arrays: antall, forste_dyp, siste_dyp, pivot, stop (basens bunn),
    volratio_base, siste_bunn (laveste Low fra siste kontraksjons topp og fram).
    antall = 0 betyr ingen VCP (før filtre på første/siste dybde og min antall).
    """
    n = len(hoy)
    topp, bunn = _sving(hoy, lav, w)
    antall = np.zeros(n, np.int64)
    forste = np.full(n, np.nan)
    siste = np.full(n, np.nan)
    pivot = np.full(n, np.nan)
    stop = np.full(n, np.nan)
    vratio = np.full(n, np.nan)
    sbunn = np.full(n, np.nan)
    typ = np.empty(lookback * 2, np.int64)
    idx = np.empty(lookback * 2, np.int64)
    kt = np.empty(lookback, np.int64)
    kb = np.empty(lookback, np.int64)
    kd = np.empty(lookback, np.float64)
    for t in range(15, n):
        s = max(0, t - lookback + 1)
        # flettet, vekslende topp/bunn-sekvens (1 = topp, 0 = bunn)
        m = 0
        for i in range(s + w, t - w + 1):
            for ty in (1, 0):
                er = topp[i] if ty == 1 else bunn[i]
                if not er:
                    continue
                if m > 0 and typ[m - 1] == ty:
                    f = idx[m - 1]
                    if ty == 1 and hoy[i] > hoy[f]:
                        idx[m - 1] = i
                    elif ty == 0 and lav[i] < lav[f]:
                        idx[m - 1] = i
                else:
                    typ[m] = ty
                    idx[m] = i
                    m += 1
        # kontraksjoner topp -> neste bunn, over støygrensen
        k = 0
        for j in range(m - 1):
            if typ[j] == 1 and typ[j + 1] == 0:
                tp = hoy[idx[j]]
                if tp <= 0:
                    continue
                dyp = (tp - lav[idx[j + 1]]) / tp
                if dyp >= stoy:
                    kt[k] = idx[j]
                    kb[k] = idx[j + 1]
                    kd[k] = dyp
                    k += 1
        if k < 2:
            continue
        # nyeste serie med stadig strammere kontraksjoner
        start = k - 1
        nyeste = kd[k - 1]
        for j in range(k - 2, -1, -1):
            if kd[j] >= nyeste / toleranse:
                start = j
                nyeste = kd[j]
            else:
                break
        if k - start > maks_kontr:
            start = k - maks_kontr
        cnt = k - start
        if cnt < 2:
            continue
        antall[t] = cnt
        forste[t] = kd[start]
        siste[t] = kd[k - 1]
        pivot[t] = hoy[kt[k - 1]]
        sbunn[t] = lav[kb[k - 1]:t + 1].min()
        si = kt[start]
        stop[t] = lav[si:t + 1].min()
        bv = vol[si:t + 1]
        h = len(bv) // 2
        if h > 0:
            v1 = bv[:h].mean()
            if v1 > 0:
                vratio[t] = bv[h:].mean() / v1
    return antall, forste, siste, pivot, stop, vratio, sbunn


def vcp_hendelser(data: dict[str, pd.DataFrame], lookback=konfig.VCP_LOOKBACK,
                  toleranse=konfig.VCP_TOLERANSE, sving=konfig.VCP_SVING_VINDU,
                  stoy=konfig.VCP_STOY_GRENSE) -> pd.DataFrame:
    """Signal dag t: VCP gyldig as-of dag t-1 med pivot P, close[t-1] <= P < close[t]."""
    rader = []
    for t, d in data.items():
        hoy, lav = d["High"].to_numpy(), d["Low"].to_numpy()
        c = d["Close"].to_numpy()
        a, f, s, p, st, vr, sb = _vcp_per_dag(hoy, lav, d["Volume"].to_numpy().astype(np.float64),
                                         lookback, sving, stoy, toleranse,
                                         konfig.VCP_MAKS_KONTR)
        pf = np.roll(p, 1)
        af = np.roll(a, 1)
        ok = np.zeros(len(c), bool)
        ok[1:] = (af[1:] >= 2) & (c[:-1] <= pf[1:]) & (c[1:] > pf[1:])
        i = np.flatnonzero(ok)
        if len(i) == 0:
            continue
        rad = pd.DataFrame({
            "ticker": t, "type": "vcp", "n": lookback, "i": i, "dato": d.index[i],
            "pivot": pf[i], "base_lav": np.roll(st, 1)[i],
            "dybde": np.roll(f, 1)[i], "siste_dyp": np.roll(s, 1)[i],
            "siste_bunn": np.roll(sb, 1)[i], "antall": af[i], "vol_uttorking": np.roll(vr, 1)[i],
            "ext": c[i] / pf[i] - 1,
            **_felles(d, i),
        })
        rader.append(rad)
    return pd.concat(rader, ignore_index=True)
