"""Runde 5C: datadrevne «sektorer» (Oslo). Hvert år Y grupperes aksjene etter korrelasjon i daglige
avkastninger de to foregående årene (hierarkisk klynging, ingen framtidsdata). Sektormomentum på dag t =
snitt 63-d avkastning for de andre aksjene i klyngen; rangert mot de andre klyngene (0–1).
    PYTHONPATH=. python -m backtest.k3dev.sektor
"""
import warnings; warnings.filterwarnings("ignore")
import os
import numpy as np, pandas as pd
from scipy.cluster.hierarchy import linkage, fcluster
from scipy.spatial.distance import squareform
from . import felles as F, data as D, kandidater as K
from .wf_portefolje import p3_maske

UT = os.path.join(os.path.dirname(__file__), "resultater")


def klynger(data, k=12):
    c = pd.DataFrame({t: d.Close for t, d in data.items()})
    oms = pd.DataFrame({t: d.Omsetning20 for t, d in data.items()})
    r = np.log(c / c.shift()).clip(-0.3, 0.3)
    ut = {}
    for Y in range(2018, 2027):
        v = r.loc[f"{Y-2}-01-01":f"{Y-1}-12-31"]
        ok = (v.notna().sum() >= 200) & (oms.loc[f"{Y-1}-01-01":f"{Y-1}-12-31"].median() >= 300_000)
        v = v.loc[:, ok]
        kor = v.corr(min_periods=150).fillna(0).to_numpy().copy()
        np.fill_diagonal(kor, 1)
        dist = np.sqrt(np.clip(2 * (1 - kor), 0, 4))
        lab = fcluster(linkage(squareform(dist, checks=False), "ward"), k, "maxclust")
        ut[Y] = pd.Series(lab, index=v.columns)
    return ut


def sektor_momentum(data, kl):
    c = pd.DataFrame({t: d.Close for t, d in data.items()})
    a63 = c / c.shift(63) - 1
    rang = pd.DataFrame(np.nan, index=c.index, columns=c.columns)
    sek = pd.DataFrame(np.nan, index=c.index, columns=c.columns)
    for Y, lab in kl.items():
        rows = a63.loc[str(Y)]
        if rows.empty: continue
        sub = rows[lab.index]
        g = sub.T.groupby(lab).mean().T            # dato × klynge
        n = sub.T.groupby(lab).count().T
        for t in lab.index:
            kk = lab[t]
            # snitt for de andre i klyngen
            andre = (g[kk] * n[kk] - sub[t].fillna(0)) / (n[kk] - sub[t].notna().astype(int)).replace(0, np.nan)
            sek.loc[sub.index, t] = andre
        gr = g.where(n >= 3).rank(axis=1, pct=True)
        for t in lab.index:
            rang.loc[sub.index, t] = gr[lab[t]].to_numpy()
    return sek, rang


def main():
    data = D.aksjer(D.last("oslo"), "oslo"); e = F.ev("oslo")
    kl = klynger(data)
    for Y in (2020, 2026):
        print(Y, {k: list(v.index.str.replace(".OL", ""))[:8] for k, v in kl[Y].groupby(kl[Y]) if len(v) >= 4})
    sek, rang = sektor_momentum(data, kl)
    e["sek_mom"] = [sek.at[d, t] if t in sek.columns else np.nan for t, d in zip(e.ticker, e.dato)]
    e["sek_rang"] = [rang.at[d, t] if t in rang.columns else np.nan for t, d in zip(e.ticker, e.dato)]
    e.to_pickle("/tmp/k3_ev_sektor.pkl")
    pd.set_option("display.width", 250)
    rows = []
    sett = {"K2": (K.k2(e), {}), "P3": (p3_maske(e, dict(volratio=1.4, tt=5, close_pos=0, atr_kontr=.9, ext=.05, sma50_pct=9, rs=90, dybde=1)), K.CH5),
            "Bred 40d TT≥5": ((e.type == "40d") & (e.n == 40) & (e.ext <= .05) & (e.tt >= 5), K.CH5)}
    for sn, (m, kw) in sett.items():
        r = F.kjor(data, e[m], **kw); y = r.dato.dt.year
        r["g"] = pd.cut(r.sek_rang, [0, .34, .67, 1.0], labels=["svak sektor", "middels", "sterk sektor"])
        for g, x in r.groupby("g", observed=True):
            yy = x.dato.dt.year
            rows.append(dict(sett=sn, sektor=g, n=len(x), R=x.R.mean(), R_17_22=x.R[yy <= 2022].mean(), R_23=x.R[yy > 2022].mean(),
                             win=(x.R > 0).mean(), aar_pos=int((x.groupby(yy).R.mean() > 0).sum())))
        rows.append(dict(sett=sn, sektor="mangler", n=int(r.sek_rang.isna().sum())))
    t = pd.DataFrame(rows); t.to_csv(f"{UT}/runde5_sektor.csv", index=False); print(t.round(2).to_string())


if __name__ == "__main__":
    main()
