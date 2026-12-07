"""Hva kjennetegner de solide K2-vinnerne (40D og VCP)? Oppdag på 2023–26, sjekk på 2017–22.
    PYTHONPATH=. python -m backtest.k3dev.k2_vinnere
"""
import warnings; warnings.filterwarnings("ignore")
import os
import numpy as np, pandas as pd
from . import felles as F, data as D

UT = os.path.join(os.path.dirname(__file__), "resultater")
EGENSKAPER = {"volratio": "volum × snitt", "rs": "RS", "tt": "TT", "atr_kontr": "ATR10/ATR50", "tett10": "spenn siste 10 d",
              "dybde": "basedybde", "ext": "over pivot", "close_pos": "close i dagens spenn", "dag_avk": "dagsendring",
              "sma50_pct": "over SMA50", "naer52": "pivot / 52u-topp", "rel63": "3 mnd mot OSEBX", "avk126": "6 mnd avk.",
              "oppned": "opp/ned-volum 50 d", "atr_pct": "ATR %", "omsetning": "omsetning 20 d", "idx50": "OSEBX > SMA50"}


def main():
    alle = D.last("oslo"); data = D.aksjer(alle, "oslo"); e = F.ev("oslo")
    ix = alle["OSEBX.OL"]; e["idx50"] = (ix.Close > ix.SMA50).reindex(e.dato.values).to_numpy().astype(float)
    e["omsetning"] = np.log10(e.omsetning)
    mb, mv = F.k2_maske(e)
    rader, kvint = [], []
    for typ, m in (("40D", mb), ("VCP", mv)):
        r = F.kjor(data, e[m]); r["per"] = np.where(r.dato.dt.year >= 2023, "2023–26", "2017–22")
        r["klasse"] = pd.cut(r.R, [-99, -0.5, 2, 99], labels=["taper", "middels", "solid vinner"])
        r.assign(type=typ).to_csv(f"{UT}/k2_handler_{typ}.csv", index=False)
        for per in ("2023–26", "2017–22"):
            x = r[r.per == per]
            for f, navn in EGENSKAPER.items():
                g = x.groupby("klasse", observed=True)[f].median()
                # R per kvartil av egenskapen (grenser fra 2023–26)
                rader.append(dict(type=typ, periode=per, egenskap=navn, vinner=g.get("solid vinner"), taper=g.get("taper"),
                                  n_vinner=(x.klasse == "solid vinner").sum(), n_taper=(x.klasse == "taper").sum()))
        ny = r[r.per == "2023–26"]
        for f, navn in EGENSKAPER.items():
            if r[f].nunique() < 4: q = sorted(r[f].dropna().unique()); grenser = None
            try:
                _, grenser = pd.qcut(ny[f], 4, retbins=True, duplicates="drop")
            except Exception:
                continue
            grenser[0], grenser[-1] = -np.inf, np.inf
            for per in ("2023–26", "2017–22"):
                x = r[r.per == per]
                g = x.groupby(pd.cut(x[f], grenser), observed=True).R.agg(["size", "mean"])
                for k, (iv, row) in enumerate(g.iterrows()):
                    kvint.append(dict(type=typ, egenskap=navn, kvartil=k + 1, grense=str(iv), periode=per, n=row["size"], R=row["mean"]))
    t = pd.DataFrame(rader); q = pd.DataFrame(kvint)
    t.to_csv(f"{UT}/k2_vinnere_medianer.csv", index=False); q.to_csv(f"{UT}/k2_vinnere_kvartiler.csv", index=False)
    pd.set_option("display.width", 250); pd.set_option("display.max_rows", 500)
    print(t.round(3).to_string())
    print(q.pivot_table(index=["type", "egenskap", "kvartil", "grense"], columns="periode", values=["R", "n"], sort=False).round(2).to_string())


if __name__ == "__main__":
    main()
