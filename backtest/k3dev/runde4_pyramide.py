# Runde 4: pyramidering i K2+P3 (Oslo). Legg til andel av opprinnelig posisjon når close ≥ inn + X·R,
# stopp for hele posisjonen flyttes til inngang. PYTHONPATH=. python backtest/k3dev/runde4_pyramide.py
import warnings; warnings.filterwarnings("ignore")
import pandas as pd
from backtest.k3dev import felles as F, data as D, portefolje as P, kandidater as K
from backtest.k3dev.kjor_portefolje import signaler
from backtest.k3dev.wf_portefolje import p3_maske
alle = D.last("oslo"); kal = "OSEBX.OL"; data = D.aksjer(alle, "oslo"); data[kal] = alle[kal]; e = F.ev("oslo")
k2 = signaler(e, K.k2); k2["exit"] = "sma50"; k2["niva"] = 1
pf = signaler(e, lambda x: p3_maske(x, dict(volratio=1.4, tt=5, close_pos=0, atr_kontr=.9, ext=.05, sma50_pct=9, rs=90, dybde=1)))
pf["exit"] = "chand5"; pf["niva"] = 0
komb = pd.concat([pf, k2[~k2.set_index(["ticker", "dato"]).index.isin(pf.set_index(["ticker", "dato"]).index)]])
rows = []
for navn, s in {"K2": k2, "K2+P3": komb}.items():
    for pyr in (0, 1.0, 1.5, 2.0, 3.0):
        for andel in ((0.5,) if pyr == 0 else (0.5, 1.0)):
            H, A, E = P.kjor(data, s, start="2018-01-01", bytter=False, kal=kal, pyramide=pyr, pyr_andel=andel)
            k = P.nokkel(H, E, navn)
            aar = {str(y): P.nokkel(*[x for i, x in enumerate(P.kjor(data, s, start=f"{y}-01-01", slutt=f"{y}-12-31", bytter=False, kal=kal, pyramide=pyr, pyr_andel=andel)) if i != 1], "")["avk"] * 100 for y in range(2018, 2027)}
            rows.append(dict(variant=navn, pyr_R=pyr, andel=andel, cagr=((1 + k["avk"]) ** (252 / len(E)) - 1) * 100, dd=k["maks_dd"] * 100, **aar))
t = pd.DataFrame(rows); pd.set_option("display.width", 250); print(t.round(1).to_string())
t.to_csv("backtest/k3dev/resultater/runde4_pyramide.csv", index=False)
