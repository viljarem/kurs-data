"""Rå bruddhendelser (40d-type og VCP fra K2-koden) + K3-egenskaper. Alt kjent ved close dag i."""
from __future__ import annotations
import numpy as np, pandas as pd
from .. import signaler, sweep


def _ekstra(data, ev):
    ut = {k: np.full(len(ev), np.nan) for k in
          ("tett10", "tett5", "atr_kontr", "naer52", "rel63", "avk126", "oppned",
           "dag_lav", "atr_pct", "gap", "sma50_pct", "rslinje_topp")}
    for t, g in ev.groupby("ticker", sort=False):
        d = data[t]
        H, L, C, O = (d[k].to_numpy() for k in ("High", "Low", "Close", "Open"))
        pos = ev.index.get_indexer(g.index)
        i = g["i"].to_numpy()
        piv = g["pivot"].to_numpy()
        for w, k in ((10, "tett10"), (5, "tett5")):
            hh = np.array([H[max(0, j - w):j].max() for j in i])
            ll = np.array([L[max(0, j - w):j].min() for j in i])
            ut[k][pos] = (hh - ll) / piv
        a10, a50, a14 = d.ATR10.to_numpy(), d.ATR50.to_numpy(), d.ATR14.to_numpy()
        ut["atr_kontr"][pos] = a10[i - 1] / a50[i - 1]
        ut["atr_pct"][pos] = a14[i] / C[i]
        ut["naer52"][pos] = piv / d.Hi52.to_numpy()[i - 1]
        if "Rel63" in d:
            ut["rel63"][pos] = d.Rel63.to_numpy()[i]
            rl = d.RSlinje.to_numpy()
            rlmax = pd.Series(rl).rolling(126, min_periods=60).max().shift(1).to_numpy()
            ut["rslinje_topp"][pos] = rl[i] >= rlmax[i]
        ut["avk126"][pos] = d.Avk126.to_numpy()[i]
        ut["oppned"][pos] = d.OppNedVol50.to_numpy()[i - 1]
        ut["dag_lav"][pos] = L[i]
        ut["gap"][pos] = O[i] > piv
        ut["sma50_pct"][pos] = C[i] / d.SMA50.to_numpy()[i] - 1
    return ev.assign(**ut)


def hendelser(data, vinduer=(20, 40, 60)) -> pd.DataFrame:
    b = signaler.brudd_hendelser(data, vinduer=vinduer)
    b["type"] = "40d"
    b["siste_bunn"] = b["base_lav"]
    v = signaler.vcp_hendelser(data)
    v["type"] = "vcp"
    ev = pd.concat([b, v], ignore_index=True)
    ev = ev[(ev.i >= 252) & (ev.omsetning >= sweep.MIN_OMSETNING)].reset_index(drop=True)
    ev = ev[~sweep.merk_datafeil(data, ev)].reset_index(drop=True)
    return _ekstra(data, ev)
