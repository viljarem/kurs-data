# K2 «spisset» med de få kjennetegnene som var like i 2017–22 og 2023–26. Kjør fra repo-roten med PYTHONPATH=.
import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from backtest.k3dev import felles as F, data as D, portefolje as P
from backtest.k3dev.kjor_portefolje import signaler
pd.set_option("display.width", 250)
for bors in ("oslo", "stockholm"):
    alle = D.last(bors); kal = D.INDEKS[bors]; data = D.aksjer(alle, bors); data[kal] = alle[kal]; e = F.ev(bors)
    mb, mv = F.k2_maske(e)
    V = {"K2": (mb, mv),
         "40D pivot ≥ 96 % av 52u-topp": (mb & (e.naer52 >= .96), mv),
         "opp/ned-volum ≤ 1,5 (begge)": (mb & (e.oppned <= 1.5), mv & (e.oppned <= 1.5)),
         "VCP volum ≤ 3×": (mb, mv & (e.volratio <= 3)),
         "Alle tre": (mb & (e.naer52 >= .96) & (e.oppned <= 1.5), mv & (e.oppned <= 1.5) & (e.volratio <= 3))}
    rows = []
    for n, (b, v) in V.items():
        r = F.kjor(data, e[b | v]); y = r.dato.dt.year
        row = dict(bors=bors, variant=n, n=len(r), R=r.R.mean(), R_17_22=r.R[y <= 2022].mean(), R_23=r.R[y > 2022].mean(),
                   win=(r.R > 0).mean(), aar_pos=int((r.groupby(y).R.mean() > 0).sum()))
        H, A, E = P.kjor(data, signaler(e, lambda x, m=(b | v): m.reindex(x.index, fill_value=False)).assign(exit="sma50"),
                         start="2018-01-01", bytter=False, kal=kal)
        k = P.nokkel(H, E, n); row.update(cagr=((1 + k["avk"]) ** (252 / len(E)) - 1) * 100, dd=k["maks_dd"] * 100)
        rows.append(row)
    print(pd.DataFrame(rows).round(2).to_string())
    pd.DataFrame(rows).to_csv(f"backtest/k3dev/resultater/k2_spisset_{bors}.csv", index=False)
