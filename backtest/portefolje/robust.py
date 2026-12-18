"""Monte Carlo: dropp 25 % av signalene tilfeldig og stokk prioritet, 200 ganger per oppsett."""
import numpy as np, pandas as pd, warnings; warnings.filterwarnings("ignore")
from backtest.portefolje import hendelser, sim_portefolje as S
from joblib import Parallel, delayed
oppsett = {"5 pos 1,5%": dict(), "3 pos 40%": dict(maks_pos=3, maks_vekt=0.40, min_pos=6000, risiko=0.02),
           "4 pos 30% 2%": dict(maks_pos=4, maks_vekt=0.30, min_pos=5000, risiko=0.02)}
def en(H, kw, seed, fra, til):
    r = S.nokkel(*S.kjor(H, skip=0.25, seed=seed, fra=fra, til=til, **kw)); return r["CAGR"], r["MaxDD"]
for trail in ["SMA50", "SMA150", "SMA200"]:
    H = hendelser.lag(trail=trail)
    for navn, kw in oppsett.items():
        for per, (fra, til) in {"17-22": ("2017-06-01", "2022-12-31"), "23-26": ("2023-01-01", "2026-12-31"), "HELE": ("2017-06-01", "2026-12-31")}.items():
            out = np.array(Parallel(n_jobs=4)(delayed(en)(H, kw, s, fra, til) for s in range(120)))
            c, d = out[:, 0], out[:, 1]
            print(f"{trail:6s} {navn:13s} {per}: CAGR median {np.median(c):6.1%} [10%: {np.percentile(c,10):6.1%}, 90%: {np.percentile(c,90):6.1%}]  andel>OSEBX-ish(10%) {np.mean(c>0.10):.0%}  MaxDD median {np.median(d):6.1%} verst10% {np.percentile(d,10):6.1%}")
