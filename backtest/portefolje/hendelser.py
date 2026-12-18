"""Lager K2-hendelser (40D + VCP) med utfall uten kostnad, og cacher dem.
Kostnad legges på i porteføljesimuleringen (ekte kurtasje per handel)."""
from __future__ import annotations
import os, pickle
import numpy as np, pandas as pd
from backtest import forbered, signaler, sim


def lag(trail="SMA50", stop_pct=0.07):
    CACHE = f"/tmp/k2_cache_{trail}_{stop_pct}.pkl"
    if os.path.exists(CACHE):
        return pickle.load(open(CACHE, "rb"))
    data = forbered.forbered(forbered.last_priser())
    b0 = signaler.brudd_hendelser(data, vinduer=(40,))
    v0 = signaler.vcp_hendelser(data)
    e40 = b0[(b0.volratio >= 3.0) & (b0.dybde <= 0.20) & (b0.ext <= 0.03) & (b0.tt >= 6)
             & (b0.omsetning >= 500_000)].assign(type="40D")
    evc = v0[(v0.siste_dyp <= 0.10) & (v0.volratio >= 1.4) & (v0.tt >= 6) & (v0.ext <= 0.03)
             & (v0.omsetning >= 500_000)].assign(base_lav=lambda x: x.siste_bunn, type="VCP")
    ev = pd.concat([e40, evc], ignore_index=True)
    sim.KOST = 0.0
    ev = sim.simuler(data, ev, stop_pct, trail)
    ev = ev.dropna(subset=["pct"])
    rows = []
    for t, g in ev.groupby("ticker"):
        d = data[t]; idx = d.index
        g = g.assign(inn_dato=idx[g.i + 1], ut_dato=idx[g.ut_i.clip(upper=len(idx) - 1)],
                     inn=d["Open"].to_numpy()[g.i + 1],
                     stop=np.maximum(g.base_lav.to_numpy(), d["Open"].to_numpy()[g.i + 1] * (1 - stop_pct)))
        rows.append(g)
    ev = pd.concat(rows).sort_values(["inn_dato", "rs"], ascending=[True, False])
    # én hendelse per ticker og dag (40D og VCP kan treffe samme dag)
    ev = ev.drop_duplicates(["ticker", "inn_dato"])
    # markedsbredde: andel aksjer over SMA200 (for regimefilter)
    close = pd.DataFrame({t: d["Close"] for t, d in data.items()})
    s200 = pd.DataFrame({t: d["SMA200"] for t, d in data.items()})
    bredde = ((close > s200).sum(axis=1) / s200.notna().sum(axis=1))
    ew = (close.pct_change(fill_method=None).clip(-0.5, 1).mean(axis=1).fillna(0) + 1).cumprod()
    out = dict(ev=ev, bredde=bredde, ew=ew, close=close)
    pickle.dump(out, open(CACHE, "wb"))
    return out
