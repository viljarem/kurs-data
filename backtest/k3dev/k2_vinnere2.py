"""Nye kjennetegn for K2-handler (Oslo): stage (base-nummer, trendalder, avstand fra 52u-bunn),
volumtørke rett før brudd, og oppførsel dagene etter kjøp. Kvartiler fra 2023–26, sjekket på 2017–22.
    PYTHONPATH=. python -m backtest.k3dev.k2_vinnere2
"""
import warnings; warnings.filterwarnings("ignore")
import os
import numpy as np, pandas as pd
from . import felles as F, data as D

UT = os.path.join(os.path.dirname(__file__), "resultater")


def egenskaper(data, r):
    ut = {k: np.full(len(r), np.nan) for k in ("base_nr", "trend_alder", "over_52u_bunn", "dager_over_sma200",
                                                "vol5", "vol10", "gap_inn", "dag3_vs_inn", "dag3_over_pivot", "dag5_vs_inn")}
    for t, g in r.groupby("ticker", sort=False):
        d = data[t]; C, O, H, V = d.Close.to_numpy(), d.Open.to_numpy(), d.High.to_numpy(), d.Volume.to_numpy()
        s200 = d.SMA200.to_numpy(); vs = d.Vsnitt50.to_numpy(); lo52 = d.Lo52.to_numpy()
        stig = s200 > np.roll(s200, 22)
        under = C < s200
        mot = pd.Series(H).rolling(40).max().shift(1).to_numpy()
        brudd = np.flatnonzero((C > mot) & (np.roll(C, 1) <= np.roll(mot, 1)))
        # baser: brudd med minst 20 dagers mellomrom
        b2 = []
        for b in brudd:
            if not b2 or b - b2[-1] >= 20: b2.append(b)
        b2 = np.array(b2)
        pos = r.index.get_indexer(g.index)
        for p, i in zip(pos, g["i"].to_numpy()):
            j = i
            while j > 0 and stig[j]: j -= 1
            ut["trend_alder"][p] = i - j
            k = np.flatnonzero(under[:i + 1]); start = k[-1] if len(k) else 0
            ut["dager_over_sma200"][p] = i - start
            ut["base_nr"][p] = ((b2 > start) & (b2 <= i)).sum()
            ut["over_52u_bunn"][p] = C[i] / lo52[i] - 1
            ut["vol5"][p] = V[i - 5:i].mean() / vs[i]
            ut["vol10"][p] = V[i - 10:i].mean() / vs[i]
            if i + 5 < len(C):
                inn = O[i + 1]
                ut["gap_inn"][p] = inn / C[i] - 1
                ut["dag3_vs_inn"][p] = C[i + 3] / inn - 1
                ut["dag5_vs_inn"][p] = C[i + 5] / inn - 1
                ut["dag3_over_pivot"][p] = float(C[i + 3] > r["pivot"].iloc[p])
    return r.assign(**ut)


def main():
    data = D.aksjer(D.last("oslo"), "oslo"); e = F.ev("oslo")
    mb, mv = F.k2_maske(e)
    q, rader = [], []
    for typ, m in (("40D", mb), ("VCP", mv)):
        r = egenskaper(data, F.kjor(data, e[m]))
        r["per"] = np.where(r.dato.dt.year >= 2023, "2023–26", "2017–22")
        r.assign(type=typ).to_csv(f"{UT}/k2_handler2_{typ}.csv", index=False)
        for f in ("base_nr", "trend_alder", "dager_over_sma200", "over_52u_bunn", "vol5", "vol10", "gap_inn", "dag3_vs_inn", "dag5_vs_inn", "dag3_over_pivot"):
            if f in ("base_nr",):
                grenser = [-np.inf, 1, 2, 3, np.inf]
            elif f == "dag3_over_pivot":
                grenser = [-np.inf, 0.5, np.inf]
            else:
                _, grenser = pd.qcut(r.loc[r.per == "2023–26", f], 4, retbins=True, duplicates="drop"); grenser[0], grenser[-1] = -np.inf, np.inf
            for per in ("2023–26", "2017–22"):
                x = r[r.per == per]
                g = x.groupby(pd.cut(x[f], grenser), observed=True).R.agg(["size", "mean", lambda s: (s >= 2).mean()])
                for k, (iv, row) in enumerate(g.iterrows()):
                    q.append(dict(type=typ, egenskap=f, gruppe=k + 1, grense=str(iv), periode=per, n=row.iloc[0], R=row.iloc[1], andel_2R=row.iloc[2]))
    q = pd.DataFrame(q); q.to_csv(f"{UT}/k2_vinnere2_kvartiler.csv", index=False)
    pd.set_option("display.width", 250); pd.set_option("display.max_rows", 500)
    print(q.pivot_table(index=["type", "egenskap", "gruppe", "grense"], columns="periode", values=["R", "andel_2R", "n"], sort=False).round(2).to_string())


if __name__ == "__main__":
    main()
