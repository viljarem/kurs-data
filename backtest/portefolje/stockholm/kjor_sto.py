"""Uavhengig kontroll: samme K2 + SMA150-regler på Stockholmsbørsen (data modellen aldri er tilpasset).
Ekstra kostnad: 0,25 % valutapåslag per side (NOK -> SEK)."""
import warnings; warnings.filterwarnings("ignore")
import os, pickle, numpy as np, pandas as pd
from joblib import Parallel, delayed
from backtest import forbered, signaler, sim
from backtest.portefolje import sim_v2 as V, sim_portefolje as S

def data_sto():
    d = pd.read_pickle("/tmp/sto.pkl").stack(level=1, future_stack=True).reset_index()
    d.columns.name = None; d = d.rename(columns={"level_1": "Ticker"})
    d = d.dropna(subset=["Close", "High", "Low", "Open"]); d = d[(d.Close > 0) & (d.High >= d.Low)]
    return forbered.forbered(d[["Date", "Ticker", "Open", "High", "Low", "Close", "Volume"]])

def hendelser_sto(data, trail):
    cache = f"/tmp/sto_ev_{trail}.pkl"
    if os.path.exists(cache): return pickle.load(open(cache, "rb"))
    b0 = signaler.brudd_hendelser(data, vinduer=(40,)); v0 = signaler.vcp_hendelser(data)
    e40 = b0[(b0.volratio >= 3.0) & (b0.dybde <= 0.20) & (b0.ext <= 0.03) & (b0.tt >= 6) & (b0.omsetning >= 500_000)].assign(type="40D")
    evc = v0[(v0.siste_dyp <= 0.10) & (v0.volratio >= 1.4) & (v0.tt >= 6) & (v0.ext <= 0.03) & (v0.omsetning >= 500_000)].assign(base_lav=lambda x: x.siste_bunn, type="VCP")
    ev = pd.concat([e40, evc], ignore_index=True); sim.KOST = 0.0
    ev = sim.simuler(data, ev, 0.07, trail).dropna(subset=["pct"])
    rows = []
    for t, g in ev.groupby("ticker"):
        d = data[t]; idx = d.index; o = d["Open"].to_numpy()
        rows.append(g.assign(inn_dato=idx[g.i + 1], ut_dato=idx[g.ut_i.clip(upper=len(idx) - 1)], inn=o[g.i + 1],
                             stop=np.maximum(g.base_lav.to_numpy(), o[g.i + 1] * 0.93)))
    ev = pd.concat(rows).sort_values(["inn_dato", "rs"], ascending=[True, False]).drop_duplicates(["ticker", "inn_dato"])
    ev["ut_px"] = ev.inn * (1 + ev.pct)
    pickle.dump(ev, open(cache, "wb")); return ev

data = data_sto()
close = pd.DataFrame({t: d["Close"] for t, d in data.items()})
H0 = V.tillegg()  # for OSEBX-serien (fond for ledig kontant)
osebx = H0["osebx"].reindex(close.index).ffill()
import yfinance as yf
omx = yf.download("^OMX", start="2017-01-01", progress=False, auto_adjust=True)["Close"].squeeze().dropna()
PER = {"17-22": ("2017-06-01", "2022-12-31"), "23-26": ("2023-01-01", "2026-12-31"), "HELE": ("2017-06-01", "2026-12-31")}
for s, (fra, til) in PER.items():
    x = omx.loc[fra:til]; y = (x.index[-1] - x.index[0]).days / 365.25
    print(f"OMXS30 (uten utbytte) {s}: CAGR {(x.iloc[-1]/x.iloc[0])**(1/y)-1:.1%} MaxDD {(x/x.cummax()-1).min():.1%}")
cl_ew = close.loc["2017-06-01":]; ew = (cl_ew.pct_change(fill_method=None).clip(-0.5, 1).mean(axis=1).fillna(0) + 1).cumprod()
print(f"Likevektet Stockholm-univers HELE: CAGR {ew.iloc[-1]**(1/((ew.index[-1]-ew.index[0]).days/365.25))-1:.1%}")
for trail in ["SMA50", "SMA150"]:
    ev = hendelser_sto(data, trail)
    H = {"ev": ev, "close": close, "osebx": osebx}
    for navn, kw in [("", {}), (" + fond", dict(fond=True))]:
        o = {}
        for per, (fra, til) in PER.items():
            r = np.array(Parallel(n_jobs=4)(delayed(lambda sd: (lambda x: (x["CAGR"], x["MaxDD"], x["Handler"]))(S.nokkel(*V.kjor(H, skip=0.25, seed=sd, fra=fra, til=til, slip=0.0045, **kw))))(sd) for sd in range(60)))
            o[per] = (np.median(r[:, 0]), np.percentile(r[:, 0], 10), np.median(r[:, 1]), np.median(r[:, 2]))
        print(f"STO K2 exit<{trail}{navn:8s} " + " | ".join(f"{k} {v[0]:5.1%} (p10 {v[1]:5.1%}) DD {v[2]:5.1%} n{v[3]:.0f}" for k, v in o.items()), flush=True)
