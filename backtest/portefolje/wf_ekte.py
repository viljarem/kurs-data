"""Ekte kontroll av walk-forward: ÉN sammenhengende konto fra 20 000 kr. Kjøp i år Y bruker parametrene
walk-forward valgte for Y (kun fra data før Y). Åpne posisjoner beholdes over årsskiftet og selges etter
salgsregelen de ble kjøpt med. Kapital, kurtasje og minstestørrelse er ekte for kontoen."""
import sys, warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from backtest.portefolje import walkforward as W, sim_v2 as V, sim_portefolje as S
marked = sys.argv[1]
data, slip = W.last(marked)
close = pd.DataFrame({t: d["Close"] for t, d in data.items()})
H = {"close": close, "osebx": V.tillegg()["osebx"].reindex(close.index).ffill()}
evt = W.raa_hendelser(data, marked)
L = pd.read_csv(f"backtest/portefolje/resultater/walkforward_{marked}.csv")
ev = []; mp = {}
for _, k in L.iterrows():
    k = k.to_dict(); Y = int(k["aar"]); e = W.filtrer(evt[k["trail"]], k)
    ev.append(e[e.inn_dato.dt.year == Y]); mp[Y] = int(k["maks_pos"])
ev = pd.concat(ev).sort_values(["inn_dato", "rs"], ascending=[True, False])
fra = f"{L.aar.min()}-01-01"
res = {}
eq, T, kost = V.kjor({**H, "ev": ev}, typer=("40D", "VCP"), fond=True, slip=slip, fra=fra, maks_pos_aar=mp)
r = S.nokkel(eq, T, kost); print(f"EKTE KONTO {marked}: {S.fmt(r)}")
print("År:", {y: f"{v:.0%}" for y, v in eq.resample('YE').last().pct_change().fillna(eq.resample('YE').last().iloc[0]/20000-1).items().__iter__() and zip(eq.resample('YE').last().index.year, (eq.resample('YE').last()/eq.resample('YE').last().shift().fillna(20000)-1))})
# robusthet: dropp 25 % av signalene tilfeldig
mc = np.array([(lambda x: (x["CAGR"], x["MaxDD"]))(S.nokkel(*V.kjor({**H, "ev": ev}, typer=("40D", "VCP"), fond=True, slip=slip, fra=fra, maks_pos_aar=mp, skip=0.25, seed=s))) for s in range(40)])
print(f"Monte Carlo (25 % signaler droppet, 40x): CAGR median {np.median(mc[:,0]):.1%}, p10 {np.percentile(mc[:,0],10):.1%}, p90 {np.percentile(mc[:,0],90):.1%}; MaxDD median {np.median(mc[:,1]):.1%}")
# referanse: samme konto uten aksjer, bare fond
o = H["osebx"].loc[fra:]; y = (o.index[-1] - o.index[0]).days / 365.25
print(f"Bare OSEBX-fond samme periode: CAGR {(o.iloc[-1]/o.iloc[0])**(1/y)-1-0.002:.1%}  MaxDD {(o/o.cummax()-1).min():.1%}")
eq.to_csv(f"backtest/portefolje/resultater/wf_ekte_{marked}.csv"); T.to_csv(f"backtest/portefolje/resultater/wf_ekte_{marked}_handler.csv", index=False)
