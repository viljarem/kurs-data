# Viljars oppsett: 100 000 kr, 20 000 kr per handel (fast beløp eller 20 % av porteføljen), maks 3 eller 5 posisjoner,
# med/uten bytter. K2-signaler (40D+VCP), SMA50-exit, 7 % stopp. Kjør fra repo-roten med PYTHONPATH=.
import warnings; warnings.filterwarnings("ignore")
import pandas as pd
from backtest.k3dev import felles as F, data as D, portefolje as P
from backtest.k3dev.kjor_portefolje import signaler
alle = D.last("oslo"); kal = "OSEBX.OL"; data = D.aksjer(alle, "oslo"); data[kal] = alle[kal]; e = F.ev("oslo")
mb, mv = F.k2_maske(e)
s = signaler(e, lambda x: (mb | mv).reindex(x.index, fill_value=False)).assign(exit="sma50")
# prioritet som K2-simuleringen: 40D+VCP samme dag > 40D > VCP, så RS
typer = e[mb | mv].groupby(["ticker", "dato"]).type.agg(lambda x: set(x))
s["niva"] = [0 if len(typer[(t, d)]) == 2 else (1 if "40d" in typer[(t, d)] else 2) for t, d in zip(s.ticker, s.dato)]
V = {"1,25 % risiko, maks 5 (dagens backtest)": dict(maks_pos=5),
     "20 % av porteføljen, maks 5": dict(maks_pos=5, risiko=1, maks_andel=.20),
     "20 % av porteføljen, maks 3": dict(maks_pos=3, risiko=1, maks_andel=.20),
     "33 % av porteføljen, maks 3": dict(maks_pos=3, risiko=1, maks_andel=.33),
     "fast 20 000 kr, maks 5": dict(maks_pos=5, fast_belop=20_000),
     "fast 20 000 kr, maks 3": dict(maks_pos=3, fast_belop=20_000)}
ix = alle[kal].Close
rows = []
for n, kw in V.items():
    for byt in (False, True):
        H, A, E = P.kjor(data, s, start="2018-01-01", bytter=byt, kal=kal, kap0=100_000, **kw); k = P.nokkel(H, E, n)
        aar = {str(y): P.nokkel(*[x for i, x in enumerate(P.kjor(data, s, start=f"{y}-01-01", slutt=f"{y}-12-31", bytter=byt, kal=kal, kap0=100_000, **kw)) if i != 1], "")["avk"] * 100 for y in range(2018, 2027)}
        rows.append(dict(oppsett=n, bytter="ja" if byt else "nei", slutt_kr=round(k["slutt"]), cagr=((1 + k["avk"]) ** (252 / len(E)) - 1) * 100,
                         dd=k["maks_dd"] * 100, handler=k["handler"], bytter_n=k["bytter"], investert=k["snitt_investert"] * 100, **aar))
x = ix[ix.index >= "2018-01-01"]
rows.append(dict(oppsett="OSEBX", slutt_kr=round(100_000 * x.iloc[-1] / x.iloc[0]), cagr=((x.iloc[-1] / x.iloc[0]) ** (252 / len(x)) - 1) * 100,
                 dd=(x / x.cummax() - 1).min() * 100, **{str(y): (ix[str(y)].iloc[-1] / ix[str(y)].iloc[0] - 1) * 100 for y in range(2018, 2027)}))
t = pd.DataFrame(rows); pd.set_option("display.width", 300); print(t.round(1).to_string())
t.to_csv("/mnt/project-files/k3dev/k2_fast_storrelse.csv", index=False)
