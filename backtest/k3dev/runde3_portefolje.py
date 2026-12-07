# Runde 3: portefølje Oslo – P3-varianter og K2+P3 kombinert (exit per signal).
#   PYTHONPATH=. python backtest/k3dev/runde3_portefolje.py
import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from backtest.k3dev import felles as F, data as D, portefolje as P, kandidater as K
from backtest.k3dev.kjor_portefolje import signaler
alle = D.last("oslo"); kal = "OSEBX.OL"; data = D.aksjer(alle, "oslo"); data[kal] = alle[kal]; e = F.ev("oslo")


def p3(e, ak=.9, cp=0, dag=1):
    return ((e.type == "40d") & (e.n == 40) & (e.ext <= .05) & (e.atr_kontr <= ak) & (e.volratio >= 1.4)
            & (e.tt >= 5) & (e.rs <= 90) & (e.close_pos >= cp) & (e.dag_avk <= dag))


def sig(m, ex, niva=0):
    s = signaler(e, m); s["exit"] = ex; s["niva"] = niva; return s


V = {
    "K2": sig(K.k2, "sma50"),
    "P3 (chand5)": sig(p3, "chand5"),
    "P3 chand6": sig(p3, "chand6"),
    "P5 = P3 + close høyt 0,75 + dag ≤6 %, chand6": sig(lambda e: p3(e, cp=.75, dag=.06), "chand6"),
    "P6 = P3 + dag ≤4 %, chand6": sig(lambda e: p3(e, dag=.04), "chand6"),
}
kp3 = V["P3 chand6"]; kk2 = V["K2"].copy(); kk2["niva"] = 1
komb = pd.concat([kp3, kk2[~kk2.set_index(["ticker", "dato"]).index.isin(kp3.set_index(["ticker", "dato"]).index)]])
V["K2 + P3 chand6 (P3 først)"] = komb
ix = alle[kal].Close
rows, aar_rows = [], []
for n, s in V.items():
    for a in ("2018-01-01", "2023-01-01"):
        for byt in (False, True):
            H, A, E = P.kjor(data, s, start=a, bytter=byt, kal=kal)
            k = P.nokkel(H, E, n)
            rows.append(dict(variant=n, fra=a[:4], bytter=byt, cagr=((1 + k["avk"]) ** (252 / len(E)) - 1) * 100,
                             dd=k["maks_dd"] * 100, handler=k["handler"], vinn=k["vinnrate"] * 100, inv=k["snitt_investert"] * 100))
    for y in range(2018, 2027):
        H, A, E = P.kjor(data, s, start=f"{y}-01-01", slutt=f"{y}-12-31", bytter=False, kal=kal)
        aar_rows.append(dict(variant=n, aar=y, avk=P.nokkel(H, E, n)["avk"] * 100))
t = pd.DataFrame(rows); pd.set_option("display.width", 250)
print(t.round(1).to_string())
a = pd.DataFrame(aar_rows).pivot(index="aar", columns="variant", values="avk")
a["OSEBX"] = [(ix[str(y)].iloc[-1] / ix[str(y)].iloc[0] - 1) * 100 for y in a.index]
print(a.round(1).to_string()); print(a.mean().round(1).to_string())
print("slår K2 antall år:", {c: int((a[c] > a["K2"]).sum()) for c in a.columns})
t.to_csv("backtest/k3dev/resultater/runde3_portefolje.csv", index=False); a.to_csv("backtest/k3dev/resultater/runde3_aar.csv")
