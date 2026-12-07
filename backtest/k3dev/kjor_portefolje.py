"""Porteføljetest av låste kandidater (samme forhåndsbestemte porteføljeregler som K2-simuleringen).
    PYTHONPATH=. python -m backtest.k3dev.kjor_portefolje
"""
import warnings; warnings.filterwarnings("ignore")
import os
import numpy as np, pandas as pd
from . import felles as F, data as D, portefolje as P, sim as S
from .kandidater import KANDIDATER

UT = os.path.join(os.path.dirname(__file__), "resultater")
PERIODER = {"oslo": [("Oslo 2018–26", "2018-01-01"), ("Oslo IS 2018–22", "2018-01-01", "2022-12-31"),
                     ("Oslo OOS 2023–26", "2023-01-01")],
            "stockholm": [("Sthlm 2018–26", "2018-01-01"), ("Sthlm 2023–26", "2023-01-01")]}


def signaler(e, m):
    s = e[m(e)].copy()
    s["stopp_ref"] = S.stopp_ref(s)
    s["rs"] = s.rs.fillna(0)
    s["niva"] = 0
    s = s.sort_values(["ticker", "dato", "type"]).drop_duplicates(["ticker", "dato"])
    return s[["ticker", "dato", "i", "type", "niva", "rs", "stopp_ref", "pivot", "volratio"]]


def main():
    rader = []
    for b, per in PERIODER.items():
        alle = D.last(b); kal = D.INDEKS[b]
        data = D.aksjer(alle, b); data[kal] = alle[kal]
        e = F.ev(b)
        ix = alle[kal].Close
        for p in per:
            navn, a = p[0], p[1]; z = p[2] if len(p) > 2 else "2100-01-01"
            x = ix[(ix.index >= a) & (ix.index <= z)].dropna()
            aar = len(x) / 252
            rader.append(dict(periode=navn, kandidat="Indeks", avk=x.iloc[-1] / x.iloc[0] - 1,
                              cagr=(x.iloc[-1] / x.iloc[0]) ** (1 / aar) - 1, maks_dd=(x / x.cummax() - 1).min()))
            for kn, (m, kw) in KANDIDATER.items():
                ex = "chand5" if kw.get("chand") else "sma50"
                sig = signaler(e, m)
                for byt in (False, True):
                    H, A, E = P.kjor(data, sig, start=a, slutt=z, bytter=byt, exit=ex, kal=kal)
                    r = P.nokkel(H, E, kn)
                    r.update(periode=navn, kandidat=kn, bytter=byt,
                             cagr=(1 + r["avk"]) ** (1 / aar) - 1)
                    rader.append(r)
    t = pd.DataFrame(rader); t.to_csv(f"{UT}/portefolje.csv", index=False)
    pd.set_option("display.width", 250)
    for byt in (False, True):
        tt = t[(t.bytter == byt) | (t.kandidat == "Indeks")]
        print("bytter" if byt else "uten bytter")
        for k in ("cagr", "maks_dd", "handler"):
            print(k); print((tt.pivot_table(index="kandidat", columns="periode", values=k, sort=False)
                             * (100 if k != "handler" else 1)).round(1).to_string())


if __name__ == "__main__":
    main()
