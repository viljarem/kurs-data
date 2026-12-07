"""Runde 2: parametersøk + walk-forward kun på Oslo.
    PYTHONPATH=. python -m backtest.k3dev.optimaliser
Hver hendelse simuleres med alle exit-varianter én gang; grid-sweepen (sweep._kjor) teller
per år, så walk-forward kan velge på år < Y og måle på år Y uten ny simulering.
"""
import warnings; warnings.filterwarnings("ignore")
import os, itertools
import numpy as np, pandas as pd
from .. import sweep
from . import felles as F, data as D, sim as S

UT = os.path.join(os.path.dirname(__file__), "resultater")
EXITS = {
    "SMA50 7%": dict(),
    "SMA50 10%": dict(stopp_maks=.10),
    "SMA50 5%": dict(stopp_maks=.05),
    "EMA21 7%": dict(trail="EMA21"),
    "chand5 7%": dict(trail=None, chand=5),
    "chand3 7%": dict(trail=None, chand=3),
    "SMA50+feil3": dict(feil_dager=3),
    "SMA50+tid10": dict(tid_dager=10, tid_R=0),
}
GE = {"volratio": [0, 1.4, 2.0, 3.0], "tt": [0, 5, 6, 7], "close_pos": [0, 0.5]}
LE = {"atr_kontr": [9, 1.0, 0.9, 0.8, 0.7], "ext": [0.03, 0.05], "sma50_pct": [9, 0.15],
      "rs": [100, 90], "dybde": [1, 0.25]}
SETT = ["40d n20", "40d n40", "40d n60", "vcp"]


def hendelser_med_utfall():
    f = "/tmp/k3_opt_oslo.pkl"
    if os.path.exists(f):
        return pd.read_pickle(f)
    data = D.aksjer(D.last("oslo"), "oslo"); e = F.ev("oslo")
    e = e[(e.type == "vcp") | e.n.isin([20, 40, 60])].reset_index(drop=True)
    e["sett"] = np.where(e.type == "vcp", 3, e.n.map({20: 0, 40: 1, 60: 2}).fillna(0)).astype(int)
    st = S.stopp_ref(e)
    for k, (navn, kw) in enumerate(EXITS.items()):
        r = S.simuler(data, e, st, **kw)
        e[f"R{k}"], e[f"P{k}"] = r.R.to_numpy(), r.pct.to_numpy()
    e.to_pickle(f)
    return e


def grid(e):
    R = e[[f"R{k}" for k in range(len(EXITS))]].to_numpy()
    P = e[[f"P{k}" for k in range(len(EXITS))]].to_numpy()
    return sweep.kjor_grid(e, R, P, "sett", GE, LE, trender=[0], exits=range(len(EXITS)))


def walk_forward(kombi, st, forste=2020, min_n_aar=15):
    aar = np.arange(st.shape[1]) + 2016
    out = []
    for Y in range(forste, aar.max() + 1):
        tr = sweep.oppsummer(st, (aar >= 2017) & (aar < Y))
        kk = pd.concat([kombi, tr], axis=1)
        kk = kk[kk.n >= min_n_aar * (Y - 2017)]
        # A) robust: per parameter verdien med høyest median expR
        valgA = {c: kk.groupby(c)["expR"].median().idxmax() for c in kombi.columns if c != "trend"}
        mA = np.ones(len(kombi), bool)
        for c, v in valgA.items():
            mA &= (kombi[c] == v).to_numpy()
        # B) beste enkeltkombinasjon på nedre grense (expR − SE)
        cB = kk.lb.idxmax()
        te = sweep.oppsummer(st, aar == Y)
        cA = np.flatnonzero(mA)[0]
        out.append({"aar": Y, **{f"A_{k}": v for k, v in valgA.items()},
                    "A_n": te.n[cA], "A_expR": te.expR[cA], "A_tren": tr.expR[cA],
                    "B_kombi": kombi.loc[cB].to_dict(), "B_n": te.n[cB], "B_expR": te.expR[cB]})
    return pd.DataFrame(out)


def main():
    e = hendelser_med_utfall()
    kombi, st = grid(e)
    np.save("/tmp/k3_opt_st.npy", st); kombi.to_pickle("/tmp/k3_opt_kombi.pkl")
    wf = walk_forward(kombi, st)
    wf.to_csv(f"{UT}/walkforward_oslo.csv", index=False)
    pd.set_option("display.width", 300); pd.set_option("display.max_colwidth", 200)
    print(wf.drop(columns="B_kombi").round(2).to_string())
    for _, r in wf.iterrows():
        print(r.aar, r.B_kombi)


if __name__ == "__main__":
    main()
