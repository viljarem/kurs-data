# Runde 5C-2: «gruppebevegelse» – andel av andre aksjer i samme klynge som har nådd 40d-high siste 10 dager. Kjør fra repo-roten med PYTHONPATH=.
import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from backtest.k3dev import felles as F, data as D, kandidater as K, sektor as S
from backtest.k3dev.wf_portefolje import p3_maske
data = D.aksjer(D.last("oslo"), "oslo"); e = pd.read_pickle("/tmp/k3_ev_sektor.pkl")
kl = S.klynger(data)
c = pd.DataFrame({t: d.Close for t, d in data.items()}); h = pd.DataFrame({t: d.High for t, d in data.items()})
ny = (c > h.rolling(40).max().shift(1)).astype(float).rolling(10).max()
andel = pd.DataFrame(np.nan, index=c.index, columns=c.columns)
for Y, lab in kl.items():
    sub = ny.loc[str(Y), lab.index]
    for k, g in lab.groupby(lab):
        cols = list(g.index)
        if len(cols) < 3: continue
        s = sub[cols].sum(axis=1)
        for t in cols:
            andel.loc[sub.index, t] = (s - sub[t]) / (len(cols) - 1)
e["gruppe"] = [andel.at[d, t] if t in andel.columns else np.nan for t, d in zip(e.ticker, e.dato)]
rows = []
for sn, (m, kw) in {"K2": (K.k2(e), {}), "P3": (p3_maske(e, dict(volratio=1.4, tt=5, close_pos=0, atr_kontr=.9, ext=.05, sma50_pct=9, rs=90, dybde=1)), K.CH5),
                    "Bred 40d TT≥5": ((e.type == "40d") & (e.n == 40) & (e.ext <= .05) & (e.tt >= 5), K.CH5)}.items():
    r = F.kjor(data, e[m], **kw)
    r["g"] = pd.cut(r.gruppe, [-0.01, 0.0, 0.25, 1.0], labels=["alene", "noen", "mange (>25 %)"])
    for g, x in r.groupby("g", observed=True):
        yy = x.dato.dt.year
        rows.append(dict(sett=sn, gruppe=g, n=len(x), R=x.R.mean(), R_17_22=x.R[yy <= 2022].mean(), R_23=x.R[yy > 2022].mean(),
                         win=(x.R > 0).mean(), aar_pos=int((x.groupby(yy).R.mean() > 0).sum())))
t = pd.DataFrame(rows); pd.set_option("display.width", 250); print(t.round(2).to_string())
t.to_csv("backtest/k3dev/resultater/runde5_gruppe.csv", index=False)
