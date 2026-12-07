"""Runde 3 (Oslo): nye filtre mot stopp-tap + exit-varianter, walk-forward 2020–26.
    PYTHONPATH=. python -m backtest.k3dev.runde3
"""
import warnings; warnings.filterwarnings("ignore")
import os
import numpy as np, pandas as pd
from .. import sweep
from . import felles as F, data as D, sim as S
from .optimaliser import walk_forward

UT = os.path.join(os.path.dirname(__file__), "resultater")
EXITS = {
    "chand5": dict(trail=None, chand=5),
    "chand4": dict(trail=None, chand=4),
    "chand6": dict(trail=None, chand=6),
    "chand5+feil3": dict(trail=None, chand=5, feil_dager=3),
    "chand5+be2": dict(trail=None, chand=5, be_R=2),
    "chand5+tid10": dict(trail=None, chand=5, tid_dager=10, tid_R=0),
    "chand5+tid20_1R": dict(trail=None, chand=5, tid_dager=20, tid_R=1),
    "chand5 stopp5": dict(trail=None, chand=5, stopp_maks=.05),
    "chand5 stopp10": dict(trail=None, chand=5, stopp_maks=.10),
    "SMA50": dict(),
}
GE = {"volratio": [0, 1.4, 2.0], "tt": [5, 6], "close_pos": [0, 0.5, 0.75], "idx50": [0, 1], "idx200": [0, 1]}
LE = {"atr_kontr": [1.0, 0.9, 0.8], "rs": [100, 90], "atr_pct": [1, 0.04, 0.03], "dag_avk": [1, 0.06, 0.04]}


def hendelser():
    f = "/tmp/k3_r3.pkl"
    if os.path.exists(f):
        return pd.read_pickle(f)
    alle = D.last("oslo"); data = D.aksjer(alle, "oslo"); e = F.ev("oslo")
    e = e[(e.type == "40d") & (e.n == 40) & (e.ext <= .05) & (e.tt >= 5) & (e.atr_kontr <= 1.0)].reset_index(drop=True)
    ix = alle["OSEBX.OL"]
    c, s50, s200 = (ix[k].reindex(e.dato.values).to_numpy() for k in ("Close", "SMA50", "SMA200"))
    e["idx50"] = (c > s50).astype(float); e["idx200"] = (c > s200).astype(float)
    e["sett"] = 0
    st = S.stopp_ref(e)
    for k, kw in enumerate(EXITS.values()):
        r = S.simuler(data, e, st, **kw)
        e[f"R{k}"], e[f"P{k}"] = r.R.to_numpy(), r.pct.to_numpy()
    e.to_pickle(f)
    return e


def main():
    e = hendelser()
    R = e[[f"R{k}" for k in range(len(EXITS))]].to_numpy(); P = e[[f"P{k}" for k in range(len(EXITS))]].to_numpy()
    kombi, st = sweep.kjor_grid(e, R, P, "sett", GE, LE, trender=[0], exits=range(len(EXITS)))
    np.save("/tmp/k3_r3_st.npy", st); kombi.to_pickle("/tmp/k3_r3_kombi.pkl")
    wf = walk_forward(kombi, st)
    wf.to_csv(f"{UT}/walkforward_runde3.csv", index=False)
    pd.set_option("display.width", 300); pd.set_option("display.max_colwidth", 300)
    print(wf.drop(columns="B_kombi").round(2).to_string())
    for _, r in wf.iterrows():
        print(r.aar, {k: v for k, v in r.B_kombi.items() if k not in ("sett", "trend")})
    print("WF-A OOS:", (wf.A_n * wf.A_expR).sum() / wf.A_n.sum(), wf.A_n.sum())
    print("WF-B OOS:", (wf.B_n * wf.B_expR).sum() / wf.B_n.sum(), wf.B_n.sum())
    # Hvert nytt valg alene, rundt P3 (alt annet = P3), hele perioden og per år
    aar = np.arange(st.shape[1]) + 2016
    p3 = dict(volratio=1.4, tt=5, close_pos=0, idx50=0, idx200=0, atr_kontr=0.9, rs=90, atr_pct=1, dag_avk=1, exit=0)
    def vis(**ed):
        d = {**p3, **ed}; m = np.ones(len(kombi), bool)
        for k, v in d.items(): m &= np.isclose(kombi[k], v)
        c = np.flatnonzero(m)[0]
        s = sweep.oppsummer(st, aar >= 2017).iloc[c]; s1 = sweep.oppsummer(st, (aar >= 2017) & (aar <= 2022)).iloc[c]
        s2 = sweep.oppsummer(st, aar >= 2023).iloc[c]
        py = [st[c, y - 2016, 1] / max(st[c, y - 2016, 0], 1) for y in range(2017, 2027)]
        return f"n={s.n:4.0f} R={s.expR:+.2f} win={s.win:.2f} | 17–22 {s1.expR:+.2f} | 23–26 {s2.expR:+.2f} | år>0 {sum(p > 0 for p in py)}/10"
    print("P3", vis())
    for k, vals in [("close_pos", [0.5, 0.75]), ("idx50", [1]), ("idx200", [1]), ("atr_pct", [0.04, 0.03]),
                    ("dag_avk", [0.06, 0.04]), ("volratio", [0, 2]), ("tt", [6]), ("atr_kontr", [1.0, 0.8]), ("rs", [100]),
                    ("exit", list(range(1, len(EXITS))))]:
        for v in vals:
            lab = list(EXITS)[v] if k == "exit" else v
            print(f"  {k}={lab}", vis(**{k: v}))


if __name__ == "__main__":
    main()
