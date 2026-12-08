"""
daglig_rapport.py – daglig rapport for regelsett K2 (40D + VCP) fra kurs-data.

Kjør fra roten av kurs-data:  python -m backtest.daglig_rapport [utmappe]   (standard: rapporter/)
Kjøres automatisk av .github/workflows/daglig.yml rett etter datahentingen.
Bruker UJUSTERTE (kun splittjusterte) kurser, slik TradingView viser dem.
Skriver <utmappe>/YYYY-MM-DD.md (lesbar rapport) og <utmappe>/YYYY-MM-DD.csv
(én rad per kandidat: kategori, aksje, type, pivot, kjøp_maks, stopp, close, ...).
"""
from __future__ import annotations
import json, sys, warnings
import numpy as np, pandas as pd
warnings.filterwarnings("ignore")
from backtest import forbered, signaler, sim

UT = sys.argv[1] if len(sys.argv) > 1 else "rapporter"
MIN_OMS = 500_000
status = json.load(open("data/oslo/status.json"))
data = forbered.forbered(forbered.last_priser(justert=False).query("Volume > 0"))
data = {t: d for t, d in data.items() if t != "OSEBX.OL"}
siste = max(d.index[-1] for d in data.values())
naa = {t: d for t, d in data.items() if d.index[-1] == siste}
# Åpne posisjoner følges også for aksjer uten handel siste dag (illikvide), ellers forsvinner de.
aktiv = {t: d for t, d in data.items() if d.index[-1] >= siste - pd.Timedelta(days=30)}

def kr(x): return f"{x:,.2f}".replace(",", " ").replace(".", ",")
def pst(x): return f"{x:+.1f} %".replace(".", ",")
def tk(t): return t.replace(".OL", "")

# --- signaler K2 siste 12 mnd, simulert med exit-regel ---
b = signaler.brudd_hendelser(aktiv, vinduer=(40,))
v = signaler.vcp_hendelser(aktiv)
b = b[(b.volratio >= 3) & (b.dybde <= .20) & (b.ext <= .03) & (b.tt >= 6) & (b.omsetning >= MIN_OMS)]
v = v[(v.siste_dyp <= .10) & (v.tt >= 6) & (v.volratio >= 1.4) & (v.ext <= .03) & (v.omsetning >= MIN_OMS)].assign(base_lav=lambda x: x.siste_bunn)
rader = []
# Som Pine-grafen: én åpen handel per type, kjøp på close bruddagen, exit fra dagen etter
# når Low <= stopp eller close < SMA50. Nye signaler ignoreres mens handelen er åpen.
for typ, e in (("40D", b), ("VCP", v)):
    for t, g in e.groupby("ticker"):
        d = aktiv[t]; n = len(d); c = d.Close.to_numpy(); l = d.Low.to_numpy(); ma = d.SMA50.to_numpy()
        sig = {int(x.i): x for x in g.itertuples()}
        pos = None; ut_sist = None
        for j in range(n):
            if pos is not None and j > pos["j"] and (l[j] <= pos["stopp"] or c[j] < ma[j]):
                if j == n - 1: ut_sist = dict(pos, stoppet=l[j] <= pos["stopp"])
                pos = None
            if pos is None and j in sig:
                x = sig[j]; pos = dict(j=j, x=x, inn=c[j], stopp=max(x.base_lav, c[j] * 0.93))
        for p, stoppet in ((pos, False), (ut_sist, None)):
            if p is None: continue
            x = p["x"]
            rader.append(dict(type=typ, t=tk(t), dato=x.dato, dager=n - 1 - p["j"], piv=x.pivot, inn=p["inn"], stopp=p["stopp"],
                              close=c[-1], sma50=ma[-1], tt=int(d.TT.iloc[-1]), vr=x.volratio,
                              under_sma50=c[-1] < ma[-1] if stoppet is None else False,
                              stoppet=p.get("stoppet", False) if stoppet is None else False,
                              uten_bar=d.index[-1] < siste))
A = pd.DataFrame(rader)
if not A.empty:
    A = A.drop_duplicates(["type", "t"], keep="last")
    A["type"] = A.t.map(A.groupby("t")["type"].agg(lambda x: " + ".join(sorted(set(x)))))
    A = A.drop_duplicates("t", keep="last")

# --- vaktliste ---
vakt = []
for t, d in naa.items():
    c = d.Close.iloc[-1]; oms = d.Omsetning20.iloc[-1]; tt = int(d.TT.iloc[-1])
    if oms < 5e6 or tt < 6: continue
    mot = d.High.iloc[-40:].max(); bunn = d.Low.iloc[-40:].min()
    if (mot - bunn) / mot <= .20 and 0 <= (mot - c) / mot <= .05:
        vakt.append(dict(t=tk(t), type="40D", piv=mot, close=c, stopp=max(bunn, mot * .93), tt=tt, oms=oms))
    a, f, s, p, st, vr, sb = signaler._vcp_per_dag(d.High.to_numpy(), d.Low.to_numpy(), d.Volume.to_numpy().astype(float), 120, 5, .03, 1.15, 6)
    if a[-1] >= 2 and s[-1] <= .10 and 0 <= (p[-1] - c) / p[-1] <= .05:
        vakt.append(dict(t=tk(t), type="VCP", piv=p[-1], close=c, stopp=max(sb[-1], p[-1] * .93), tt=tt, oms=oms))
V = pd.DataFrame(vakt)
if not V.empty:
    V["under"] = (V["piv"] - V["close"]) / V["piv"] * 100
    typer = V.groupby("t")["type"].agg(lambda x: " + ".join(sorted(set(x))))
    V = V.sort_values(["under"]).drop_duplicates("t").assign(type=lambda x: x.t.map(typer)).head(12)

# --- tekst ---
L = [f"# Daglig rapport {siste:%d.%m.%Y} (regelsett K2)", ""]
if status.get("siste_handelsdag") != f"{siste:%Y-%m-%d}" or not status.get("komplett", False):
    L += [f"**OBS:** kursdata er ikke komplette for siste handelsdag (status: {status.get('siste_handelsdag')}, dekning {status.get('dekning')}).", ""]
nye = A[(A.dager <= 5) & ((A.close / A.piv - 1) <= .03) & (A.close >= A.piv) & ~A.stoppet & ~A.uten_bar] if not A.empty else A
L += ["## Kjøpbart i morgen (ferske brudd, maks 3 % over pivot)", ""]
if nye.empty: L += ["Ingen.", ""]
else:
    L += ["| Aksje | Type | Bruddag | Pivot | Kjøp maks | Stopp ca. | Close |", "|---|---|---|---|---|---|---|"]
    for _, x in nye.iterrows():
        L.append(f"| {x.t} | {x.type} | {x.dato:%d.%m} | {kr(x.piv)} | {kr(x.piv*1.03)} | {kr(max(x.stopp, x.close*0.93))} | {kr(x.close)} |")
    L.append("")
selg = A[A.under_sma50 | A.stoppet] if not A.empty else A
L += ["## Selg (close under SMA50 eller stopp truffet i dag)", ""]
L += ["Ingen.", ""] if selg.empty else [", ".join(f"{x.t} ({x.type}, close {kr(x.close)}, SMA50 {kr(x.sma50)}{', STOPP' if x.stoppet else ''})" for _, x in selg.iterrows()), ""]
L += ["## Åpne posisjoner", ""]
hold = A[~(A.under_sma50 | A.stoppet)] if not A.empty else A
if hold.empty: L += ["Ingen.", ""]
else:
    L += ["| Aksje | Type | Kjøpt | Kjøp | Close | Resultat | SMA50 (salg) | Avstand til SMA50 |", "|---|---|---|---|---|---|---|---|"]
    for _, x in hold.sort_values("dato").iterrows():
        res = (x.close / x.inn - 1) * 100 if np.isfinite(x.inn) else np.nan
        avst = (x.close / x.sma50 - 1) * 100
        L.append(f"| {x.t}{' ⚠️' if avst < 3 else ''}{' (ingen handel i dag)' if x.uten_bar else ''} | {x.type} | {x.dato:%d.%m} | {kr(x.inn)} | {kr(x.close)} | {pst(res)} | {kr(x.sma50)} | {pst(avst)} |")
    L.append("")
L += ["## Vaktliste (maks 5 % under pivot, TT ≥ 6, omsetning ≥ 5 mill.)", ""]
if V.empty: L += ["Ingen.", ""]
else:
    L += ["| Aksje | Type | Pivot | Kjøp maks | Close | Under pivot | Stopp | TT |", "|---|---|---|---|---|---|---|---|"]
    for _, x in V.iterrows():
        L.append(f"| {x.t} | {x.type} | {kr(x.piv)} | {kr(x.piv*1.03)} | {kr(x.close)} | {str(round(x.under,1)).replace('.',',')} % | {kr(x.stopp)} | {x.tt} |")
    L.append("")
L += ["Kjøp: siste halvtime før stengning, close over pivot og maks 3 % over, volumtempo ≥ 3× (40D) / ≥ 1,4× (VCP). Vaktlista er ikke backtestet."]
tekst = "\n".join(L)
import os; os.makedirs(UT, exist_ok=True)
open(f"{UT}/{siste:%Y-%m-%d}.md", "w").write(tekst)
csv = []
for kat, df in (("kjopbart", nye), ("selg", selg), ("aapen", hold)):
    for _, x in (df.iterrows() if not df.empty else []):
        csv.append(dict(kategori=kat, aksje=x.t, type=x.type, bruddag=f"{x.dato:%Y-%m-%d}", pivot=round(x.piv, 2),
                        kjop_maks=round(x.piv * 1.03, 2), kjopt=round(x.inn, 2) if np.isfinite(x.inn) else None,
                        stopp=round(max(x.stopp, x.close * 0.93) if kat == "kjopbart" else x.stopp, 2), close=round(x.close, 2), sma50=round(x.sma50, 2), tt=x.tt))
for _, x in (V.iterrows() if not V.empty else []):
    csv.append(dict(kategori="vaktliste", aksje=x.t, type=x.type, pivot=round(x.piv, 2), kjop_maks=round(x.piv * 1.03, 2),
                    stopp=round(x.stopp, 2), close=round(x.close, 2), under_pivot_pct=round(x.under, 1), tt=x.tt))
pd.DataFrame(csv).to_csv(f"{UT}/{siste:%Y-%m-%d}.csv", index=False)
print(tekst)
