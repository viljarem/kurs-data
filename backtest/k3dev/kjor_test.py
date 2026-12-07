"""Kjører låste kandidater på Oslo IS, Oslo OOS (holdout) og Stockholm.
    PYTHONPATH=. python -m backtest.k3dev.kjor_test
"""
import warnings; warnings.filterwarnings("ignore")
import os
import pandas as pd
from . import felles as F, data as D
from .kandidater import KANDIDATER

UT = os.path.join(os.path.dirname(__file__), "resultater")


def main():
    os.makedirs(UT, exist_ok=True)
    rader, aar = [], []
    for b in ("oslo", "stockholm"):
        data = D.aksjer(D.last(b), b); e = F.ev(b)
        for navn, (m, kw) in KANDIDATER.items():
            r = F.kjor(data, e[m(e)], **kw)
            y = r.dato.dt.year
            segs = {"Oslo IS 17–22": y <= 2022, "Oslo OOS 23–26": y > 2022} if b == "oslo" else {"Stockholm 17–26": y > 0}
            for s, mm in segs.items():
                rader.append(dict(kandidat=navn, utvalg=s, **F.stats(r[mm])))
            aar.append(r.groupby(y).R.mean().rename(f"{b}|{navn}"))
            r.to_csv(f"{UT}/handler_{b}_{navn.split()[0]}.csv", index=False)
    t = pd.DataFrame(rader)
    t.to_csv(f"{UT}/kandidater.csv", index=False)
    pd.set_option("display.width", 250)
    print(t.pivot_table(index="kandidat", columns="utvalg", values="expR", sort=False).round(2))
    print(t.pivot_table(index="kandidat", columns="utvalg", values="n", sort=False))
    print(t.pivot_table(index="kandidat", columns="utvalg", values="se", sort=False).round(2))
    print(t.pivot_table(index="kandidat", columns="utvalg", values="win", sort=False).round(2))
    print(t.pivot_table(index="kandidat", columns="utvalg", values="pct", sort=False).round(2))
    pa = pd.concat(aar, axis=1).round(2); pa.to_csv(f"{UT}/per_aar.csv"); print(pa.T.to_string())


if __name__ == "__main__":
    main()
