"""
lavvolum_brudd.py – hva skjer med K2-brudd som mangler volum på bruddagen?

Et lavvolumbrudd (LV) = alle K2-krav oppfylt på bruddagen (dag 0), bortsett fra volumet:
  40D: volum < 3,0 × snitt50,  VCP: volum < 1,4 × snitt50.
For hvert LV-brudd følges dag 1..10:
  * «sent volum» dag k = første dag med volum ≥ terskel × snitt50 (snittet fra bruddagen),
    close fortsatt over pivot og maks 3 % over (K2-grensen).
  * «falt under» = close under pivot før det kom sent volum.
Handler simuleres som Pine-grafen: kjøp på close, stopp = max(basebunn, kjøp × 0,93),
stopp intradag, salg neste åpning etter close < SMA50. Kost 0,3 %. R kappet +10.

Kjør fra repo-roten:  python -m backtest.skript.lavvolum_brudd   (skriver backtest/resultater/lavvolum_*.csv)
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from numba import njit

from backtest import evaluer, forbered, signaler
from backtest.sweep import merk_datafeil

TERSKEL = {"40D": 3.0, "VCP": 1.4}
MAKS_DAGER = 10


@njit(cache=True)
def _sim_close(o, l, c, ma, inn_i, base, sp, kost):
    m = len(inn_i); n = len(c)
    R = np.full(m, np.nan); P = np.full(m, np.nan); U = np.full(m, -1)
    for e in range(m):
        i = inn_i[e]
        if i < 0 or i >= n:
            continue
        inn = c[i]; stop = max(base[e], inn * (1 - sp))
        if not inn > stop:
            continue
        j = i + 1; ut = np.nan
        if j >= n:
            continue
        while True:
            if l[j] <= stop:
                ut = min(o[j], stop); break
            if c[j] < ma[j]:
                if j + 1 < n:
                    ut = o[j + 1]; j += 1
                else:
                    ut = c[j]
                break
            if j - i >= 250 or j + 1 >= n:
                ut = c[j]; break
            j += 1
        P[e] = ut / inn - 1 - kost; R[e] = P[e] * inn / (inn - stop); U[e] = j
    return R, P, U


def hendelser(data):
    b = signaler.brudd_hendelser(data, vinduer=(40,))
    v = signaler.vcp_hendelser(data)
    b = b[(b.dybde <= .20) & (b.ext <= .03) & (b.tt >= 6) & (b.omsetning >= 5e5)].assign(type="40D")
    v = v[(v.siste_dyp <= .10) & (v.ext <= .03) & (v.tt >= 6) & (v.omsetning >= 5e5)]
    v = v.assign(type="VCP", base_lav=v.siste_bunn)
    ev = pd.concat([b, v], ignore_index=True)
    ev = ev[ev.dato.dt.year >= 2017]
    ev = ev[~merk_datafeil(data, ev)]
    ev["terskel"] = ev.type.map(TERSKEL)
    ev["lv"] = ev.volratio.fillna(0) < ev.terskel
    return ev.reset_index(drop=True)


def folg(data, ev):
    """Legger til sent-volum-dag (k), falt-under-dag og utfall for kjøp dag 0 og dag k."""
    ut = []
    for t, g in ev.groupby("ticker", sort=False):
        d = data[t]
        o, l, c, v = (d[k].to_numpy() for k in ("Open", "Low", "Close", "Volume"))
        vs = d.Vsnitt50.to_numpy(); ma = d.SMA50.to_numpy(); n = len(c)
        i0 = g.i.to_numpy(); piv = g["pivot"].to_numpy(); thr = g.terskel.to_numpy()
        k_vol = np.full(len(g), -1); k_fall = np.full(len(g), -1)
        k_vol_fri = np.full(len(g), -1)   # sent volum uten krav til close (bare info)
        maxvr = np.full(len(g), np.nan)
        for e in range(len(g)):
            i = i0[e]; best = 0.0
            for k in range(1, MAKS_DAGER + 1):
                j = i + k
                if j >= n:
                    break
                vr = v[j] / vs[i] if vs[i] > 0 else 0.0
                best = max(best, vr)
                if k_vol_fri[e] < 0 and vr >= thr[e]:
                    k_vol_fri[e] = k
                if c[j] < piv[e]:
                    k_fall[e] = k; break
                if vr >= thr[e] and c[j] <= piv[e] * 1.03:
                    k_vol[e] = k; break
            maxvr[e] = best
        R0, P0, U0 = _sim_close(o, l, c, ma, i0.astype(np.int64), g.base_lav.to_numpy(float), .07, .003)
        ik = np.where(k_vol > 0, i0 + k_vol, -1).astype(np.int64)
        Rk, Pk, Uk = _sim_close(o, l, c, ma, ik, g.base_lav.to_numpy(float), .07, .003)
        ut.append(pd.DataFrame(dict(k_vol=k_vol, k_fall=k_fall, k_vol_fri=k_vol_fri, maxvr10=maxvr,
                                    R0=R0, P0=P0, U0=U0, Rk=Rk, Pk=Pk, Uk=Uk), index=g.index))
    ev = ev.join(pd.concat(ut))
    for r in ("R0", "Rk"):
        ev[r] = ev[r].clip(upper=10)
    return ev


def stat(x, R="R0", U="U0", inn="i"):
    x = x.dropna(subset=[R])
    if len(x) == 0:
        return pd.Series(dict(n=0))
    y = evaluer.en_posisjon_per_ticker(x.assign(R=x[R], ut_i=x[U], i=x[inn]))
    return pd.Series(dict(n=len(y), vinn=(y.R > 0).mean() * 100, snittR=y.R.mean(), medR=y.R.median(),
                          IS=y[y.dato.dt.year <= 2022].R.mean(), OOS=y[y.dato.dt.year > 2022].R.mean()))


def main():
    data = forbered.forbered(forbered.last_priser().query("Volume > 0"))
    data = {t: d for t, d in data.items() if t != "OSEBX.OL"}
    ev = folg(data, hendelser(data))
    ev.to_parquet("/tmp/lavvolum_ev.parquet")
    pd.set_option("display.width", 200)
    rad = {}
    for typ, thr in TERSKEL.items():
        e = ev[ev.type == typ]; lv = e[e.lv]
        rad[(typ, "K2 fullt brudd, kjøp dag 0")] = stat(e[~e.lv])
        rad[(typ, "LV, kjøp dag 0 (alle)")] = stat(lv)
        for lo, hi in ((thr * .8, thr), (thr * .6, thr * .8), (0, thr * .6)):
            rad[(typ, f"LV dag 0, vol {lo:.2f}–{hi:.2f}×")] = stat(lv[(lv.volratio >= lo) & (lv.volratio < hi)])
        sen = lv[lv.k_vol > 0]
        sen = sen.assign(ik=sen.i + sen.k_vol)
        rad[(typ, "LV + sent volum d1–10, kjøp den dagen")] = stat(sen, "Rk", "Uk", "ik")
        for a, b in ((1, 5), (1, 1), (2, 2), (3, 5), (6, 10)):
            s = sen[(sen.k_vol >= a) & (sen.k_vol <= b)]
            rad[(typ, f"  sent volum dag {a}–{b}")] = stat(s, "Rk", "Uk", "ik")
        rad[(typ, "LV uten sent volum, kjøp dag 0")] = stat(lv[lv.k_vol < 0])
    res = pd.DataFrame(rad).T.round(2)
    print(res.to_string())
    res.to_csv("backtest/resultater/lavvolum_utfall.csv")

    # Hvor ofte kommer volumet, og hvor ofte faller de under pivot først (kumulativt per dag)
    fr = []
    for typ in TERSKEL:
        lv = ev[(ev.type == typ) & ev.lv]
        for k in range(1, MAKS_DAGER + 1):
            fr.append(dict(type=typ, dag=k, n=len(lv),
                           sent_volum_pct=((lv.k_vol > 0) & (lv.k_vol <= k)).mean() * 100,
                           falt_under_pct=((lv.k_fall > 0) & (lv.k_fall <= k)).mean() * 100))
    fr = pd.DataFrame(fr).round(1)
    print(fr.pivot(index="dag", columns="type", values=["sent_volum_pct", "falt_under_pct"]).to_string())
    fr.to_csv("backtest/resultater/lavvolum_frekvens.csv", index=False)


if __name__ == "__main__":
    main()
