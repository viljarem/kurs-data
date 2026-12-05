"""
evaluer.py – sluttevaluering av konkrete regelsett: én posisjon per ticker om gangen,
in-sample (2017–2022) mot out-of-sample (2023–), per år, og drawdown i R.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import sim


def en_posisjon_per_ticker(r: pd.DataFrame) -> pd.DataFrame:
    """Dropper signaler som kommer mens forrige handel i samme ticker fortsatt er åpen."""
    keep = []
    for _, g in r.sort_values(["ticker", "i"]).groupby("ticker", sort=False):
        ut = -1
        for idx, i, ui in zip(g.index, g["i"].to_numpy(), g["ut_i"].to_numpy()):
            if i >= ut:
                keep.append(idx)
                ut = ui
    return r.loc[keep]


def nokkeltall(r: pd.DataFrame) -> dict:
    if len(r) == 0:
        return {"n": 0}
    R = r["R"]
    seq = r.sort_values("ut_dato")["R"].to_numpy()
    eq = np.cumsum(seq)
    dd = float((np.maximum.accumulate(np.concatenate([[0], eq]))[1:] - eq).max())
    tap = r.loc[r.R <= 0, "pct"]
    vinn = r.loc[r.R > 0, "pct"]
    return {
        "n": len(r),
        "per_aar": len(r) / max(r["dato"].dt.year.nunique(), 1),
        "win": float((R > 0).mean()),
        "expR": float(R.mean()),
        "medR": float(R.median()),
        "exp_pct": float(r["pct"].mean() * 100),
        "snitt_vinn_pct": float(vinn.mean() * 100) if len(vinn) else np.nan,
        "snitt_tap_pct": float(tap.mean() * 100) if len(tap) else np.nan,
        "pf": float(vinn.sum() / -tap.sum()) if len(tap) and tap.sum() < 0 else np.nan,
        "maxDD_R": dd,
        "dager": float(r["dager"].median()),
    }


def kjor(data, ev: pd.DataFrame, stop_pct: float, trail: str, R_tak: float = 10.0,
         is_slutt: int = 2022) -> tuple[pd.DataFrame, pd.DataFrame]:
    from .sweep import merk_datafeil, MIN_OMSETNING
    ev = ev[(ev.omsetning >= MIN_OMSETNING) & (ev.dato.dt.year >= 2017)]
    ev = ev[~merk_datafeil(data, ev)]
    r = sim.simuler(data, ev, stop_pct, trail).dropna(subset=["R"])
    r["R"] = r["R"].clip(upper=R_tak)
    r["pct"] = r["pct"].clip(upper=1.0)
    r = en_posisjon_per_ticker(r)
    r["ut_dato"] = [data[t].index[min(u, len(data[t]) - 1)] for t, u in zip(r.ticker, r.ut_i)]
    yr = r.dato.dt.year
    sammendrag = pd.DataFrame({
        "Alle": nokkeltall(r),
        f"IS 2017–{is_slutt}": nokkeltall(r[yr <= is_slutt]),
        f"OOS {is_slutt + 1}–": nokkeltall(r[yr > is_slutt]),
    }).T
    per_aar = r.groupby(yr).agg(n=("R", "size"), win=("R", lambda x: (x > 0).mean()),
                                expR=("R", "mean"))
    return sammendrag, per_aar
