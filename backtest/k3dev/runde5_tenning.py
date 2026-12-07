"""Runde 5A: «tenning» (episodisk pivot) + senere brudd, og Stockbee momentum burst. Oslo.
Tenning: dag med volum ≥ VT × snitt50 og close ≥ +CT % (kjent ved close). Senere brudd: close over 40d-high
innen 5–150 dager etter tenningen.
    PYTHONPATH=. python -m backtest.k3dev.runde5_tenning
"""
import warnings; warnings.filterwarnings("ignore")
import os
import numpy as np, pandas as pd
from .. import sweep
from . import felles as F, data as D, kandidater as K

UT = os.path.join(os.path.dirname(__file__), "resultater")


def legg_til_tenning(data, e, vt=8, ct=0.10, fra=5, til=150):
    ut = np.zeros(len(e), bool); dager = np.full(len(e), np.nan); maksvol = np.full(len(e), np.nan)
    for t, g in e.groupby("ticker", sort=False):
        d = data[t]; C = d.Close.to_numpy(); vr = (d.Volume / d.Vsnitt50).to_numpy()
        ten = (vr >= vt) & (C / np.roll(C, 1) - 1 >= ct)
        ti = np.flatnonzero(ten)
        pos = e.index.get_indexer(g.index)
        for p, i in zip(pos, g["i"].to_numpy()):
            k = ti[(ti <= i - fra) & (ti >= i - til)]
            if len(k):
                ut[p] = True; dager[p] = i - k[-1]; maksvol[p] = vr[k].max()
    return e.assign(tenning=ut, dager_siden=dager, tenning_vol=maksvol)


def burst_hendelser(data):
    rader = []
    for t, d in data.items():
        O, H, L, C, V = (d[k].to_numpy() for k in ("Open", "High", "Low", "Close", "Volume"))
        oms = d.Omsetning20.to_numpy(); tt = d.TT.to_numpy()
        r = C / np.roll(C, 1) - 1
        r1 = np.roll(r, 1)
        rng = (H - L) / C
        nr = rng < pd.Series(rng).rolling(20).mean().shift(1).to_numpy() * 1.0
        ok = (np.arange(len(C)) >= 252) & (oms >= sweep.MIN_OMSETNING) & (r >= 0.04) & (V > np.roll(V, 1)) \
             & (np.abs(r1) <= 0.02) & np.roll(nr, 1)
        for i in np.flatnonzero(ok):
            rader.append(dict(ticker=t, i=i, dato=d.index[i], stopp=L[i], tt=tt[i], pivot=C[i - 1], rs=d.RS.iloc[i],
                              volratio=V[i] / d.Vsnitt50.iloc[i]))
    e = pd.DataFrame(rader)
    e = e[e.dato.dt.year >= 2017].reset_index(drop=True)
    return e[~sweep.merk_datafeil(data, e)].reset_index(drop=True)


def stat(r):
    y = r.dato.dt.year
    return dict(n=len(r), R=r.R.mean(), R_17_22=r.R[y <= 2022].mean(), R_23=r.R[y > 2022].mean(), win=(r.R > 0).mean(),
                pct=r.pct.mean() * 100, dager=r.dager.median(), aar_pos=int((r.groupby(y).R.mean() > 0).sum()))


def main():
    data = D.aksjer(D.last("oslo"), "oslo"); e = F.ev("oslo")
    b = e[(e.type == "40d") & (e.n == 40) & (e.ext <= 0.05)]
    rows = []
    for vt, ct in ((5, .08), (8, .10), (10, .15)):
        x = legg_til_tenning(data, b, vt, ct)
        for filt, m in {"alle brudd": x.tt >= 0, "tenning": x.tenning, "tenning TT≥5": x.tenning & (x.tt >= 5),
                        "tenning TT≥5 RS≥90": x.tenning & (x.tt >= 5) & (x.rs >= 90),
                        "tenning TT≥5 ATR≤1": x.tenning & (x.tt >= 5) & (x.atr_kontr <= 1.0),
                        "tenning TT≥5 vol≤1": x.tenning & (x.tt >= 5) & (x.volratio <= 1.0),
                        "ingen tenning TT≥5": ~x.tenning & (x.tt >= 5)}.items():
            if filt == "alle brudd" and vt != 5: continue
            for xn, kw in {"SMA50": {}, "chand5": K.CH5}.items():
                r = F.kjor(data, x[m], **kw)
                rows.append(dict(tenning=f"vol≥{vt}x +{int(ct*100)}%", filter=filt, exit=xn, **stat(r)))
    # Stockbee momentum burst
    bu = burst_hendelser(data); bu["type"] = "40d"; bu["base_lav"] = bu.stopp; bu["siste_bunn"] = bu.stopp
    for filt, m in {"alle": bu.tt >= 0, "TT≥5": bu.tt >= 5}.items():
        for xn, kw in {"3 dager": dict(trail=None, tid_dager=3, tid_R=99), "5 dager": dict(trail=None, tid_dager=5, tid_R=99),
                       "EMA21": dict(trail="EMA21"), "SMA50": {}}.items():
            r = F.kjor(data, bu[m], stopp=bu[m].stopp.to_numpy(float), stopp_maks=0.08, **kw)
            rows.append(dict(tenning="Stockbee burst", filter=filt, exit=xn, **stat(r)))
    t = pd.DataFrame(rows); t.to_csv(f"{UT}/runde5_tenning_burst.csv", index=False)
    pd.set_option("display.width", 250); print(t.round(2).to_string())


if __name__ == "__main__":
    main()
