# Runde 5B: exit-modeller i portefølje (Oslo 2018–26, maks 5 pos, 1,25 %, uten bytter). Kjør fra repo-roten med PYTHONPATH=.
import warnings; warnings.filterwarnings("ignore")
import pandas as pd
from backtest.k3dev import felles as F, data as D, portefolje as P, kandidater as K
from backtest.k3dev.kjor_portefolje import signaler
from backtest.k3dev.wf_portefolje import p3_maske
alle = D.last("oslo"); kal = "OSEBX.OL"; data = D.aksjer(alle, "oslo"); data[kal] = alle[kal]; e = F.ev("oslo")
k2 = signaler(e, K.k2); k2["niva"] = 1
pf = signaler(e, lambda x: p3_maske(x, dict(volratio=1.4, tt=5, close_pos=0, atr_kontr=.9, ext=.05, sma50_pct=9, rs=90, dybde=1))); pf["niva"] = 0
def komb(ek2, ep3):
    a, b = pf.assign(exit=ep3), k2.assign(exit=ek2)
    return pd.concat([a, b[~b.set_index(["ticker", "dato"]).index.isin(a.set_index(["ticker", "dato"]).index)]])
V = {"K2 alene (SMA50)": k2.assign(exit="sma50"),
     "K2 alene chand6>3@5": k2.assign(exit="chand6>3@5"),
     "K2+P3 i dag (SMA50 / chand5)": komb("sma50", "chand5"),
     "K2+P3 begge chand5": komb("chand5", "chand5"),
     "K2+P3 begge chand6>3@5": komb("chand6>3@5", "chand6>3@5"),
     "K2+P3 begge chand8": komb("chand8", "chand8"),
     "K2+P3 SMA50 / chand6>3@5": komb("sma50", "chand6>3@5")}
rows = []
for n, s in V.items():
    H, A, E = P.kjor(data, s, start="2018-01-01", bytter=False, kal=kal); k = P.nokkel(H, E, n)
    aar = {str(y): P.nokkel(*[x for i, x in enumerate(P.kjor(data, s, start=f"{y}-01-01", slutt=f"{y}-12-31", bytter=False, kal=kal)) if i != 1], "")["avk"] * 100 for y in range(2018, 2027)}
    rows.append(dict(variant=n, cagr=((1 + k["avk"]) ** (252 / len(E)) - 1) * 100, dd=k["maks_dd"] * 100, handler=k["handler"], **aar))
t = pd.DataFrame(rows); pd.set_option("display.width", 250); print(t.round(1).to_string())
t.to_csv("backtest/k3dev/resultater/runde5_exit_portefolje.csv", index=False)
