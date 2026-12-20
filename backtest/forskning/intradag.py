"""intradag.py – tester rene intradagstrategier på timesdata (Yahoo, ca. 3 år, de mest omsatte aksjene).

    python -m backtest.forskning.intradag oslo usa

Strategier (alle går ut på dagens siste kurs, ingen posisjon over natten):
  ORB        kjøp når kursen bryter over første times høyeste (stoppordre), stopp på første times laveste
  ORB+vol    samme, men bare når første time har minst dobbel normal omsetning
  ORB+gap    samme, men bare når aksjen åpnet minst 1 % over gårsdagens slutt
  MOM1       kjøp etter første time hvis den steg minst 2 %, hold til slutt
  REV1       kjøp etter første time hvis den falt minst 2 %, hold til slutt
  GAPOPP     kjøp på åpning etter gap opp ≥ 3 %          GAPNED  kjøp på åpning etter gap ned ≥ 3 %
  SISTE      kjøp før siste time hvis dagen så langt er opp ≥ 2 %, hold siste time
Kostnad: kurtasje begge veier + antatt kursglidning for stopp-/markedsordre.
"""
from __future__ import annotations

import pickle
import sys

import numpy as np
import pandas as pd

UT = "/tmp/forskning"
# kurtasje tur/retur + glidning: Oslo 2 × 0,15 % + 0,10 %; USA 2 × 0,20 % + 0,05 % (valutakonto, ingen veksling)
KOST = {"oslo": 0.004, "usa": 0.0045}


def dagstabell(h: pd.DataFrame) -> pd.DataFrame | None:
    """Én rad per dag med det strategiene trenger."""
    h = h.dropna(subset=["Close"])
    if len(h) < 400:
        return None
    dag = h.index.normalize()
    nr = h.groupby(dag).cumcount()
    ant = h.groupby(dag)["Close"].transform("size")
    full = ant >= ant.median() - 1
    g = h[full.to_numpy()]
    dag, nr = dag[full.to_numpy()], nr[full.to_numpy()]
    rader = []
    for d, x in g.groupby(dag):
        o, hi, lo, c, v = (x[k].to_numpy() for k in ("Open", "High", "Low", "Close", "Volume"))
        if len(o) < 5 or not np.isfinite(o[0]) or o[0] <= 0:
            continue
        h1, l1, c1 = hi[0], lo[0], c[0]
        slutt = c[-1]
        # ORB: første senere time som går over h1
        orb = np.nan
        for k in range(1, len(o)):
            if hi[k] > h1:
                inn = max(h1, o[k])
                stoppet = False
                ut = slutt
                # samme time: regnes som stoppet hvis timen også gikk under l1 (forsiktig)
                for j in range(k, len(o)):
                    if lo[j] < l1 and (j > k or lo[j] < l1):
                        ut = min(l1, o[j]) if j > k else l1
                        stoppet = True
                        break
                orb = ut / inn - 1
                break
        rader.append((d, o[0], h1, l1, c1, slutt, v[0], orb, c[-2] if len(c) > 1 else np.nan, o[-1]))
    t = pd.DataFrame(rader, columns=["dato", "o0", "h1", "l1", "c1", "slutt", "v1", "orb", "c_nest_sist", "o_sist"]).set_index("dato")
    t["forrige"] = t.slutt.shift(1)
    t["gap"] = t.o0 / t.forrige - 1
    t["r1"] = t.c1 / t.o0 - 1
    t["rest"] = t.slutt / t.c1 - 1
    t["dag_oc"] = t.slutt / t.o0 - 1
    t["v1_rel"] = t.v1 / t.v1.rolling(20, min_periods=10).median().shift(1)
    t["hittil"] = t.c_nest_sist / t.forrige - 1
    t["siste"] = t.slutt / t.o_sist - 1
    return t.iloc[21:]


def test(marked: str) -> pd.DataFrame:
    H = pickle.load(open(f"{UT}/intradag_{marked}_1h.pkl", "rb"))
    deler = []
    for tk, h in H.items():
        t = dagstabell(h)
        if t is not None:
            deler.append(t.assign(ticker=tk))
    T = pd.concat(deler)
    T = T[(T.gap.abs() < 0.3) & (T.dag_oc.abs() < 0.3)]
    kost = KOST[marked]
    S = {
        "ORB": (T.orb.notna(), "orb"),
        "ORB+vol": (T.orb.notna() & (T.v1_rel >= 2), "orb"),
        "ORB+gap": (T.orb.notna() & (T.gap >= 0.01), "orb"),
        "ORB+vol+gap": (T.orb.notna() & (T.v1_rel >= 2) & (T.gap >= 0.01), "orb"),
        "MOM1 (1. time ≥ +2 %)": (T.r1 >= 0.02, "rest"),
        "REV1 (1. time ≤ −2 %)": (T.r1 <= -0.02, "rest"),
        "GAPOPP ≥ 3 %": (T.gap >= 0.03, "dag_oc"),
        "GAPNED ≥ 3 %": (T.gap <= -0.03, "dag_oc"),
        "SISTE (dag ≥ +2 %)": (T.hittil >= 0.02, "siste"),
        "SISTE (dag ≤ −2 %)": (T.hittil <= -0.02, "siste"),
    }
    midt = T.index.sort_values()[len(T) // 2]
    rader = []
    for navn, (maske, kol) in S.items():
        x = T.loc[maske, kol].dropna()
        a, b = x[x.index <= midt], x[x.index > midt]
        rader.append({"strategi": navn, "handler": len(x), "brutto %": x.mean() * 100, "netto %": (x.mean() - kost) * 100,
                      "treff % (netto)": (x > kost).mean() * 100, "netto 1. halvdel": (a.mean() - kost) * 100,
                      "netto 2. halvdel": (b.mean() - kost) * 100})
    ut = pd.DataFrame(rader).set_index("strategi")
    print(f"\n=== {marked}: {T.ticker.nunique()} aksjer, {T.index.min().date()} – {T.index.max().date()}, "
          f"{len(T):,} aksjedager, kostnad {kost * 100:.2f} % per handel ===")
    print(ut.round(2).to_string())
    return ut


if __name__ == "__main__":
    pd.set_option("display.width", 200)
    for m in sys.argv[1:]:
        test(m).to_csv(f"{UT}/intradag_resultat_{m}.csv")
