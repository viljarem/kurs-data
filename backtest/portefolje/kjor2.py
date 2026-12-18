import numpy as np, pandas as pd, warnings; warnings.filterwarnings("ignore")
from backtest.portefolje import hendelser, sim_portefolje as S
from backtest import forbered
res=[]
def vis(H, navn, **kw):
    a = S.nokkel(*S.kjor(H, til="2022-12-31", **kw)); b = S.nokkel(*S.kjor(H, fra="2023-01-01", **kw)); c = S.nokkel(*S.kjor(H, **kw))
    print(f"{navn:40s} 17-22 {a['CAGR']:6.1%}/{a['MaxDD']:6.1%} | 23-26 {b['CAGR']:6.1%}/{b['MaxDD']:6.1%} | HELE {c['CAGR']:6.1%}/{c['MaxDD']:6.1%} n={c['Handler']} kost/år {c['Kost']/9.5:,.0f} treff {c.get('Treff',0):.0%}")
for trail in ["SMA50","SMA150","EMA21"]:
    H=hendelser.lag(trail=trail)
    if trail not in H["ev"].columns: pass
    print(f"--- exit: close < {trail}")
    vis(H,"5 pos, 1,5% risiko")
    vis(H,"3 pos, maks 40%, min 6000",maks_pos=3,maks_vekt=0.40,min_pos=6000,risiko=0.02)
    vis(H,"2 pos, maks 50%, min 8000",maks_pos=2,maks_vekt=0.50,min_pos=8000,risiko=0.025)
    vis(H,"3 pos, kun RS>=90 (filter)",maks_pos=3,maks_vekt=0.40,min_pos=6000,risiko=0.02, _rs=90) if False else None
    vis(H,"3 pos, RS>=90",maks_pos=3,maks_vekt=0.40,min_pos=6000,risiko=0.02,rs_min=90)
    vis(H,"3 pos, TT=7",maks_pos=3,maks_vekt=0.40,min_pos=6000,risiko=0.02,tt_min=7)
# referanse: OSEBX (totalavkastningsindeks) og likevektet univers
import yfinance as yf
o=yf.download("OSEBX.OL",start="2017-06-01",progress=False,auto_adjust=True)["Close"].squeeze().dropna()
for s,e in [("2017-06-01","2022-12-31"),("2023-01-01","2026-12-31"),("2017-06-01","2026-12-31")]:
    x=o.loc[s:e]; y=(x.index[-1]-x.index[0]).days/365.25
    print(f"OSEBX {s[:4]}-{e[:4]}: CAGR {(x.iloc[-1]/x.iloc[0])**(1/y)-1:.1%}  MaxDD {(x/x.cummax()-1).min():.1%}")
