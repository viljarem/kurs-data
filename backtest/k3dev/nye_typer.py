"""Runde 4: nye inngangstyper (Oslo). Alt kjent ved close dag i, kjøp åpning i+1.
  gap   : gap opp ≥ g % fra gårsdagens high, volum ≥ v×, close i øvre halvdel. Stopp = dagens low.
  pull  : sterk trend (TT=7), lav siste 5 d berørte EMA21 (≤ 1 %), i dag close > EMA10 og > gårsdagens high. Stopp = 5-d low.
  power : +X % siste 40 d, deretter 10-d flagg ≤ 15 % dybde, brudd over flaggtopp. Stopp = flaggbunn.
    PYTHONPATH=. python -m backtest.k3dev.nye_typer
"""
import warnings; warnings.filterwarnings("ignore")
import os
import numpy as np, pandas as pd
from .. import sweep
from . import felles as F, data as D, sim as S, kandidater as K


def hendelser(data):
    rader = []
    for t, d in data.items():
        O, H, L, C, V = (d[k].to_numpy() for k in ("Open", "High", "Low", "Close", "Volume"))
        vs, tt, oms = d.Vsnitt50.to_numpy(), d.TT.to_numpy(), d.Omsetning20.to_numpy()
        e10, e21, rs = d.EMA10.to_numpy(), d.EMA21.to_numpy(), d.RS.to_numpy()
        n = len(C)
        idx = np.arange(n)
        ok = (idx >= 252) & (oms >= sweep.MIN_OMSETNING)
        vr = V / np.where(vs > 0, vs, np.nan)
        cp = (C - L) / np.maximum(H - L, 1e-12)
        # gap
        Hp = np.roll(H, 1)
        gap = O / Hp - 1
        for i in np.flatnonzero(ok & (gap >= 0.02) & (vr >= 2) & (cp >= 0.5)):
            rader.append(dict(ticker=t, kind="gap", i=i, stopp=L[i], gap=gap[i], vr=vr[i], tt=tt[i], rs=rs[i], pivot=Hp[i]))
        # pullback
        l5 = pd.Series(L).rolling(5).min().to_numpy()
        e21min = pd.Series(e21).rolling(5).min().to_numpy()
        pb = ok & (tt == 7) & (l5 <= e21min * 1.01) & (C > e10) & (C > Hp) & (np.roll(C, 1) <= np.roll(e10, 1))
        for i in np.flatnonzero(pb):
            rader.append(dict(ticker=t, kind="pull", i=i, stopp=l5[i], gap=np.nan, vr=vr[i], tt=tt[i], rs=rs[i], pivot=Hp[i]))
        # power play
        h10 = pd.Series(H).rolling(10).max().shift(1).to_numpy()
        l10 = pd.Series(L).rolling(10).min().shift(1).to_numpy()
        opp = h10 / pd.Series(C).shift(50).to_numpy() - 1
        pp = ok & (opp >= 0.5) & ((h10 - l10) / h10 <= 0.15) & (C > h10) & (np.roll(C, 1) <= np.roll(h10, 1))
        for i in np.flatnonzero(pp):
            rader.append(dict(ticker=t, kind="power", i=i, stopp=l10[i], gap=opp[i], vr=vr[i], tt=tt[i], rs=rs[i], pivot=h10[i]))
    e = pd.DataFrame(rader)
    e["dato"] = [data[t].index[i] for t, i in zip(e.ticker, e.i)]
    e = e[e.dato.dt.year >= 2017].reset_index(drop=True)
    e = e[~sweep.merk_datafeil(data, e)].reset_index(drop=True)
    return e


def main():
    data = D.aksjer(D.last("oslo"), "oslo")
    e = hendelser(data)
    e["type"] = "40d"; e["base_lav"] = e.stopp; e["siste_bunn"] = e.stopp
    rows = []
    exits = {"SMA50 7%": dict(), "chand5": K.CH5, "EMA21": dict(trail="EMA21"), "chand3": dict(trail=None, chand=3)}
    for kind in ("gap", "pull", "power"):
        for filt, m in {"alle": lambda x: x.tt >= 0, "TT≥5": lambda x: x.tt >= 5, "TT≥5 RS≤90": lambda x: (x.tt >= 5) & (x.rs <= 90),
                        "vol≥3": lambda x: x.vr >= 3}.items():
            s = e[(e.kind == kind) & m(e)]
            for xn, kw in exits.items():
                r = F.kjor(data, s, stopp=s.stopp.to_numpy(float), **kw)
                y = r.dato.dt.year
                rows.append(dict(type=kind, filter=filt, exit=xn, n=len(r), R=r.R.mean(), R_17_22=r.R[y <= 2022].mean(),
                                 R_23=r.R[y > 2022].mean(), win=(r.R > 0).mean(), pct=r.pct.mean() * 100,
                                 aar_pos=int((r.groupby(y).R.mean() > 0).sum())))
    t = pd.DataFrame(rows); pd.set_option("display.width", 250)
    print(t.round(2).to_string())
    t.to_csv(os.path.join(os.path.dirname(__file__), "resultater", "runde4_nye_typer.csv"), index=False)
    e.to_pickle("/tmp/k3_nye.pkl")


if __name__ == "__main__":
    main()
