"""
sweep.py – rask grid-sweep (numba) over alle kombinasjoner av terskler og exit-regler.

Hver hendelse har ferdigsimulerte utfall (R) for hver exit-regel. Sweepen teller for
hver kombinasjon og hvert år: antall, sum R, sum R², vinnere, sum gevinst/tap (%).
Da kan walk-forward velge parametre på tidligere år og måle på neste år uten å
simulere på nytt.
"""
from __future__ import annotations

import itertools

import numpy as np
import pandas as pd
from numba import njit, prange

from . import sim

EXITS = [(sp, tr) for sp in (0.05, 0.07, 0.10) for tr in ("EMA10", "EMA21", "SMA50")]
TREND_NAVN = ["ingen", "C>SMA50>SMA200", "TT>=6", "TT=7", "TT=7+RS70"]
MIN_OMSETNING = 500_000
R_TAK = 10.0          # R kappes på +10R så enkelthandler (ofte datafeil/pennyaksjer) ikke styrer valget
GLITCH = np.log(3.0)  # dagsbevegelse > 3x / < 1/3 regnes som datafeil i Yahoo-serien


def merk_datafeil(data, ev: pd.DataFrame, for_=60, etter=250) -> np.ndarray:
    """True for hendelser der kursserien har en åpenbar datafeil i [i-60, i+250]."""
    ut = np.zeros(len(ev), bool)
    for t, g in ev.groupby("ticker", sort=False):
        c = data[t]["Close"].to_numpy()
        feil = np.zeros(len(c), np.int64)
        feil[1:] = np.abs(np.diff(np.log(c))) > GLITCH
        cs = np.concatenate([[0], np.cumsum(feil)])
        i = g["i"].to_numpy()
        a = np.clip(i - for_, 0, len(c)); b = np.clip(i + etter + 1, 0, len(c))
        ut[ev.index.get_indexer(g.index)] = (cs[b] - cs[a]) > 0
    return ut


def trend_maske(ev: pd.DataFrame) -> np.ndarray:
    m = np.ones(len(ev), np.int64)                              # bit0: ingen krav
    m |= (ev.over_sma50 & ev.sma50_over_200).to_numpy() << 1
    m |= (ev.tt >= 6).to_numpy().astype(np.int64) << 2
    m |= (ev.tt == 7).to_numpy().astype(np.int64) << 3
    m |= ((ev.tt == 7) & (ev.rs >= 70)).to_numpy().astype(np.int64) << 4
    return m


def legg_til_utfall(data, ev: pd.DataFrame) -> tuple[pd.DataFrame, np.ndarray, np.ndarray]:
    """Simulerer alle exit-regler. Returnerer (ev, R[e, exit], pct[e, exit])."""
    R = np.full((len(ev), len(EXITS)), np.nan)
    P = np.full((len(ev), len(EXITS)), np.nan)
    for k, (sp, tr) in enumerate(EXITS):
        r = sim.simuler(data, ev, sp, tr)
        R[:, k] = r["R"].to_numpy()
        P[:, k] = r["pct"].to_numpy()
    feil = merk_datafeil(data, ev)
    R[feil] = np.nan
    P[feil] = np.nan
    np.minimum(R, R_TAK, out=R)
    np.minimum(P, 1.0, out=P)
    return ev, R, P


@njit(parallel=True, cache=True)
def _kjor(sett_start, sett_slutt, feat_ge, feat_le, trend, aar, R, P,
          c_sett, c_ge, c_le, c_trend, c_exit, n_aar):
    """feat_ge[e, k] >= c_ge[c, k]  og  feat_le[e, k] <= c_le[c, k]  for alle k."""
    nc = len(c_sett)
    st = np.zeros((nc, n_aar, 6))    # n, sumR, sumR2, vinn, sum gevinst%, sum tap%
    for c in prange(nc):
        s = c_sett[c]
        x = c_exit[c]
        bit = c_trend[c]
        for e in range(sett_start[s], sett_slutt[s]):
            if not (trend[e] >> bit) & 1:
                continue
            ok = True
            for k in range(feat_ge.shape[1]):
                if not feat_ge[e, k] >= c_ge[c, k]:
                    ok = False
                    break
            if not ok:
                continue
            for k in range(feat_le.shape[1]):
                if not feat_le[e, k] <= c_le[c, k]:
                    ok = False
                    break
            if not ok:
                continue
            r = R[e, x]
            if not np.isfinite(r):
                continue
            y = aar[e]
            st[c, y, 0] += 1
            st[c, y, 1] += r
            st[c, y, 2] += r * r
            if r > 0:
                st[c, y, 3] += 1
                st[c, y, 4] += P[e, x]
            else:
                st[c, y, 5] -= P[e, x]
    return st


def kjor_grid(ev: pd.DataFrame, R, P, sett_kol: str, ge: dict, le: dict,
              trender=range(5), exits=range(len(EXITS)), aar0=2016):
    """ge/le: {kolonne: [terskler]}. Returnerer (kombinasjonstabell, stats[c, år, 6])."""
    ev = ev.copy()
    ev["_rad"] = np.arange(len(ev))
    ev = ev[ev.omsetning >= MIN_OMSETNING].sort_values(sett_kol, kind="stable")
    sett = np.sort(ev[sett_kol].unique())
    pos = ev[sett_kol].to_numpy()
    start = np.searchsorted(pos, sett, "left")
    slutt = np.searchsorted(pos, sett, "right")
    rad = ev["_rad"].to_numpy()
    fge = np.nan_to_num(ev[list(ge)].to_numpy(np.float64), nan=-1e9) if ge else np.zeros((len(ev), 0))
    fle = np.nan_to_num(ev[list(le)].to_numpy(np.float64), nan=1e9) if le else np.zeros((len(ev), 0))
    tr = trend_maske(ev)
    aar = (pd.DatetimeIndex(ev.dato).year - aar0).to_numpy(np.int64)
    n_aar = int(aar.max()) + 1

    akser = [("sett", list(range(len(sett))))] + [(k, v) for k, v in ge.items()] \
        + [(k, v) for k, v in le.items()] + [("trend", list(trender)), ("exit", list(exits))]
    kombi = pd.DataFrame(list(itertools.product(*[v for _, v in akser])),
                         columns=[k for k, _ in akser])
    c_ge = kombi[list(ge)].to_numpy(np.float64) if ge else np.zeros((len(kombi), 0))
    c_le = kombi[list(le)].to_numpy(np.float64) if le else np.zeros((len(kombi), 0))
    st = _kjor(start, slutt, fge, fle, tr, aar, R[rad], P[rad],
               kombi["sett"].to_numpy(np.int64), c_ge, c_le,
               kombi["trend"].to_numpy(np.int64), kombi["exit"].to_numpy(np.int64), n_aar)
    kombi["sett"] = sett[kombi["sett"].to_numpy()]
    return kombi, st


def oppsummer(st: np.ndarray, aar_maske: np.ndarray) -> pd.DataFrame:
    """Aggregerer stats over valgte år -> n, win, expR, se, lb (expR − 1·SE), PF."""
    s = st[:, aar_maske, :].sum(axis=1)
    n = s[:, 0]
    with np.errstate(divide="ignore", invalid="ignore"):
        m = s[:, 1] / n
        var = s[:, 2] / n - m ** 2
        se = np.sqrt(np.maximum(var, 0) / np.maximum(n - 1, 1))
        return pd.DataFrame({"n": n, "win": s[:, 3] / n, "expR": m, "se": se,
                             "lb": m - se, "pf": s[:, 4] / s[:, 5]})
