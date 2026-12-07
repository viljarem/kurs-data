"""Hjelpere: hendelser per børs (cache), K2-baseline, nøkkeltall med IS/OOS/Sthlm."""
from __future__ import annotations
import os
import numpy as np, pandas as pd
from . import data as D, hendelser as H, sim as S
from ..evaluer import en_posisjon_per_ticker

IS_SLUTT = 2022


def ev(bors):
    f = f"/tmp/k3_ev_{bors}.parquet"
    if os.path.exists(f):
        return pd.read_parquet(f)
    a = D.aksjer(D.last(bors), bors)
    e = H.hendelser(a)
    e = e[e.dato.dt.year >= 2017].reset_index(drop=True)
    e.to_parquet(f)
    return e


def k2_maske(e):
    b = (e.type == "40d") & (e.n == 40) & (e.volratio >= 3) & (e.dybde <= .2) & (e.ext <= .03) & (e.tt >= 6)
    v = (e.type == "vcp") & (e.siste_dyp <= .10) & (e.volratio >= 1.4) & (e.ext <= .03) & (e.tt >= 6)
    return b, v


def stats(r):
    if len(r) == 0:
        return dict(n=0)
    R = r.R
    v, t = r.pct[r.pct > 0], r.pct[r.pct <= 0]
    return dict(n=len(r), win=(R > 0).mean(), expR=R.mean(), se=R.std() / np.sqrt(len(r)),
                pct=r.pct.mean() * 100, pf=v.sum() / -t.sum() if t.sum() < 0 else np.nan,
                dager=r.dager.median(), R_dag=R.sum() / r.dager.sum(),
                risiko=(r.pct / r.R.replace(0, np.nan)).median() * 100)


def kjor(data, e, stopp=None, en_pos=True, **kw):
    """Simulerer og returnerer handler (én posisjon per ticker)."""
    st = S.stopp_ref(e) if stopp is None else stopp
    r = S.simuler(data, e, st, **kw).dropna(subset=["R"])
    return en_posisjon_per_ticker(r) if en_pos else r


def tabell(rader: dict) -> pd.DataFrame:
    return pd.DataFrame(rader).T
