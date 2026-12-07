# Runde 2: porteføljetest av varianter (kjør: PYTHONPATH=. python backtest/k3dev/runde2_portefolje.py)
import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from backtest.k3dev import felles as F, data as D, portefolje as P, kandidater as K
from backtest.k3dev.kjor_portefolje import signaler
alle=D.last("oslo"); kal="OSEBX.OL"; data=D.aksjer(alle,"oslo"); data[kal]=alle[kal]; e=F.ev("oslo")
def k3(e,ak=.8,vr=1.4):
    return (e.type=="40d")&(e.n==40)&(e.ext<=.05)&(e.atr_kontr<=ak)&(e.volratio>=vr)&(e.tt>=5)&(e.rs<=90)
V={"K2":(K.k2,"sma50"),
   "P1 ak.8 vol1.4":(lambda e:k3(e),"chand5"),
   "P2 ak.8 uten vol":(lambda e:k3(e,vr=0),"chand5"),
   "P3 ak.9 vol1.4":(lambda e:k3(e,ak=.9),"chand5"),
   "P4 ak.9 uten vol":(lambda e:k3(e,ak=.9,vr=0),"chand5"),
   "P1 m/SMA50-exit":(lambda e:k3(e),"sma50")}
rows=[]
for n,(m,ex) in V.items():
    r=F.kjor(data,e[m(e)],**({} if ex=="sma50" else K.CH5)); y=r.dato.dt.year
    tr=dict(n_handler=len(r),R=r.R.mean(),R_20_26=r.R[y>=2020].mean(),R_23=r.R[y>=2023].mean(),aar_pos=(r.groupby(y).R.mean()>0).sum())
    sig=signaler(e,m)
    for risk,andel in ((.0125,.25),(.02,.33)):
        for a in ("2018-01-01","2023-01-01"):
            H,A,E=P.kjor(data,sig,start=a,slutt="2100-01-01",bytter=False,exit=ex,kal=kal,risiko=risk,maks_andel=andel)
            k=P.nokkel(H,E,n); aar=len(E)/252
            rows.append(dict(variant=n,risiko=risk,fra=a[:4],cagr=((1+k["avk"])**(1/aar)-1)*100,dd=k["maks_dd"]*100,handler=k["handler"],inv=k["snitt_investert"]*100,**tr))
t=pd.DataFrame(rows); pd.set_option("display.width",250); print(t.round(2).to_string())
t.to_csv("backtest/k3dev/resultater/runde2_portefolje.csv",index=False)
