"""Test: AksjeJournal-pivot (siste svingtopp) i stedet for 40-dagers topp i K2-40D og P3. Oslo.
Svingtopp på dag j: High[j] >= høyeste High de 10 foregående dagene, og blir ikke overgått de 5 neste dagene.
Toppen er først KJENT på dag j+5 (ingen framtidsdata). Pivot på dag t = siste kjente svingtopp som ikke er brutt ennå.
Pivoten droppes hvis basen (laveste Low siden toppen) er dypere enn 35 % eller toppen er eldre enn 252 dager.
Brudd: close[t] > pivot(t−1) og close[t−1] <= pivot(t−1).
    PYTHONPATH=. python -m backtest.k3dev.svingpivot
"""
import warnings; warnings.filterwarnings("ignore")
import os
import numpy as np, pandas as pd
from .. import signaler, sweep
from . import felles as F, data as D, hendelser as Hd, kandidater as K, portefolje as P
from .kjor_portefolje import signaler as sigs

UT = os.path.join(os.path.dirname(__file__), "resultater")


def sving_brudd(data, foran=10, etter=5, maks_dyp=0.35, maks_alder=252):
    rader = []
    for t, d in data.items():
        H, L, C = d.High.to_numpy(), d.Low.to_numpy(), d.Close.to_numpy()
        n = len(C)
        piv = np.full(n, np.nan); blav = np.full(n, np.nan)
        aktiv = None   # (j, høyde)
        for k in range(foran + etter, n):
            j = k - etter                     # kandidat som blir bekreftet i dag
            if H[j] >= H[j - foran:j].max() and H[j] > H[j + 1:k + 1].max():
                aktiv = j
            if aktiv is not None:
                p = H[aktiv]; lav = L[aktiv:k + 1].min()
                if C[k] > p or k - aktiv > maks_alder or (p - lav) / p > maks_dyp:
                    # brutt (registreres under) eller ugyldig: pivot for dag k er fortsatt p hvis brudd i dag
                    piv[k] = p if C[k] > p and k - aktiv <= maks_alder and (p - lav) / p <= maks_dyp else np.nan
                    blav[k] = lav
                    aktiv = None
                else:
                    piv[k] = p; blav[k] = lav
        pf = np.roll(piv, 1); bf = np.roll(blav, 1)
        ok = np.zeros(n, bool)
        ok[1:] = np.isfinite(pf[1:]) & (C[:-1] <= pf[1:]) & (C[1:] > pf[1:])
        i = np.flatnonzero(ok)
        if len(i) == 0: continue
        rad = pd.DataFrame({"ticker": t, "type": "40d", "n": 40, "i": i, "dato": d.index[i], "pivot": pf[i],
                            "base_lav": bf[i], "dybde": (pf[i] - bf[i]) / pf[i], "ext": C[i] / pf[i] - 1,
                            **signaler._felles(d, i)})
        rader.append(rad)
    e = pd.concat(rader, ignore_index=True)
    e = e[(e.i >= 252) & (e.omsetning >= sweep.MIN_OMSETNING) & (e.dato.dt.year >= 2017)].reset_index(drop=True)
    e = e[~sweep.merk_datafeil(data, e)].reset_index(drop=True)
    e["siste_bunn"] = e.base_lav
    return Hd._ekstra(data, e)


def k2_40d(e):
    return (e.volratio >= 3) & (e.dybde <= .2) & (e.ext <= .03) & (e.tt >= 6)


def p3(e):
    return (e.ext <= .05) & (e.atr_kontr <= .9) & (e.volratio >= 1.4) & (e.tt >= 5) & (e.rs <= 90)


def main():
    alle = D.last("oslo"); kal = "OSEBX.OL"; data = D.aksjer(alle, "oslo"); data[kal] = alle[kal]
    e = F.ev("oslo"); s = sving_brudd({t: d for t, d in data.items() if t != kal})
    e40 = e[(e.type == "40d") & (e.n == 40)]; vcp = e[F.k2_maske(e)[1]]
    print("brudd totalt: 40d-topp", len(e40), " svingtopp", len(s))
    sett = {"40D (40-dagers topp)": (e40[k2_40d(e40)], {}), "40D (svingtopp)": (s[k2_40d(s)], {}),
            "P3 (40-dagers topp)": (e40[p3(e40)], K.CH5), "P3 (svingtopp)": (s[p3(s)], K.CH5)}
    rows = []
    for n, (x, kw) in sett.items():
        r = F.kjor(data, x, **kw); y = r.dato.dt.year
        rows.append(dict(regel=n, n=len(r), R=r.R.mean(), R_17_22=r.R[y <= 2022].mean(), R_23_26=r.R[y > 2022].mean(),
                         win=(r.R > 0).mean(), aar_pos=int((r.groupby(y).R.mean() > 0).sum()), dager=r.dager.median()))
    t = pd.DataFrame(rows); pd.set_option("display.width", 250); print(t.round(2).to_string())
    # portefølje: K2 = 40D + VCP (SMA50); K2 med svingtopp = sving-40D + VCP; og K2+P3-varianter
    def komb(a, b, exa, exb):
        A = sigs(a[0], lambda z: a[1].reindex(z.index, fill_value=False)).assign(exit=exa, niva=0)
        B = sigs(b[0], lambda z: b[1].reindex(z.index, fill_value=False)).assign(exit=exb, niva=1)
        return pd.concat([A, B[~B.set_index(["ticker", "dato"]).index.isin(A.set_index(["ticker", "dato"]).index)]])
    V = {"K2 i dag (40-dagers topp + VCP)": komb((e, F.k2_maske(e)[0]), (e, F.k2_maske(e)[1]), "sma50", "sma50"),
         "K2 med svingtopp (+ VCP)": komb((s, k2_40d(s)), (e, F.k2_maske(e)[1]), "sma50", "sma50"),
         "K2 + P3 i dag": komb((e, (e.type == "40d") & (e.n == 40) & p3(e)), (e, F.k2_maske(e)[0] | F.k2_maske(e)[1]), "chand5", "sma50"),
         "K2 + P3 med svingtopp": komb((s, p3(s)), (pd.concat([s[k2_40d(s)], vcp]), pd.Series(True, index=pd.concat([s[k2_40d(s)], vcp]).index)), "chand5", "sma50")}
    prow = []
    for n, sg in V.items():
        for a, z in (("2018-01-01", "2022-12-31"), ("2023-01-01", "2100-01-01"), ("2018-01-01", "2100-01-01")):
            H, A, E = P.kjor(data, sg, start=a, slutt=z, bytter=False, kal=kal); k = P.nokkel(H, E, n)
            prow.append(dict(variant=n, periode=a[:4] + "–" + ("22" if z < "2100" else "26"), cagr=((1 + k["avk"]) ** (252 / len(E)) - 1) * 100,
                             dd=k["maks_dd"] * 100, handler=k["handler"]))
    pt = pd.DataFrame(prow)
    print(pt.pivot_table(index="variant", columns="periode", values=["cagr", "dd"], sort=False).round(1).to_string())
    t.to_csv(f"{UT}/svingpivot_per_handel.csv", index=False); pt.to_csv(f"{UT}/svingpivot_portefolje.csv", index=False)


if __name__ == "__main__":
    main()
