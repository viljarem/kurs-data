# Runde 4: posisjonsstørrelse etter signalkvalitet (P3 høyere risiko enn K2). Oslo.
import warnings; warnings.filterwarnings("ignore")
import pandas as pd
from backtest.k3dev import felles as F, data as D, portefolje as P, kandidater as K
from backtest.k3dev.kjor_portefolje import signaler
from backtest.k3dev.wf_portefolje import p3_maske
alle = D.last("oslo"); kal = "OSEBX.OL"; data = D.aksjer(alle, "oslo"); data[kal] = alle[kal]; e = F.ev("oslo")
k2 = signaler(e, K.k2); k2["exit"] = "sma50"; k2["niva"] = 1
pf = signaler(e, lambda x: p3_maske(x, dict(volratio=1.4, tt=5, close_pos=0, atr_kontr=.9, ext=.05, sma50_pct=9, rs=90, dybde=1)))
pf["exit"] = "chand5"; pf["niva"] = 0
rows = []
for rp3, rk2, andel in [(.0125, .0125, .25), (.02, .01, .25), (.02, .0125, .30), (.025, .01, .35), (.015, .0075, .25)]:
    a, b = pf.assign(risiko=rp3), k2.assign(risiko=rk2)
    s = pd.concat([a, b[~b.set_index(["ticker", "dato"]).index.isin(a.set_index(["ticker", "dato"]).index)]])
    H, A, E = P.kjor(data, s, start="2018-01-01", bytter=False, kal=kal, maks_andel=andel); k = P.nokkel(H, E, "")
    aar = {str(y): P.nokkel(*[x for i, x in enumerate(P.kjor(data, s, start=f"{y}-01-01", slutt=f"{y}-12-31", bytter=False, kal=kal, maks_andel=andel)) if i != 1], "")["avk"] * 100 for y in range(2018, 2027)}
    rows.append(dict(risiko_P3=rp3, risiko_K2=rk2, maks_andel=andel, cagr=((1 + k["avk"]) ** (252 / len(E)) - 1) * 100, dd=k["maks_dd"] * 100, **aar))
t = pd.DataFrame(rows); pd.set_option("display.width", 250); print(t.round(1).to_string())
t.to_csv("backtest/k3dev/resultater/runde4_storrelse.csv", index=False)
