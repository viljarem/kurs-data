"""Walk-forward av hele porteføljemodellen.

For hvert testår Y: velg parametre KUN fra årene før Y (ekspanderende vindu), bruk dem i år Y.
Testårene lenkes sammen til én ren out-of-sample-kurve.

Parametervalg (robust, som backtest/kjor_kalibrering.walk_forward): for hver parameter velges verdien med
høyest MEDIAN treningsscore over alle kombinasjoner av de andre parametrene. Score = CAGR / max(|MaxDD|, 10 %).

Forenkling: hver kombinasjon kjøres én gang kontinuerlig over hele perioden, og årets avkastning hentes fra
den kurven. Posisjoner som er åpne ved årsskiftet følger med, slik de ville gjort i virkeligheten.

    python -m backtest.portefolje.walkforward oslo
    python -m backtest.portefolje.walkforward stockholm
"""
from __future__ import annotations
import sys, os, pickle, itertools, warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from joblib import Parallel, delayed
from backtest import forbered, signaler, sim
from backtest.portefolje import sim_v2 as V

GRID = dict(trail=["SMA50", "SMA100", "SMA150", "SMA200"], typer=["40D", "VCP", "begge"], tt=[6, 7],
            vol=["los", "streng"], maks_pos=[4, 6], fond=[False, True])
VOL = {"los": {"40D": 2.0, "VCP": 1.4}, "streng": {"40D": 3.0, "VCP": 2.0}}

def last(marked):
    if marked == "oslo":
        data = forbered.forbered(forbered.last_priser()); slip = 0.002
    else:
        d = pd.read_pickle("/tmp/sto.pkl").stack(level=1, future_stack=True).reset_index()
        d.columns.name = None; d = d.rename(columns={"level_1": "Ticker"})
        d = d.dropna(subset=["Close", "High", "Low", "Open"]); d = d[(d.Close > 0) & (d.High >= d.Low)]
        data = forbered.forbered(d[["Date", "Ticker", "Open", "High", "Low", "Close", "Volume"]]); slip = 0.0045
    for d in data.values(): d["SMA100"] = d["Close"].rolling(100).mean()
    return data, slip

def raa_hendelser(data, marked):
    cache = f"/tmp/wf_raa_{marked}.pkl"
    if os.path.exists(cache): return pickle.load(open(cache, "rb"))
    b0 = signaler.brudd_hendelser(data, vinduer=(40,)); v0 = signaler.vcp_hendelser(data)
    e40 = b0[(b0.volratio >= 2.0) & (b0.dybde <= 0.20) & (b0.ext <= 0.03) & (b0.tt >= 6) & (b0.omsetning >= 500_000)].assign(type="40D")
    evc = v0[(v0.siste_dyp <= 0.10) & (v0.volratio >= 1.4) & (v0.tt >= 6) & (v0.ext <= 0.03) & (v0.omsetning >= 500_000)].assign(base_lav=lambda x: x.siste_bunn, type="VCP")
    ev0 = pd.concat([e40, evc], ignore_index=True); sim.KOST = 0.0
    ut = {}
    for trail in GRID["trail"]:
        ev = sim.simuler(data, ev0.copy(), 0.07, trail).dropna(subset=["pct"])
        rows = []
        for t, g in ev.groupby("ticker"):
            d = data[t]; idx = d.index; o = d["Open"].to_numpy()
            rows.append(g.assign(inn_dato=idx[g.i + 1], ut_dato=idx[g.ut_i.clip(upper=len(idx) - 1)], inn=o[g.i + 1],
                                 stop=np.maximum(g.base_lav.to_numpy(), o[g.i + 1] * 0.93)))
        ev = pd.concat(rows); ev["ut_px"] = ev.inn * (1 + ev.pct)
        ut[trail] = ev
    pickle.dump(ut, open(cache, "wb")); return ut

def filtrer(ev, k):
    m = ev.tt >= k["tt"]
    v = VOL[k["vol"]]
    m &= ((ev.type == "40D") & (ev.volratio >= v["40D"])) | ((ev.type == "VCP") & (ev.volratio >= v["VCP"]))
    if k["typer"] != "begge": m &= ev.type == k["typer"]
    e = ev[m].sort_values(["inn_dato", "rs"], ascending=[True, False]).drop_duplicates(["ticker", "inn_dato"])
    return e

def kjor_kombi(H, ev_trail, k, slip, fra):
    e = filtrer(ev_trail[k["trail"]], k)
    eq, T, kost = V.kjor({**H, "ev": e}, typer=("40D", "VCP"), maks_pos=k["maks_pos"], fond=k["fond"], slip=slip, fra=fra)
    return eq

def score(eq):
    if len(eq) < 50: return np.nan
    y = (eq.index[-1] - eq.index[0]).days / 365.25
    cagr = (eq.iloc[-1] / eq.iloc[0]) ** (1 / y) - 1
    dd = (eq / eq.cummax() - 1).min()
    return cagr / max(abs(dd), 0.10)

def main(marked):
    data, slip = last(marked)
    close = pd.DataFrame({t: d["Close"] for t, d in data.items()})
    H0 = V.tillegg()
    H = {"close": close, "osebx": H0["osebx"].reindex(close.index).ffill()}
    evt = raa_hendelser(data, marked)
    fra = "2017-06-01" if marked == "oslo" else "2016-07-01"
    kombi = [dict(zip(GRID, v)) for v in itertools.product(*GRID.values())]
    kurver = Parallel(n_jobs=4)(delayed(kjor_kombi)(H, evt, k, slip, fra) for k in kombi)
    R = pd.DataFrame({i: e.pct_change().fillna(0) for i, e in enumerate(kurver)})
    K = pd.DataFrame(kombi)
    aar = sorted(set(R.index.year))
    forste = aar[0] + 3 if marked == "oslo" else aar[0] + 3
    oos = []; logg = []
    for Y in [a for a in aar if a >= forste]:
        tr = R[R.index.year < Y]
        sc = pd.Series({i: score((1 + tr[i]).cumprod()) for i in R.columns})
        valg = {c: pd.concat([K, sc.rename("s")], axis=1).groupby(c)["s"].median().idxmax() for c in GRID}
        i = K.index[(K[list(GRID)] == pd.Series(valg)).all(axis=1)][0]
        r = R.loc[R.index.year == Y, i]; oos.append(r)
        beste_i = sc.idxmax()
        logg.append({"aar": Y, **valg, "oos_avk": (1 + r).prod() - 1,
                     "beste_kombi_i_ettertid_avk": (1 + R.loc[R.index.year == Y].iloc[:, :]).prod().max() - 1})
    oos = pd.concat(oos); eq = (1 + oos).cumprod() * 20_000
    L = pd.DataFrame(logg)
    y = (eq.index[-1] - eq.index[0]).days / 365.25
    print(f"\n=== WALK-FORWARD {marked.upper()} {eq.index[0].date()} – {eq.index[-1].date()} ===")
    print(L.to_string(index=False, formatters={"oos_avk": "{:.1%}".format, "beste_kombi_i_ettertid_avk": "{:.1%}".format}))
    print(f"OOS: CAGR {(eq.iloc[-1]/eq.iloc[0])**(1/y)-1:.1%}  MaxDD {(eq/eq.cummax()-1).min():.1%}  20 000 -> {eq.iloc[-1]:,.0f}")
    # referanser i samme periode
    idx = H["osebx"].loc[eq.index[0]:eq.index[-1]] if marked == "oslo" else None
    if idx is not None:
        print(f"OSEBX samme periode: CAGR {(idx.iloc[-1]/idx.iloc[0])**(1/y)-1:.1%}  MaxDD {(idx/idx.cummax()-1).min():.1%}")
    # fordeling over alle kombinasjoner i testperioden (hva «tilfeldig valg» ville gitt)
    alle = (1 + R.loc[eq.index[0]:]).prod() ** (1 / y) - 1
    print(f"Alle 192 kombinasjoner i testperioden: median {alle.median():.1%}, 10% {alle.quantile(.1):.1%}, 90% {alle.quantile(.9):.1%}")
    os.makedirs("backtest/portefolje/resultater", exist_ok=True)
    L.to_csv(f"backtest/portefolje/resultater/walkforward_{marked}.csv", index=False)
    eq.to_csv(f"backtest/portefolje/resultater/walkforward_{marked}_kurve.csv")
    pickle.dump((R, K), open(f"/tmp/wf_R_{marked}.pkl", "wb"))

if __name__ == "__main__":
    main(sys.argv[1])
