"""
app_data.py – lager data til Aksjeappen (privat Claude-side) fra kurs-data.

Kjør fra roten av kurs-data:  python -m backtest.app_data <utmappe>
Skriver til <utmappe>:
  app.json      – dato, K2-lister (fra rapporter/<dato>.csv) og screener-tabell (TT for alle aksjer)
  graf.json.gz  – per aksje: ca. 2 års kurser + SMA50/150/200 + historiske signaler (40D, VCP, H1) med utfall

Bruker UJUSTERTE kurser (som TradingView og den daglige rapporten) og samme K2-filtre som
backtest/daglig_rapport.py. Signalutfall følger Pine-grafen: én åpen handel per type, kjøp på
close bruddagen, salg når Low <= stopp eller close < SMA50. H1: 40D-signal med close maks 3 %
under 52-ukers topp; salg ved +10 %, -10 % eller etter 60 handelsdager.
"""
from __future__ import annotations
import gzip, json, math, os, sys, warnings
import numpy as np, pandas as pd
warnings.filterwarnings("ignore")
from backtest import forbered, signaler

UT = sys.argv[1] if len(sys.argv) > 1 else "app_ut"
GRAF_DAGER = 520          # ca. 2 år i grafen
MIN_OMS = 500_000

status = json.load(open("data/oslo/status.json"))
navn = pd.read_csv("data/oslo/tickere.csv").set_index("ticker")["navn"].to_dict()
data = forbered.forbered(forbered.last_priser(justert=False).query("Volume > 0"))
data = {t: d for t, d in data.items() if t != "OSEBX.OL"}
siste = max(d.index[-1] for d in data.values())
aktiv = {t: d for t, d in data.items() if d.index[-1] >= siste - pd.Timedelta(days=30)}

def tk(t): return t.replace(".OL", "")
def r2(x): return None if x is None or not np.isfinite(x) else round(float(x), 2)

# --- signaler (K2-filtre, som daglig_rapport.py) ---
b = signaler.brudd_hendelser(aktiv, vinduer=(40,))
v = signaler.vcp_hendelser(aktiv)
b = b[(b.dybde <= .20) & (b.ext <= .03) & (b.tt >= 6) & (b.omsetning >= MIN_OMS) & (b.volratio >= 3)]
v = v[(v.siste_dyp <= .10) & (v.tt >= 6) & (v.ext <= .03) & (v.omsetning >= MIN_OMS) & (v.volratio >= 1.4)]
v = v.assign(base_lav=v.siste_bunn)

def k2_handler(d, g):
    """Pine-logikk: én åpen per type, kjøp close bruddag, exit Low<=stopp (pris = min(open, stopp)) eller close<SMA50."""
    o, c, l, ma = (d[k].to_numpy() for k in ("Open", "Close", "Low", "SMA50"))
    sig = {int(x.i): x for x in g.itertuples()}
    ut, pos = [], None
    for j in range(len(d)):
        if pos is not None and j > pos["j"]:
            if l[j] <= pos["stopp"]: pos.update(uj=j, ut=min(o[j], pos["stopp"]), grunn="stopp")
            elif c[j] < ma[j]: pos.update(uj=j, ut=c[j], grunn="SMA50")
            if "uj" in pos: ut.append(pos); pos = None
        if pos is None and j in sig:
            x = sig[j]; pos = dict(j=j, x=x, inn=c[j], stopp=max(x.base_lav, c[j] * 0.93))
    if pos is not None: ut.append(dict(pos, uj=None, ut=c[-1], grunn="åpen"))
    return ut

def h1_handler(d, g):
    """H1: kjøp close bruddag, mål +10 % (High), stopp -10 % (Low, stopp først ved begge), maks 60 dager. Én om gangen."""
    o, h, l, c = (d[k].to_numpy() for k in ("Open", "High", "Low", "Close"))
    ut, fri = [], -1
    for x in g.sort_values("i").itertuples():
        i = int(x.i)
        if i <= fri: continue
        inn = c[i]; st, mal = inn * .9, inn * 1.1; rad = None
        for j in range(i + 1, min(i + 61, len(d))):
            if l[j] <= st: rad = dict(uj=j, ut=min(o[j], st), grunn="stopp"); break
            if h[j] >= mal: rad = dict(uj=j, ut=max(o[j], mal), grunn="mål"); break
        if rad is None:
            j = i + 60
            rad = dict(uj=j, ut=c[j], grunn="tid") if j < len(d) else dict(uj=None, ut=c[-1], grunn="åpen")
        ut.append(dict(rad, j=i, x=x, inn=inn, stopp=st, mal=mal))
        fri = rad["uj"] if rad["uj"] is not None else len(d)
    return ut

signaler_per = {}
for typ, e in (("40D", b), ("VCP", v)):
    for t, g in e.groupby("ticker"):
        d = aktiv[t]
        lst = [("40D" if typ == "40D" else "VCP", k2_handler(d, g))]
        if typ == "40D":
            h = g[(g.i.map(lambda i: d.Close.iat[int(i)] / d.Hi52.iat[int(i)] - 1)) > -.03]
            if len(h): lst.append(("H1", h1_handler(d, h)))
        for navn_t, hs in lst:
            for p in hs:
                x = p["x"]; inn = p["inn"]; risiko = inn - p["stopp"]
                signaler_per.setdefault(t, []).append(dict(
                    type=navn_t, dato=f"{x.dato:%Y-%m-%d}", pivot=r2(x.pivot), inn=r2(inn), stopp=r2(p["stopp"]),
                    mal=r2(p.get("mal")), ut_dato=None if p["uj"] is None else f"{d.index[p['uj']]:%Y-%m-%d}",
                    ut=r2(p["ut"]), grunn=p["grunn"], pst=round((p["ut"] / inn - 1) * 100, 1),
                    R=round((p["ut"] - inn) / risiko, 2) if risiko > 0 else None,
                    dager=(p["uj"] if p["uj"] is not None else len(d) - 1) - p["j"], vol=round(float(x.volratio), 1)))

# --- screener (TT-kriterier for alle aksjer med bar siste 30 d) ---
KRIT = ["Over SMA150 og 200", "SMA150 > SMA200", "SMA200 stiger", "SMA50 > 150 > 200", "Over SMA50",
        "≥ 30 % over 52u-bunn", "≤ 25 % under 52u-topp"]
rader = []
for t, d in aktiv.items():
    x = d.iloc[-1]; c = x.Close; s200_22 = d.SMA200.iloc[-23] if len(d) > 23 else np.nan
    k = [c > x.SMA150 and c > x.SMA200, x.SMA150 > x.SMA200, x.SMA200 > s200_22,
         x.SMA50 > x.SMA150 > x.SMA200, c > x.SMA50, c >= x.Lo52 * 1.3, c >= x.Hi52 * .75]
    prev = d.Close.iloc[-2]
    rader.append(dict(t=tk(t), navn=navn.get(t, ""), close=r2(c), endr=round((c / prev - 1) * 100, 2),
                      tt=int(x.TT), k=[int(bool(z)) for z in k], rs=None if pd.isna(x.RS) else int(round(x.RS)),
                      fra_topp=round((c / x.Hi52 - 1) * 100, 1), fra_bunn=round((c / x.Lo52 - 1) * 100, 1),
                      sma50=round((c / x.SMA50 - 1) * 100, 1), oms=round(float(x.Omsetning20) / 1e6, 2),
                      vol=round(float(x.Volume / x.Vsnitt50), 2) if x.Vsnitt50 > 0 else None,
                      dato=f"{d.index[-1]:%Y-%m-%d}"))

# --- K2-lister: rapporten er fasit (samme som TradingView-synken leser) ---
rp = f"rapporter/{siste:%Y-%m-%d}.csv"
lister = pd.read_csv(rp).replace({np.nan: None}).to_dict("records") if os.path.exists(rp) else []

os.makedirs(UT, exist_ok=True)
app = dict(dato=f"{siste:%Y-%m-%d}", laget=pd.Timestamp.now(tz="Europe/Oslo").strftime("%Y-%m-%d %H:%M"),
           komplett=bool(status.get("komplett")) and status.get("siste_handelsdag") == f"{siste:%Y-%m-%d}",
           dekning=status.get("dekning"), regelsett="K2", rapport=os.path.exists(rp),
           kriterier=KRIT, lister=lister, screener=sorted(rader, key=lambda r: r["t"]))
json.dump(app, open(f"{UT}/app.json", "w"), ensure_ascii=False, separators=(",", ":"))

graf = {}
for t, d in aktiv.items():
    w = d.iloc[-GRAF_DAGER:]
    f = lambda s: [None if not math.isfinite(z) else round(float(z), 3) for z in s]
    start = f"{w.index[0]:%Y-%m-%d}"
    graf[tk(t)] = dict(d=[f"{z:%Y-%m-%d}" for z in w.index], o=f(w.Open), h=f(w.High), l=f(w.Low), c=f(w.Close),
                       v=[int(z) for z in w.Volume], s50=f(w.SMA50), s150=f(w.SMA150), s200=f(w.SMA200),
                       sig=sorted(signaler_per.get(t, []), key=lambda s: s["dato"]), fra=start)
with gzip.open(f"{UT}/graf.json.gz", "wt", encoding="utf-8") as fh:
    json.dump(graf, fh, ensure_ascii=False, separators=(",", ":"))
n_sig = sum(len(s) for s in signaler_per.values())
print(f"app-data {siste:%Y-%m-%d}: {len(rader)} aksjer, {len(lister)} listerader, {n_sig} signaler -> {UT}/")
