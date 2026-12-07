"""Fleksibel handelssimulator for K3-dev.

Kjøp på åpning dag i+1. Stopp treffes intradag (ut på min(åpning, stopp)).
Valgfrie regler (alle close-baserte selges på åpning neste dag):
  trail      : close < glidende snitt (kolonnenavn) eller None
  chand      : chandelier: close < høyeste close siden kjøp − chand × ATR14 (0 = av)
  feil_dager : «mislykket brudd»: close < pivot innen så mange dager etter kjøp -> selg (0 = av)
  tid_dager, tid_R : tidsstopp: etter tid_dager, hvis close < inn + tid_R·risiko -> selg (0 = av)
  be_R       : flytt stopp til inngang når close ≥ inn + be_R·risiko (0 = av)
  maal_R     : selg alt når high ≥ inn + maal_R·risiko (0 = av), på målkurs
"""
from __future__ import annotations
import numpy as np, pandas as pd
from numba import njit

KOST = 0.003
MAX_DAGER = 250


@njit(cache=True)
def _sim(o, h, l, c, ma, atr, i_sig, stopp0, piv, chand, feil_dager, tid_dager, tid_R,
         be_R, maal_R, stopp_maks, max_dager, kost, uke, stram_R, stram_chand, ma2):
    n_ev = len(i_sig); n = len(c)
    R = np.full(n_ev, np.nan); pct = np.full(n_ev, np.nan)
    dager = np.zeros(n_ev, np.int64); ut_i = np.full(n_ev, -1, np.int64)
    for e in range(n_ev):
        i = i_sig[e]
        if i + 1 >= n:
            continue
        inn = o[i + 1]
        stop = max(stopp0[e], inn * (1 - stopp_maks))
        if not np.isfinite(stop) or not (inn > stop):
            continue
        risiko = inn - stop
        maal = inn + maal_R * risiko if maal_R > 0 else np.inf
        hc = inn
        ut = np.nan
        j = i + 1
        while True:
            if l[j] <= stop:
                ut = min(o[j], stop) if j > i + 1 else stop
                break
            if h[j] >= maal:
                ut = max(o[j], maal) if j > i + 1 else maal
                break
            k = j - i                      # dager siden signal (1 = kjøpsdag)
            hc = max(hc, c[j])
            selg = False
            ch = chand
            stram = stram_R > 0 and hc >= inn + stram_R * risiko
            if stram and stram_chand > 0:
                ch = stram_chand
            if uke[j]:
                if ma.shape[0] > 0 and c[j] < ma[j]:
                    selg = True
                if ch > 0 and c[j] < hc - ch * atr[j]:
                    selg = True
            if stram and ma2.shape[0] > 0 and c[j] < ma2[j]:
                selg = True
            if feil_dager > 0 and k <= feil_dager and c[j] < piv[e]:
                selg = True
            if tid_dager > 0 and k == tid_dager and c[j] < inn + tid_R * risiko:
                selg = True
            if selg:
                if j + 1 < n:
                    ut = o[j + 1]; j += 1
                else:
                    ut = c[j]
                break
            if be_R > 0 and c[j] >= inn + be_R * risiko and stop < inn:
                stop = inn
            if j - (i + 1) >= max_dager or j + 1 >= n:
                ut = c[j]
                break
            j += 1
        p = ut / inn - 1 - kost
        pct[e] = p; R[e] = p * inn / risiko
        dager[e] = j - i; ut_i[e] = j
    return R, pct, dager, ut_i


def simuler(data, ev: pd.DataFrame, stopp: np.ndarray, trail="SMA50", chand=0.0,
            feil_dager=0, tid_dager=0, tid_R=0.0, be_R=0.0, maal_R=0.0, stopp_maks=0.07,
            ukentlig=False, stram_R=0.0, stram_chand=0.0, stram_ma=None) -> pd.DataFrame:
    ev = ev.assign(_stopp=stopp)
    R = np.full(len(ev), np.nan); P = R.copy(); D = np.zeros(len(ev), np.int64); U = D.copy()
    for t, g in ev.groupby("ticker", sort=False):
        d = data[t]
        ma = d[trail].to_numpy() if trail else np.zeros(0)
        r, p, dg, ui = _sim(d.Open.to_numpy(), d.High.to_numpy(), d.Low.to_numpy(), d.Close.to_numpy(),
                            ma, d.ATR14.to_numpy(), g["i"].to_numpy(np.int64),
                            g._stopp.to_numpy(np.float64), g["pivot"].to_numpy(np.float64),
                            chand, feil_dager, tid_dager, tid_R, be_R, maal_R, stopp_maks, MAX_DAGER, KOST,
                            _uke(d.index) if ukentlig else np.ones(len(d), np.bool_), stram_R, stram_chand,
                            d[stram_ma].to_numpy() if stram_ma else np.zeros(0))
        pos = ev.index.get_indexer(g.index)
        R[pos], P[pos], D[pos], U[pos] = r, p, dg, ui
    return ev.drop(columns="_stopp").assign(R=np.minimum(R, 10.0), pct=np.minimum(P, 1.0), dager=D, ut_i=U)


def _uke(idx):
    w = idx.to_period("W")
    return np.asarray(w != np.roll(w, -1)) | (np.arange(len(idx)) == len(idx) - 1)


def stopp_ref(ev):
    """K2-stoppreferanse: 40d = basebunn, VCP = siste kontraksjons bunn (kombineres med maks 7 %)."""
    return np.where(ev.type == "vcp", ev.siste_bunn, ev.base_lav).astype(float)
