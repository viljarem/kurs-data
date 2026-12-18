"""Ny signaltype «Ledere»: aksjen blir markedsleder (RS >= rs_min, trend template 7/7,
close innen naer_topp av 52-ukers topp, omsetning >= min_oms). Kjøp neste åpning.
Stopp maks stop_pct under kjøp, ellers salg når close < SMA150 (neste åpning)."""
from __future__ import annotations
import os, pickle, numpy as np, pandas as pd
from backtest import forbered, sim

def lag(rs_min=90, naer_topp=0.10, min_oms=1_000_000, stop_pct=0.10, trail="SMA150"):
    cache = f"/tmp/ledere_{rs_min}_{naer_topp}_{min_oms}_{stop_pct}_{trail}.pkl"
    if os.path.exists(cache): return pickle.load(open(cache, "rb"))
    data = forbered.forbered(forbered.last_priser())
    rows = []
    for t, d in data.items():
        ok = ((d["RS"] >= rs_min) & (d["TT"] == 7) & (d["Close"] >= d["Hi52"] * (1 - naer_topp))
              & (d["Omsetning20"] >= min_oms)).to_numpy()
        i = np.flatnonzero(ok & ~np.r_[False, ok[:-1]]); i = i[(i > 0) & (i + 1 < len(d))]
        if len(i) == 0: continue
        rows.append(pd.DataFrame({"ticker": t, "type": "LED", "i": i, "dato": d.index[i],
                                  "base_lav": d["Open"].to_numpy()[i + 1] * (1 - stop_pct),
                                  "rs": d["RS"].to_numpy()[i], "tt": 7}))
    ev = pd.concat(rows, ignore_index=True)
    sim.KOST = 0.0
    ev = sim.simuler(data, ev, stop_pct, trail).dropna(subset=["pct"])
    out = []
    for t, g in ev.groupby("ticker"):
        d = data[t]; idx = d.index
        out.append(g.assign(inn_dato=idx[g.i + 1], ut_dato=idx[g.ut_i.clip(upper=len(idx) - 1)],
                            inn=d["Open"].to_numpy()[g.i + 1], stop=g.base_lav))
    ev = pd.concat(out); ev["ut_px"] = ev.inn * (1 + ev.pct)
    # samme tickers kan gi nytt signal mens forrige er åpen; porteføljesim hopper over dem
    pickle.dump(ev, open(cache, "wb")); return ev
