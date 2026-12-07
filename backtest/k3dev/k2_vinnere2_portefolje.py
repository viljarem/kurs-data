# Test av nye kjennetegn som regler i K2-porteføljen (Oslo 2018–26, maks 5, 1,25 %, uten bytter). Kjør fra repo-roten med PYTHONPATH=.
import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from backtest.k3dev import felles as F, data as D, portefolje as P
from backtest.k3dev.kjor_portefolje import signaler
from backtest.k3dev.k2_vinnere2 import egenskaper
alle = D.last("oslo"); kal = "OSEBX.OL"; data = D.aksjer(alle, "oslo"); data[kal] = alle[kal]; e = F.ev("oslo")
mb, mv = F.k2_maske(e)
ek = egenskaper(data, e[mb | mv].copy())
alder_ok = ek.trend_alder <= 390
base = signaler(e, lambda x: (mb | mv).reindex(x.index, fill_value=False)).assign(exit="sma50")
sen = signaler(e, lambda x: alder_ok.reindex(x.index, fill_value=False)).assign(exit="sma50")
V = {"K2": (base, {}),
     "ikke sen trend (SMA200 opp ≤ 390 d)": (sen, {}),
     "ikke kjøp ved gap > +1 %": (base, dict(maks_gap=0.01)),
     "selg dag 3 hvis close < pivot": (base, dict(dag3_pivot=True)),
     "selg dag 5 hvis close < inngang": (base, dict(tid_dag=5)),
     "sen trend + gap + dag 3": (sen, dict(maks_gap=0.01, dag3_pivot=True))}
rows = []
for n, (s, kw) in V.items():
    for a, z in (("2018-01-01", "2022-12-31"), ("2023-01-01", "2100-01-01"), ("2018-01-01", "2100-01-01")):
        H, A, E = P.kjor(data, s, start=a, slutt=z, bytter=False, kal=kal, **kw); k = P.nokkel(H, E, n)
        rows.append(dict(variant=n, periode=f"{a[:4]}–{z[:4] if z[0]=='2' and z<'2100' else '26'}",
                         cagr=((1 + k["avk"]) ** (252 / len(E)) - 1) * 100, dd=k["maks_dd"] * 100, handler=k["handler"],
                         snitt_R=k["snitt_R"], vinn=k["vinnrate"] * 100))
t = pd.DataFrame(rows); pd.set_option("display.width", 250)
print(t.pivot_table(index="variant", columns="periode", values=["cagr", "dd", "snitt_R"], sort=False).round(2).to_string())
t.to_csv("backtest/k3dev/resultater/k2_vinnere2_portefolje.csv", index=False)
