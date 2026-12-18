import warnings, sys; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from joblib import Parallel, delayed
from backtest.portefolje import sim_v2 as V, sim_portefolje as S, ledere
H0 = V.tillegg()
PER = {"17-22": ("2017-06-01", "2022-12-31"), "23-26": ("2023-01-01", "2026-12-31"), "HELE": ("2017-06-01", "2026-12-31")}
def vis(navn, ev, n=60, **kw):
    H = {**H0, "ev": ev}
    o = {}
    for per, (fra, til) in PER.items():
        r = np.array(Parallel(n_jobs=4)(delayed(lambda s: (lambda x: (x["CAGR"], x["MaxDD"], x["Handler"]))(S.nokkel(*V.kjor(H, skip=0.25, seed=s, fra=fra, til=til, **kw))))(s) for s in range(n)))
        o[per] = (np.median(r[:, 0]), np.percentile(r[:, 0], 10), np.median(r[:, 1]), np.median(r[:, 2]))
    print(f"{navn:38s} " + " | ".join(f"{k} {v[0]:5.1%} (p10 {v[1]:5.1%}) DD {v[2]:5.1%} n{v[3]:.0f}" for k, v in o.items()), flush=True)
for rs, nt in [(90, 0.10), (80, 0.10), (95, 0.05), (90, 0.05)]:
    ev = ledere.lag(rs_min=rs, naer_topp=nt)
    vis(f"Ledere RS>={rs} innen {nt:.0%} av topp", ev, typer=("LED",), risiko=0.02, maks_vekt=0.25)
ev = ledere.lag()
vis("Ledere 90/10 + fond", ev, typer=("LED",), risiko=0.02, maks_vekt=0.25, fond=True)
both = pd.concat([H0["ev"], ev])
vis("K2 + Ledere (SMA150)", both, typer=("40D","VCP","LED"))
vis("K2 + Ledere + fond", both, typer=("40D","VCP","LED"), fond=True)
