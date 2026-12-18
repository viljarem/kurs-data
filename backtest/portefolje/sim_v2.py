"""V2-porteføljesimulator: K2-signaler med salg under SMA150 pluss fire tillegg:
  prio      – rekkefølge når flere signaler kommer samme dag ("rs" eller "40d_forst")
  pyramide  – kjøp en ekstra post når posisjonen står pyr_pst over kjøpskurs (én gang), selges sammen med hovedposten
  fond      – ledig kontant står i indeksfond (OSEBX minus 0,2 %/år, ingen kurtasje)
  dd_brems  – halver risiko per handel når kontoen er mer enn dd_grense under toppen
"""
from __future__ import annotations
import os, pickle, numpy as np, pandas as pd
from backtest import forbered
from backtest.portefolje import hendelser

def tillegg(trail="SMA150", stop_pct=0.07):
    """Legger på dato for første close >= kjøpskurs·(1+x) før salg, for x i 10/15/20/30 %."""
    cache = f"/tmp/v2_{trail}_{stop_pct}.pkl"
    if os.path.exists(cache): return pickle.load(open(cache, "rb"))
    H = hendelser.lag(trail=trail, stop_pct=stop_pct)
    data = forbered.forbered(forbered.last_priser())
    ev = H["ev"].copy()
    for x in (0.10, 0.15, 0.20, 0.30):
        di, pi = [], []
        for _, e in ev.iterrows():
            d = data[e.ticker]; c = d["Close"].to_numpy(); o = d["Open"].to_numpy()
            j0, j1 = e.i + 1, min(e.ut_i, len(c) - 1)
            hit = np.flatnonzero(c[j0:j1] >= e.inn * (1 + x))
            if len(hit) and j0 + hit[0] + 1 < j1:
                k = j0 + hit[0] + 1  # kjøp neste åpning
                di.append(d.index[k]); pi.append(o[k])
            else:
                di.append(pd.NaT); pi.append(np.nan)
        ev[f"pyr_dato_{int(x*100)}"] = di; ev[f"pyr_inn_{int(x*100)}"] = pi
    # sluttkurs ved salg (for å regne verdien av tilleggsposten)
    ev["ut_px"] = ev.inn * (1 + ev.pct)
    import yfinance as yf
    o = yf.download("OSEBX.OL", start="2016-01-01", progress=False, auto_adjust=True)["Close"].squeeze().dropna()
    H = {**H, "ev": ev, "osebx": o.reindex(H["close"].index).ffill()}
    pickle.dump(H, open(cache, "wb")); return H

STD = dict(kapital=20_000, min_kurt=29, pst_kurt=0.0015, slip=0.002, risiko=0.015, maks_vekt=0.30, maks_pos=5,
           min_pos=3_000, typer=("40D", "VCP"), prio="rs", pyramide=None, pyr_andel=0.5, fond=False,
           fond_kost=0.002, dd_brems=None, vcp_risiko=None, fra="2017-06-01", til="2026-12-31", skip=0.0, seed=None, maks_pos_aar=None)

def kjor(H, **kw):
    p = {**STD, **kw}
    ev = H["ev"]; ev = ev[ev.type.isin(p["typer"]) & (ev.inn_dato >= p["fra"]) & (ev.inn_dato <= p["til"])]
    if p["skip"] > 0:
        rng = np.random.default_rng(p["seed"]); ev = ev[rng.random(len(ev)) >= p["skip"]]
        ev = ev.assign(_r=rng.random(len(ev)))
    else:
        ev = ev.assign(_r=0.0)
    ev = ev.assign(_p=(ev.type != "40D").astype(int) if p["prio"] == "40d_forst" else 0)
    ev = ev.sort_values(["inn_dato", "_p", "rs" if p["skip"] == 0 else "_r"], ascending=[True, True, False])
    fee = lambda v: max(p["min_kurt"], p["pst_kurt"] * v) + p["slip"] * v
    cl = H["close"].ffill(); dates = cl.loc[p["fra"]:p["til"]].index
    idx_r = H["osebx"].pct_change().fillna(0) - p["fond_kost"] / 252
    by_in = {d: g for d, g in ev.groupby("inn_dato")}
    pk = f"pyr_dato_{int(p['pyramide']*100)}" if p["pyramide"] else None
    pyr_by = {}
    cash = p["kapital"]; pos = {}; eq = []; T = []; kost = 0.0; topp = cash
    for d in dates:
        if p["fond"] and cash > 0: cash *= 1 + idx_r.at[d]
        for t in [t for t, q in pos.items() if q["ut"] <= d]:
            q = pos.pop(t); v = q["n"] * q["ut_px"] + q["n2"] * q["ut_px"]; f = fee(q["n"] * q["ut_px"]) + (fee(q["n2"] * q["ut_px"]) if q["n2"] else 0)
            cash += v - f; kost += f
            T.append(dict(ticker=t, type=q["type"], inn_dato=q["d0"], ut_dato=d, ret=(v - f) / q["kost"] - 1, pnl=v - f - q["kost"], belop=q["kost"]))
        mtm = cash + sum((q["n"] + q["n2"]) * cl.at[d, t] for t, q in pos.items())
        topp = max(topp, mtm)
        # pyramide
        if pk:
            for t, q in pos.items():
                if q["n2"] == 0 and q["pyr_d"] is not pd.NaT and q["pyr_d"] == d:
                    n2 = int(min(q["n"] * q["inn"] * p["pyr_andel"], cash - 60) / q["pyr_px"])
                    if n2 * q["pyr_px"] >= 2000:
                        v = n2 * q["pyr_px"]; f = fee(v); cash -= v + f; kost += f; q["n2"] = n2; q["kost"] += v + f
        mp = p["maks_pos_aar"].get(d.year, p["maks_pos"]) if p["maks_pos_aar"] else p["maks_pos"]
        if d in by_in and len(pos) < mp:
            for _, e in by_in[d].iterrows():
                if len(pos) >= mp or e.ticker in pos: continue
                r = p["risiko"]
                if p["vcp_risiko"] is not None and e.type == "VCP": r = p["vcp_risiko"]
                if p["dd_brems"] and mtm < topp * (1 - p["dd_brems"]): r /= 2
                rps = e.inn - e.stop
                if not rps > 0: continue
                n = int(min(r * mtm / rps, p["maks_vekt"] * mtm / e.inn, (cash - 60) / e.inn))
                if n <= 0 or n * e.inn < p["min_pos"]: continue
                v = n * e.inn; f = fee(v); cash -= v + f; kost += f
                pos[e.ticker] = dict(n=n, n2=0, inn=e.inn, ut_px=e.ut_px, ut=e.ut_dato, d0=d, kost=v + f, type=e.type,
                                     pyr_d=e[pk] if pk else pd.NaT, pyr_px=e[pk.replace("dato", "inn")] if pk else np.nan)
        eq.append(cash + sum((q["n"] + q["n2"]) * cl.at[d, t] for t, q in pos.items()))
    return pd.Series(eq, index=dates), pd.DataFrame(T), kost
