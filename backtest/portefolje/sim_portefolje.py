"""Porteføljesimulering av hendelser med ekte Nordnet-kostnader og begrenset kapital.

Antakelser:
  * Kurtasje = max(min_kurtasje, pst * beløp) per side. Spread/slippage = slip * beløp per side.
  * Posisjonsstørrelse: risiko% av egenkapital / (inn - stop), kappet til maks_vekt og ledig kontant.
  * Hendelser i prioritert rekkefølge (høyest RS) når flere kommer samme dag.
  * Mark-to-market daglig fra closepriser (for drawdown).
"""
from __future__ import annotations
import numpy as np, pandas as pd

STD = dict(kapital=20_000, min_kurt=29, pst_kurt=0.0015, slip=0.002, risiko=0.015, maks_vekt=0.30,
           maks_pos=5, min_pos=3_000, regime=None, typer=("40D", "VCP"), fra="2017-06-01", til="2026-12-31", rs_min=0, tt_min=0, skip=0.0, seed=None)

def kjor(H, **kw):
    p = {**STD, **kw}
    ev = H["ev"]; close = H["close"]
    ev = ev[(ev.rs.fillna(0) >= p["rs_min"]) & (ev.tt >= p["tt_min"])]
    if p["skip"] > 0:  # robusthetstest: dropp tilfeldig andel signaler, stokk rekkefølge samme dag
        rng = np.random.default_rng(p["seed"])
        ev = ev[rng.random(len(ev)) >= p["skip"]].assign(_r=lambda x: rng.random(len(x))).sort_values(["inn_dato", "_r"])
    ev = ev[ev.type.isin(p["typer"]) & (ev.inn_dato >= p["fra"]) & (ev.inn_dato <= p["til"])]
    if p["regime"] is not None:
        b = H["bredde"].shift(1).reindex(ev.inn_dato).to_numpy()  # kjent dagen før kjøp
        ev = ev[b >= p["regime"]]
    fee = lambda v: max(p["min_kurt"], p["pst_kurt"] * v) + p["slip"] * v
    dates = close.loc[p["fra"]:p["til"]].index
    by_in = {d: g for d, g in ev.groupby("inn_dato")}
    cash = p["kapital"]; pos = {}; eq = []; trades = []; kost = 0.0
    cl = close.ffill()
    for d in dates:
        # salg (ut_dato = dagen salget skjer)
        for t in [t for t, q in pos.items() if q["ut"] <= d]:
            q = pos.pop(t); v = q["n"] * q["inn"] * (1 + q["pct"]); f = fee(v)
            cash += v - f; kost += f
            trades.append(dict(ticker=t, type=q["type"], inn_dato=q["d0"], ut_dato=d,
                               ret=(v - f) / q["kost"] - 1, pnl=v - f - q["kost"], belop=q["kost"]))
        # kjøp
        if d in by_in and len(pos) < p["maks_pos"]:
            mtm = cash + sum(q["n"] * cl.at[d, t] for t, q in pos.items()) if pos else cash
            for _, e in by_in[d].iterrows():
                if len(pos) >= p["maks_pos"] or e.ticker in pos: continue
                risk_ps = e.inn - e.stop
                if not (risk_ps > 0): continue
                n = int(min(p["risiko"] * mtm / risk_ps, p["maks_vekt"] * mtm / e.inn, (cash - 60) / e.inn))
                if n <= 0 or n * e.inn < p["min_pos"]: continue
                v = n * e.inn; f = fee(v); cash -= v + f; kost += f
                pos[e.ticker] = dict(n=n, inn=e.inn, pct=e.pct, ut=e.ut_dato, d0=d, kost=v + f, type=e.type)
        eq.append(cash + sum(q["n"] * cl.at[d, t] for t, q in pos.items()))
    eq = pd.Series(eq, index=dates)
    return eq, pd.DataFrame(trades), kost

def nokkel(eq, T, kost, kapital=20_000):
    y = (eq.index[-1] - eq.index[0]).days / 365.25
    r = dict(CAGR=(eq.iloc[-1] / eq.iloc[0]) ** (1 / y) - 1, MaxDD=(eq / eq.cummax() - 1).min(),
             Slutt=eq.iloc[-1], Handler=len(T), Kost=kost)
    if len(T):
        w = T[T.ret > 0]; l = T[T.ret <= 0]
        r.update(Treff=len(w) / len(T), SnittV=w.ret.mean(), SnittT=l.ret.mean(),
                 PF=w.pnl.sum() / -l.pnl.sum() if len(l) else np.inf, SnittBelop=T.belop.mean())
    return r

def fmt(r):
    s = f"CAGR {r['CAGR']:6.1%}  MaxDD {r['MaxDD']:6.1%}  slutt {r['Slutt']:>8,.0f}  n={r['Handler']:3d}"
    if r.get("Handler"):
        s += f"  treff {r['Treff']:.0%}  V {r['SnittV']:+.1%} T {r['SnittT']:+.1%}  PF {r['PF']:.2f}  kost {r['Kost']:,.0f}  pos≈{r['SnittBelop']:,.0f}"
    return s
