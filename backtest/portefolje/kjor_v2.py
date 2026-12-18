import warnings; warnings.filterwarnings("ignore")
import numpy as np
from joblib import Parallel, delayed
from backtest.portefolje import sim_v2 as V, sim_portefolje as S
H = V.tillegg()
PER = {"17-22": ("2017-06-01", "2022-12-31"), "23-26": ("2023-01-01", "2026-12-31"), "HELE": ("2017-06-01", "2026-12-31")}
def mc(kw, n=60):
    out = {}
    for per, (fra, til) in PER.items():
        r = Parallel(n_jobs=4)(delayed(lambda s: (lambda x: (x["CAGR"], x["MaxDD"]))(S.nokkel(*V.kjor(H, skip=0.25, seed=s, fra=fra, til=til, **kw))))(s) for s in range(n))
        r = np.array(r); out[per] = (np.median(r[:, 0]), np.percentile(r[:, 0], 10), np.median(r[:, 1]))
    return out
def vis(navn, **kw):
    o = mc(kw)
    print(f"{navn:34s} " + " | ".join(f"{k} {v[0]:5.1%} (p10 {v[1]:5.1%}) DD {v[2]:5.1%}" for k, v in o.items()), flush=True)
import sys
for navn, kw in eval(sys.argv[1]):
    vis(navn, **kw)
