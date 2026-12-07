# Runde 3: robusthet K2+P3 kombinert (exit, rekkefølge, maks posisjoner, bytter). Kjør fra repo-roten med PYTHONPATH=.
import warnings; warnings.filterwarnings("ignore")
import sys; sys.argv=["x"]
exec(open("backtest/k3dev/runde3_portefolje.py").read().split("V = {")[0])
kk2=sig(K.k2,"sma50",niva=1)
for ex in ("chand5","chand6"):
  for forst in ("P3","K2"):
    kp3=sig(p3,ex,niva=0 if forst=="P3" else 2)
    komb=pd.concat([kp3,kk2[~kk2.set_index(["ticker","dato"]).index.isin(kp3.set_index(["ticker","dato"]).index)]])
    for mp in (5,6):
      for byt in (False,True):
        H,A,E=P.kjor(data,komb,start="2018-01-01",bytter=byt,kal=kal,maks_pos=mp); k=P.nokkel(H,E,"")
        yr=[P.nokkel(*[x for i,x in enumerate(P.kjor(data,komb,start=f"{y}-01-01",slutt=f"{y}-12-31",bytter=byt,kal=kal,maks_pos=mp)) if i!=1],"")["avk"]*100 for y in range(2018,2027)]
        print(ex,forst,"først maks",mp,"bytter" if byt else "uten",f"CAGR {((1+k['avk'])**(252/len(E))-1)*100:.1f} DD {k['maks_dd']*100:.1f} år:",[round(v) for v in yr])
