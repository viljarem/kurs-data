"""
kjor_kalibrering.py – kjører hele kalibreringen og skriver resultatene til
backtest/resultater/.

    python -m backtest.kjor_kalibrering

Steg:
  1. Laster data/priser.parquet og regner indikatorer (forbered.py)
  2. Finner alle rå bruddhendelser: 40d-base (n=20..60) og VCP (9 strukturvarianter)
  3. Simulerer hver hendelse med 9 exit-regler (sim.py)
  4. Grid-sweep over terskler (sweep.py) + walk-forward (velg på år < Y, mål på år Y)
  5. Sluttevaluering av dagens vs anbefalte regler (evaluer.py)
"""
from __future__ import annotations

import os

import numpy as np
import pandas as pd

from . import evaluer, forbered, signaler, sweep

UT = os.path.join(os.path.dirname(__file__), "resultater")


def walk_forward(kombi: pd.DataFrame, st: np.ndarray, min_n: int, forste=2020) -> pd.DataFrame:
    """Robust walk-forward: for hver parameter velges verdien med høyest MEDIAN
    expR over alle andre kombinasjoner (kun treningsår), så måles valget på neste år."""
    aar = np.arange(st.shape[1]) + 2016
    rader = []
    for Y in range(forste, aar.max() + 1):
        tr = sweep.oppsummer(st, (aar >= 2017) & (aar < Y))
        kk = pd.concat([kombi, tr], axis=1)
        kk = kk[kk.n >= min_n * (Y - 2017) / 9]
        valg = {c: kk.groupby(c)["expR"].median().idxmax() for c in kombi.columns}
        m = np.ones(len(kombi), bool)
        for c, v in valg.items():
            m &= (kombi[c] == v).to_numpy()
        c = np.flatnonzero(m)[0]
        te = sweep.oppsummer(st, aar == Y)
        rader.append({"aar": Y, **valg, "oos_n": te.n[c], "oos_expR": te.expR[c],
                      "oos_win": te.win[c]})
    return pd.DataFrame(rader)


def main():
    os.makedirs(UT, exist_ok=True)
    data = forbered.forbered(forbered.last_priser())

    # --- 40d-base ---
    b = signaler.brudd_hendelser(data)
    b, R, P = sweep.legg_til_utfall(data, b)
    k, st = sweep.kjor_grid(b, R, P, "n",
                            ge={"volratio": [0, 1.4, 2.0, 2.5, 3.0, 3.5, 4.0, 5.0],
                                "close_pos": [0, 0.5, 0.75]},
                            le={"dybde": [1, 0.35, 0.25, 0.20, 0.15, 0.10],
                                "ext": [9, 0.10, 0.05, 0.03]})
    wf40 = walk_forward(k, st, 300)
    wf40.to_csv(f"{UT}/walkforward_40d.csv", index=False)

    # --- VCP (strukturvarianter) ---
    evs = []
    for sid, (lb, tol, sv) in enumerate([(lb, tol, sv) for lb in (60, 90, 120)
                                         for tol in (1.0, 1.15, 1.3) for sv in (3, 5)]):
        e = signaler.vcp_hendelser(data, lookback=lb, toleranse=tol, sving=sv)
        evs.append(e.assign(sett=sid, lb=lb, tol=tol, sv=sv))
    v = pd.concat(evs, ignore_index=True)
    v, Rv, Pv = sweep.legg_til_utfall(data, v)
    kv, stv = sweep.kjor_grid(v, Rv, Pv, "sett",
                              ge={"volratio": [0, 1.4, 2.0, 3.0], "antall": [2, 3]},
                              le={"dybde": [0.25, 0.30, 0.40, 0.50],
                                  "siste_dyp": [0.06, 0.08, 0.10, 0.15, 0.20],
                                  "ext": [9, 0.03], "vol_uttorking": [1e9, 1.0]},
                              exits=[2, 5, 8, 1, 4, 7])
    wfv = walk_forward(kv, stv, 300)
    wfv.to_csv(f"{UT}/walkforward_vcp.csv", index=False)

    # --- sluttevaluering: dagens vs anbefalt ---
    b0 = signaler.brudd_hendelser(data, vinduer=(40,))
    v0 = signaler.vcp_hendelser(data)
    trend = b0.over_sma50 & b0.sma50_over_200
    regler = {
        "40d dagens": (b0[b0.volratio >= 1.4], 0.07),
        "40d K1": (b0[(b0.volratio >= 3.0) & (b0.dybde <= 0.20) & (b0.ext <= 0.03) & trend], 0.07),
        "40d K2 (gjeldende)": (b0[(b0.volratio >= 3.0) & (b0.dybde <= 0.20) & (b0.ext <= 0.03) & (b0.tt >= 6)], 0.07),
        "VCP dagens": (v0[(v0.dybde <= 0.40) & (v0.siste_dyp <= 0.15) & (v0.volratio >= 1.4)], 0.07),
        "VCP K1": (v0[(v0.dybde <= 0.40) & (v0.siste_dyp <= 0.10) & (v0.volratio >= 1.4)
                      & (v0.tt >= 6)].assign(base_lav=lambda x: x.siste_bunn), 0.07),
        "VCP K2 (gjeldende)": (v0[(v0.siste_dyp <= 0.10) & (v0.volratio >= 1.4) & (v0.tt >= 6)
                                  & (v0.ext <= 0.03)].assign(base_lav=lambda x: x.siste_bunn), 0.07),
    }
    with open(f"{UT}/sammendrag.md", "w") as f:
        for navn, (e, sp) in regler.items():
            s, pa = evaluer.kjor(data, e, sp, "SMA50")
            f.write(f"## {navn}\n\n```\n{s.astype(float).round(2).to_string()}\n\n"
                    f"{pa.round(2).T.to_string()}\n```\n\n")
    print(open(f"{UT}/sammendrag.md").read())


if __name__ == "__main__":
    main()
