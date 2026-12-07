"""Laster Oslo/Stockholm med K2-indikatorene + ekstra egenskaper for K3-dev. Cache i /tmp."""
from __future__ import annotations
import os, pickle
from pathlib import Path
import numpy as np, pandas as pd
from .. import forbered

STHLM = Path(os.environ.get("STHLM_PRISER", "/tmp/sthlm/data/stockholm/priser"))
INDEKS = {"oslo": "OSEBX.OL", "stockholm": "^OMXSPI"}


def _atr(d, n):
    h, l, c = d.High, d.Low, d.Close
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    return tr.rolling(n).mean()


def last(bors: str) -> dict[str, pd.DataFrame]:
    cache = f"/tmp/k3_{bors}.pkl"
    if os.path.exists(cache):
        return pickle.load(open(cache, "rb"))
    kilde = "oslo" if bors == "oslo" else STHLM
    data = forbered.forbered(forbered.last_priser(kilde, justert=True))
    ix = data.get(INDEKS[bors])
    for t, d in data.items():
        d["ATR14"] = _atr(d, 14)
        d["ATR10"] = _atr(d, 10)
        d["ATR50"] = _atr(d, 50)
        c = d.Close
        d["Avk63"] = c / c.shift(63) - 1
        d["Avk126"] = c / c.shift(126) - 1
        if ix is not None:
            ic = ix.Close.reindex(d.index).ffill()
            d["RSlinje"] = c / ic
            d["Rel63"] = d.Avk63 - (ic / ic.shift(63) - 1)
        opp = (c > c.shift()).astype(float)
        d["OppNedVol50"] = (d.Volume * opp).rolling(50).sum() / (d.Volume * (1 - opp)).rolling(50).sum()
    pickle.dump(data, open(cache, "wb"))
    return data


def aksjer(data, bors):
    return {t: d for t, d in data.items() if not t.startswith("^") and t != INDEKS[bors]}
