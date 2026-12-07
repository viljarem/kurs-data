# Runde 2: år for år og antall posisjoner (kjør: PYTHONPATH=. python backtest/k3dev/runde2_robusthet.py)
import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from backtest.k3dev import felles as F, data as D, portefolje as P, kandidater as K
from backtest.k3dev.kjor_portefolje import signaler
alle=D.last("oslo"); kal="OSEBX.OL"; data=D.aksjer(alle,"oslo"); data[kal]=alle[kal]; e=F.ev("oslo")
def k3(e,ak=.8,vr=1.4): return (e.type=="40d")&(e.n==40)&(e.ext<=.05)&(e.atr_kontr<=ak)&(e.volratio>=vr)&(e.tt>=5)&(e.rs<=90)
V={"K2":(K.k2,"sma50"),"P3":(lambda e:k3(e,ak=.9),"chand5"),"P4":(lambda e:k3(e,ak=.9,vr=0),"chand5"),"P2":(lambda e:k3(e,vr=0),"chand5")}
ix=alle[kal].Close; rows=[]
for y in range(2018,2027):
    x=ix[str(y)]; row={"år":y,"OSEBX":(x.iloc[-1]/x.iloc[0]-1)*100}
    for n,(m,ex) in V.items():
        H,A,E=P.kjor(data,signaler(e,m),start=f"{y}-01-01",slutt=f"{y}-12-31",bytter=False,exit=ex,kal=kal)
        row[n]=P.nokkel(H,E,n)["avk"]*100
    rows.append(row)
t=pd.DataFrame(rows).set_index("år"); print(t.round(1).to_string()); print("snitt",t.mean().round(1).to_dict())
# følsomhet maks_pos
for n in ("K2","P3","P4"):
    m,ex=V[n]
    for mp in (4,6,8):
        H,A,E=P.kjor(data,signaler(e,m),start="2018-01-01",bytter=False,exit=ex,kal=kal,maks_pos=mp)
        k=P.nokkel(H,E,n); print(n,"maks_pos",mp,f"CAGR {((1+k['avk'])**(252/len(E))-1)*100:.1f} DD {k['maks_dd']*100:.1f}")
