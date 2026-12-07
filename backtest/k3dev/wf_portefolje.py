"""Ærlig walk-forward av K2+P3-porteføljen (Oslo) + kontroll i Stockholm.
For hvert år Y (2020–2026) velges P3-parametrene KUN på 2017..Y−1 (runde-2-griddet, 40d n=40,
høyest nedre grense expR−SE, min 15 handler/år), og brukes på signaler i år Y. Én sammenhengende
portefølje 2020–2026 (maks 5 pos., 1,25 % risiko, uten bytter).
    PYTHONPATH=. python -m backtest.k3dev.wf_portefolje   (kjør optimaliser først)
"""
import warnings; warnings.filterwarnings("ignore")
import os
import numpy as np, pandas as pd
from .. import sweep
from . import felles as F, data as D, portefolje as P, kandidater as K
from .kjor_portefolje import signaler
from .optimaliser import EXITS

UT = os.path.join(os.path.dirname(__file__), "resultater")
TILLATT_EXIT = {0: "sma50", 4: "chand5", 5: "chand3"}   # exits porteføljesimuleringen støtter


def p3_maske(e, v):
    return ((e.type == "40d") & (e.n == 40) & (e.volratio >= v["volratio"]) & (e.tt >= v["tt"])
            & (e.close_pos >= v["close_pos"]) & (e.atr_kontr <= v["atr_kontr"]) & (e.ext <= v["ext"])
            & (e.sma50_pct <= v["sma50_pct"]) & (e.rs <= v["rs"]) & (e.dybde <= v["dybde"]))


def valg_per_aar(forste=2020, siste=2026, min_n_aar=15):
    st = np.load("/tmp/k3_opt_st.npy"); kombi = pd.read_pickle("/tmp/k3_opt_kombi.pkl")
    aar = np.arange(st.shape[1]) + 2016
    ok = (kombi.sett == 1) & kombi.exit.isin(list(TILLATT_EXIT))
    ut = {}
    for Y in range(forste, siste + 1):
        tr = sweep.oppsummer(st, (aar >= 2017) & (aar < Y))
        kk = pd.concat([kombi, tr], axis=1)[ok]
        kk = kk[kk.n >= min_n_aar * (Y - 2017)]
        ut[Y] = kk.loc[kk.lb.idxmax()].to_dict()
    return ut


def main():
    valg = valg_per_aar()
    for Y, v in valg.items():
        print(Y, {k: v[k] for k in ("volratio", "tt", "close_pos", "atr_kontr", "ext", "sma50_pct", "rs", "dybde")},
              TILLATT_EXIT[int(v["exit"])], f"tren expR {v['expR']:+.2f} n={v['n']:.0f}")
    alle = D.last("oslo"); kal = "OSEBX.OL"; data = D.aksjer(alle, "oslo"); data[kal] = alle[kal]; e = F.ev("oslo")
    k2 = signaler(e, K.k2); k2["exit"] = "sma50"; k2["niva"] = 1
    deler = []
    for Y, v in valg.items():
        s = signaler(e, lambda x: p3_maske(x, v)); s = s[s.dato.dt.year == Y]
        s["exit"] = TILLATT_EXIT[int(v["exit"])]; s["niva"] = 0; deler.append(s)
    p3wf = pd.concat(deler)
    komb = pd.concat([p3wf, k2[~k2.set_index(["ticker", "dato"]).index.isin(p3wf.set_index(["ticker", "dato"]).index)]])
    # fast P3 (valgt med hele perioden) til sammenligning
    pf = signaler(e, lambda x: p3_maske(x, dict(volratio=1.4, tt=5, close_pos=0, atr_kontr=.9, ext=.05, sma50_pct=9, rs=90, dybde=1)))
    pf["exit"] = "chand5"; pf["niva"] = 0
    kfast = pd.concat([pf, k2[~k2.set_index(["ticker", "dato"]).index.isin(pf.set_index(["ticker", "dato"]).index)]])
    ix = alle[kal].Close
    rader = []
    for navn, s in {"K2": k2, "P3 walk-forward": p3wf, "K2 + P3 walk-forward": komb, "K2 + P3 fast (tunet på alt)": kfast}.items():
        H, A, E = P.kjor(data, s, start="2020-01-01", bytter=False, kal=kal)
        k = P.nokkel(H, E, navn)
        aar = {str(y): P.nokkel(*[x for i, x in enumerate(P.kjor(data, s, start=f"{y}-01-01", slutt=f"{y}-12-31", bytter=False, kal=kal)) if i != 1], "")["avk"] * 100 for y in range(2020, 2027)}
        rader.append(dict(variant=navn, cagr=((1 + k["avk"]) ** (252 / len(E)) - 1) * 100, dd=k["maks_dd"] * 100,
                          handler=k["handler"], vinn=k["vinnrate"] * 100, **aar))
    x = ix[ix.index >= "2020-01-01"]
    rader.append(dict(variant="OSEBX", cagr=((x.iloc[-1] / x.iloc[0]) ** (252 / len(x)) - 1) * 100, dd=(x / x.cummax() - 1).min() * 100,
                      **{str(y): (ix[str(y)].iloc[-1] / ix[str(y)].iloc[0] - 1) * 100 for y in range(2020, 2027)}))
    t = pd.DataFrame(rader); t.to_csv(f"{UT}/wf_portefolje_oslo.csv", index=False)
    pd.set_option("display.width", 250); print(t.round(1).to_string())

    # Kontroll: Stockholm med fast K2 + P3 (ingen tuning der)
    alle = D.last("stockholm"); kal = "^OMXSPI"; data = D.aksjer(alle, "stockholm"); data[kal] = alle[kal]; e = F.ev("stockholm")
    k2 = signaler(e, K.k2); k2["exit"] = "sma50"; k2["niva"] = 1
    pf = signaler(e, lambda x: p3_maske(x, dict(volratio=1.4, tt=5, close_pos=0, atr_kontr=.9, ext=.05, sma50_pct=9, rs=90, dybde=1)))
    pf["exit"] = "chand5"; pf["niva"] = 0
    kfast = pd.concat([pf, k2[~k2.set_index(["ticker", "dato"]).index.isin(pf.set_index(["ticker", "dato"]).index)]])
    ix = alle[kal].Close; rs = []
    for navn, s in {"K2": k2, "P3": pf, "K2 + P3": kfast}.items():
        r = F.kjor(data, e[K.k2(e)] if navn == "K2" else e[p3_maske(e, dict(volratio=1.4, tt=5, close_pos=0, atr_kontr=.9, ext=.05, sma50_pct=9, rs=90, dybde=1))],
                   **({} if navn == "K2" else K.CH5)) if navn != "K2 + P3" else None
        for a in ("2018-01-01", "2020-01-01"):
            H, A, E = P.kjor(data, s, start=a, bytter=False, kal=kal); k = P.nokkel(H, E, navn)
            rs.append(dict(variant=navn, fra=a[:4], cagr=((1 + k["avk"]) ** (252 / len(E)) - 1) * 100, dd=k["maks_dd"] * 100,
                           handler=k["handler"], R_per_handel=None if r is None else r.R.mean()))
    for a in ("2018-01-01", "2020-01-01"):
        x = ix[ix.index >= a]; rs.append(dict(variant="OMXSPI", fra=a[:4], cagr=((x.iloc[-1] / x.iloc[0]) ** (252 / len(x)) - 1) * 100, dd=(x / x.cummax() - 1).min() * 100))
    t = pd.DataFrame(rs); t.to_csv(f"{UT}/kontroll_stockholm.csv", index=False); print(t.round(2).to_string())


if __name__ == "__main__":
    main()
