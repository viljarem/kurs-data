"""portefolje.py – kopi av porteføljesimuleringen for K2 (prosjektmappen portefolje/kode) med
valgbar exit: "sma50" (K2) eller "chand5" (close < høyeste close siden kjøp − 5×ATR14).
Kalender = indeksens datoer (kal). Alt annet som K2-simuleringen: risiko 1,25 %, maks 25 %, maks 5 pos.
"""
from __future__ import annotations
import sys, warnings, pickle, os
import numpy as np, pandas as pd
warnings.filterwarnings("ignore")
sys.path.insert(0, os.getcwd())
from backtest import forbered, signaler  # noqa

START, SLUTT = pd.Timestamp("2025-12-05"), pd.Timestamp("2100-01-01")
SIG_FRA = START - pd.Timedelta(days=1)
CACHE = "/tmp/k2_data.pkl"

def last():
    if os.path.exists(CACHE):
        return pickle.load(open(CACHE, "rb"))
    data = forbered.forbered(forbered.last_priser(justert=True))
    pickle.dump(data, open(CACHE, "wb"))
    return data

def glitch_bak(d, i, for_=60):
    c = d["Close"].to_numpy()
    a = max(1, i - for_)
    r = np.abs(np.diff(np.log(c[a - 1:i + 1])))
    return bool((r > np.log(3)).any())

def k2_signaler(data):
    b = signaler.brudd_hendelser(data, vinduer=(40,))
    b = b[(b.volratio >= 3) & (b.dybde <= .20) & (b.tt >= 6) & (b.ext <= .03) & (b.omsetning >= 5e5)]
    b = b.assign(stopp_ref=b.base_lav)
    v = signaler.vcp_hendelser(data)
    v = v[(v.siste_dyp <= .10) & (v.tt >= 6) & (v.volratio >= 1.4) & (v.ext <= .03) & (v.omsetning >= 5e5)]
    v = v.assign(stopp_ref=v.siste_bunn)
    ev = pd.concat([b.assign(type="40D"), v.assign(type="VCP")], ignore_index=True)
    ev = ev[ev.dato >= SIG_FRA]
    ev = ev[[not glitch_bak(data[t], i) for t, i in zip(ev.ticker, ev.i)]]
    # slå sammen 40D+VCP samme aksje samme dag
    rader = []
    for (t, dato), g in ev.groupby(["ticker", "dato"]):
        typer = set(g.type)
        hoved = g[g.type == "40D"].iloc[0] if "40D" in typer else g.iloc[0]
        rader.append(dict(ticker=t, dato=dato, i=int(hoved.i),
                          type="40D+VCP" if len(typer) == 2 else hoved.type,
                          niva={2: 0}.get(len(typer), 1 if "40D" in typer else 2),
                          rs=float(hoved.rs) if np.isfinite(hoved.rs) else 0.0,
                          stopp_ref=float(hoved.stopp_ref), pivot=float(hoved.pivot),
                          volratio=float(hoved.volratio)))
    return pd.DataFrame(rader)

def kjor(data, sig, bytter=True, maks_pos=5, risiko=.0125, maks_andel=.25,
         min_handel=3000, kost=.0015, min_kurt=0.0, kap0=50_000, start=None, slutt=None,
         exit="sma50", kal="OSEBX.OL", pyramide=0.0, pyr_andel=0.5, maks_gap=None, dag3_pivot=False, tid_dag=0, fast_belop=None):
    start = START if start is None else pd.Timestamp(start)
    slutt = SLUTT if slutt is None else pd.Timestamp(slutt)
    datoer = data[kal].index
    datoer = datoer[(datoer >= start) & (datoer <= slutt)]
    idx = {t: d.index for t, d in data.items()}
    sig_dag = {k: g.sort_values(["niva", "rs"], ascending=[True, False]) for k, g in sig.groupby("dato")}
    kont = kap0; pos = {}; handler = []; ek_serie = []
    def kurt(v): return max(v * kost, min_kurt)
    def px(t, dato, kol):
        d = data[t]
        return d.at[dato, kol] if dato in d.index else np.nan
    def selg(t, dato, kurs, grunn):
        nonlocal kont
        p = pos.pop(t)
        brutto = p["n"] * kurs
        kont += brutto - kurt(brutto)
        res = brutto - kurt(brutto) - p["kostbasis"]
        handler.append(dict(ticker=t.replace(".OL", ""), type=p["type"], signal=p["sigdato"].date(),
                            kjop=p["inn_dato"].date(), inn=p["inn"], stopp=p["stopp"],
                            salg=dato.date(), ut=kurs, antall=p["n"],
                            resultat_kr=res, pct=res / p["kostbasis"],
                            R=(kurs - p["inn"]) / (p["inn"] - p["stopp"]), grunn=grunn,
                            dager=int((data[t].index.get_loc(dato) - data[t].index.get_loc(p["inn_dato"])))))
    planlagt_salg = {}   # t -> grunn (selg på åpning neste dag)
    planlagt_kjop = []   # (rad, n)
    planlagt_pyr = {}
    for k, dato in enumerate(datoer):
        # --- ÅPNING: planlagte salg, så kjøp ---
        for t, grunn in list(planlagt_salg.items()):
            if t in pos:
                o = px(t, dato, "Open")
                if np.isfinite(o): selg(t, dato, o, grunn)
                else: continue
            planlagt_salg.pop(t)
        for rad, n in planlagt_kjop:
            t = rad.ticker
            o = px(t, dato, "Open")
            if not np.isfinite(o) or t in pos: continue
            if maks_gap is not None and o > data[t].at[rad.dato, "Close"] * (1 + maks_gap): continue
            stopp = max(rad.stopp_ref, o * .93)
            if o <= stopp: continue
            n = min(n, int((kont - 50) / (o * (1 + kost))))
            if n * o < min_handel or len(pos) >= maks_pos: continue
            v = n * o
            kont -= v + kurt(v)
            pos[t] = dict(n=n, inn=o, stopp=stopp, stopp0=stopp, piv=float(rad.pivot), hc=o, ex=getattr(rad, "exit", exit), inn_dato=dato, sigdato=rad.dato, type=rad.type,
                          kostbasis=v + kurt(v))
        planlagt_kjop = []
        for t in list(planlagt_pyr):   # pyramidering: legg til på åpning, stopp for hele posisjonen til inngang
            if t in pos and dato in data[t].index:
                o = px(t, dato, "Open"); p = pos[t]
                n = min(planlagt_pyr[t], int((kont - 50) / (o * (1 + kost))))
                if np.isfinite(o) and o > p["inn"] and n * o >= min_handel:
                    v = n * o; kont -= v + kurt(v)
                    p["n"] += n; p["kostbasis"] += v + kurt(v); p["stopp"] = max(p["stopp"], p["inn"]); p["lagt"] = True
        planlagt_pyr = {}
        # --- INTRADAG: stopp ---
        for t in list(pos):
            p = pos[t]
            if dato not in data[t].index: continue
            o, l = px(t, dato, "Open"), px(t, dato, "Low")
            if l <= p["stopp"]:
                kurs = p["stopp"] if dato == p["inn_dato"] else min(o, p["stopp"])
                selg(t, dato, kurs, "stopp")
                planlagt_salg.pop(t, None)
        # --- CLOSE: egenkapital, exit-signaler, nye signaler ---
        verdi = sum(p["n"] * (px(t, dato, "Close") if dato in data[t].index else data[t].Close[:dato].iloc[-1])
                    for t, p in pos.items())
        ek = kont + verdi
        ek_serie.append((dato, ek, kont, len(pos)))
        for t, p in pos.items():
            if dato not in data[t].index: continue
            c_ = px(t, dato, "Close"); p["hc"] = max(p["hc"], c_)
            dg = data[t].index.get_loc(dato) - data[t].index.get_loc(p["inn_dato"])
            if dag3_pivot and dg == 2 and c_ < p["piv"]:
                planlagt_salg.setdefault(t, "dag3<pivot")
            if tid_dag and dg == tid_dag - 1 and c_ < p["inn"]:
                planlagt_salg.setdefault(t, f"dag{tid_dag}<inn")
            if pyramide > 0 and not p.get("lagt") and t not in planlagt_salg and c_ >= p["inn"] + pyramide * (p["inn"] - p["stopp"]):
                planlagt_pyr[t] = int(pyr_andel * p["n"])
            if p["ex"] == "sma50" and c_ < px(t, dato, "SMA50"):
                planlagt_salg.setdefault(t, "close<SMA50")
            if p["ex"].startswith("chand"):   # "chand5" eller "chand6>3@5" (6 ATR, 3 ATR etter +5R)
                spec = p["ex"][5:]; mult = float(spec.split(">")[0])
                if ">" in spec:
                    m2, rr = spec.split(">")[1].split("@")
                    if p["hc"] >= p["inn"] + float(rr) * (p["inn"] - p["stopp0"]): mult = float(m2)
            if p["ex"].startswith("chand") and c_ < p["hc"] - mult * px(t, dato, "ATR14"):
                planlagt_salg.setdefault(t, "chandelier")
        if k == len(datoer) - 1 or dato not in sig_dag: continue
        ledige = maks_pos - (len(pos) - len(planlagt_salg))
        kont_fri = kont + sum(pos[t]["n"] * px(t, dato, "Close") * (1 - kost)
                              for t in planlagt_salg if t in pos and dato in data[t].index)
        for _, rad in sig_dag[dato].iterrows():
            t = rad.ticker
            if t in pos or any(r.ticker == t for r, _ in planlagt_kjop): continue
            c = data[t].at[dato, "Close"]
            stoppavst = max(1 - rad.stopp_ref / c, 0.0) if np.isfinite(rad.stopp_ref) else .07
            stoppavst = min(max(stoppavst, 0.01), .07)
            onsket = fast_belop if fast_belop else min(float(getattr(rad, "risiko", risiko)) * ek / stoppavst, maks_andel * ek)
            if ledige <= 0 or kont_fri < min_handel:
                if not bytter: continue
                kand = []
                for u, p in pos.items():
                    if u in planlagt_salg or dato not in data[u].index: continue
                    dg = data[u].index.get_loc(dato) - data[u].index.get_loc(p["inn_dato"])
                    r = (px(u, dato, "Close") - p["inn"]) / (p["inn"] - p["stopp"])
                    if dg >= 10 and r < 1.0: kand.append((r, u))
                if not kand: continue
                r, u = min(kand)
                planlagt_salg[u] = f"bytte→{t.replace('.OL','')}"
                kont_fri += pos[u]["n"] * px(u, dato, "Close") * (1 - kost)
                ledige += 1
            n = int(min(onsket, kont_fri) / c)
            if n * c < min_handel: continue
            planlagt_kjop.append((rad, n))
            kont_fri -= n * c * (1 + kost); ledige -= 1
    # sluttverdi: åpne posisjoner verdsatt til siste close (ikke solgt)
    siste = datoer[-1]
    apne = [dict(ticker=t.replace(".OL", ""), type=p["type"], kjop=p["inn_dato"].date(), inn=p["inn"],
                 stopp=p["stopp"], siste=data[t].Close[:siste].iloc[-1], antall=p["n"],
                 urealisert_kr=p["n"] * data[t].Close[:siste].iloc[-1] - p["kostbasis"])
            for t, p in pos.items()]
    E = pd.DataFrame(ek_serie, columns=["dato", "ek", "kontanter", "posisjoner"]).set_index("dato")
    return pd.DataFrame(handler), pd.DataFrame(apne), E

def nokkel(H, E, navn):
    ek = E.ek
    dd = (ek / ek.cummax() - 1).min()
    ut = dict(variant=navn, slutt=ek.iloc[-1], avk=ek.iloc[-1] / ek.iloc[0] - 1, maks_dd=dd,
              handler=len(H), vinnrate=(H.resultat_kr > 0).mean() if len(H) else np.nan,
              snitt_R=H.R.mean() if len(H) else np.nan,
              bytter=(H.grunn.str.startswith("bytte")).sum() if len(H) else 0,
              snitt_investert=1 - (E.kontanter / E.ek).mean())
    return ut

