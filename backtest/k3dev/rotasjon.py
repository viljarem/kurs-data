"""Runde 4: momentum-rotasjon (Oslo). Ved hver rebalansering (close) rangeres likvide aksjer etter
momentum; hold de N beste likevektet. En aksje beholdes til den faller ut av topp M (buffer) eller
filteret. Handler på åpning neste dag, kost 0,15 % per side. Ingen framtidsdata.
    PYTHONPATH=. python -m backtest.k3dev.rotasjon
"""
import warnings; warnings.filterwarnings("ignore")
import os, itertools
import numpy as np, pandas as pd
from . import data as D

KOST = 0.0015
UT = os.path.join(os.path.dirname(__file__), "resultater")


def matriser(bors="oslo"):
    alle = D.last(bors); a = D.aksjer(alle, bors)
    m = {k: pd.DataFrame({t: d[k] for t, d in a.items()}) for k in ("Open", "Close", "TT", "RS", "Omsetning20", "SMA200", "ATR14")}
    c = m["Close"]
    m["avk63"] = c / c.shift(63) - 1
    m["avk126"] = c / c.shift(126) - 1
    m["avk252_21"] = c.shift(21) / c.shift(252) - 1
    # volatilitetsjustert 126 d
    m["avk126_vol"] = m["avk126"] / (c.pct_change().rolling(126).std() * np.sqrt(252))
    # datafeil: dagsbevegelse > 3x -> utelukk tickeren ±250 d
    r = np.log(c / c.shift()).abs()
    feil = (r > np.log(3)).astype(float)
    m["feil"] = feil.rolling(250, min_periods=1).max().shift(-250).fillna(0) + feil.rolling(250, min_periods=1).max()
    m["idx"] = alle[D.INDEKS[bors]].Close.reindex(c.index).ffill()
    return m


def kjor(m, score="avk126", N=8, M=16, filt="TT5", frek="M", start="2018-01-01", slutt="2100-01-01", kap0=1.0):
    c, o = m["Close"], m["Open"]
    datoer = c.index[(c.index >= start) & (c.index <= slutt)]
    if frek == "M":
        reb = set(pd.Series(datoer, index=datoer).groupby(datoer.to_period("M")).max())
    else:
        reb = set(pd.Series(datoer, index=datoer).groupby(datoer.to_period("W")).max())
    kont, beh = kap0, {}   # beh: ticker -> antall
    ek = []; plan = None; handler = 0
    for k, dt in enumerate(datoer):
        if plan is not None:   # utfør på åpning
            selg, kjop = plan
            for t in selg:
                px = o.at[dt, t]
                if not np.isfinite(px): px = c[t][:dt].dropna().iloc[-1]
                kont += beh.pop(t) * px * (1 - KOST)
            if kjop:
                verdi = kont + sum(n * (o.at[dt, t] if np.isfinite(o.at[dt, t]) else c[t][:dt].dropna().iloc[-1]) for t, n in beh.items())
                mal = verdi / N
                for t in kjop:
                    px = o.at[dt, t]
                    if not np.isfinite(px): continue
                    belop = min(mal, kont / (1 + KOST))
                    if belop <= 0: break
                    beh[t] = belop / px; kont -= belop * (1 + KOST); handler += 1
            plan = None
        verdi = kont + sum(n * c[t][:dt].dropna().iloc[-1] if not np.isfinite(c.at[dt, t]) else n * c.at[dt, t] for t, n in beh.items())
        ek.append((dt, verdi))
        if dt in reb and k < len(datoer) - 1:
            s = m[score].loc[dt]
            ok = (m["Omsetning20"].loc[dt] >= 1e6) & s.notna() & (m["feil"].loc[dt] == 0)
            if filt == "TT5": ok &= m["TT"].loc[dt] >= 5
            elif filt == "SMA200": ok &= c.loc[dt] > m["SMA200"].loc[dt]
            if filt == "idx" and not (m["idx"].loc[dt] > m["idx"].rolling(200).mean().loc[dt]):
                ok &= False
            rang = s[ok].sort_values(ascending=False)
            topM = set(rang.index[:M]); topN = list(rang.index[:N])
            selg = [t for t in beh if t not in topM]
            igjen = [t for t in beh if t in topM]
            kjop = [t for t in topN if t not in beh][:max(0, N - len(igjen))]
            plan = (selg, kjop)
    E = pd.Series(dict(ek))
    return E, handler


def nokkel(E):
    aar = len(E) / 252
    return dict(cagr=(E.iloc[-1] / E.iloc[0]) ** (1 / aar) - 1, dd=(E / E.cummax() - 1).min())


GRID = dict(score=["avk126", "avk252_21", "avk63", "RS", "avk126_vol"], N=[5, 8, 12], buf=[1, 2],
            filt=["ingen", "TT5", "idx"], frek=["M", "W"])


def main():
    m = matriser("oslo")
    rader = []
    for score, N, buf, filt, frek in itertools.product(*GRID.values()):
        E, h = kjor(m, score, N, N * buf, filt, frek, start="2017-06-01")
        aar = E.groupby(E.index.year).apply(lambda x: x.iloc[-1] / x.iloc[0] - 1)
        rader.append(dict(score=score, N=N, buf=buf, filt=filt, frek=frek, handler=h, **nokkel(E[E.index >= "2018-01-01"]),
                          **{str(y): v for y, v in aar.items()}))
    t = pd.DataFrame(rader); t.to_csv(f"{UT}/runde4_rotasjon_grid.csv", index=False)
    pd.set_option("display.width", 300)
    print(t.sort_values("cagr", ascending=False).head(25).round(3).to_string())
    print(t.groupby("score")[["cagr", "dd"]].median().round(3)); print(t.groupby("filt")[["cagr", "dd"]].median().round(3))
    print(t.groupby("N")[["cagr", "dd"]].median().round(3)); print(t.groupby("frek")[["cagr", "dd"]].median().round(3))


if __name__ == "__main__":
    main()
