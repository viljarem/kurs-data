import pickle, numpy as np, pandas as pd
from backtest import sim, signaler
from backtest import parametre as konfig
data=pickle.load(open("/tmp/data.pkl","rb"))
b=pd.read_parquet("/tmp/ev_40d.parquet"); v=pd.read_parquet("/tmp/ev_vcp.parquet")
b=b[(b.n==40)&(b.volratio>=3)&(b.dybde<=0.20)&(b.ext<=0.03)&(b.omsetning>=5e5)]
v=v[(v.dybde<=0.40)&(v.siste_dyp<=0.10)&(v.volratio>=1.4)&(v.tt>=6)&(v.omsetning>=5e5)].assign(base_lav=lambda x:x.siste_bunn)
pd.set_option("display.width",250)
rows=[]
for typ,e in (("40D",b),("VCP",v)):
    e=e[e.dato>="2026-06-01"]
    r=sim.simuler(data,e,0.07,"SMA50")
    for _,x in r.iterrows():
        d=data[x.ticker]; last=d.index[-1]
        if not x.aapen and x.ut_i < len(d)-1: continue
        inn=d.Open.iloc[x.i+1] if x.i+1<len(d) else np.nan
        stop=max(x.base_lav, (inn if np.isfinite(inn) else d.Close.iloc[x.i])*0.93)
        c=d.Close.iloc[-1]
        rows.append(dict(type=typ,ticker=x.ticker.replace(".OL",""),bruddag=x.dato.date(),pivot=round(x.pivot,2),kjop=round(inn,2) if np.isfinite(inn) else None,stopp=round(stop,2),close=round(c,2),over_pivot_pct=round((c/x.pivot-1)*100,1),pct=round((c/inn-1)*100,1) if np.isfinite(inn) else None,sma50=round(d.SMA50.iloc[-1],2),dager=len(d)-1-x.i,TT=int(d.TT.iloc[-1]),oms_mnok=round(d.Omsetning20.iloc[-1]/1e6,1)))
op=pd.DataFrame(rows).drop_duplicates(["type","ticker"],keep="last").sort_values("dager")
op.to_csv("/mnt/project-files/backtest/aapne_signaler_2026-12-04.csv",index=False)
print("ÅPNE/FERSKE:\n",op.to_string())
# setups
s=[]
for t,d in data.items():
    if d.index[-1]<pd.Timestamp("2026-12-04"): continue
    c=d.Close.iloc[-1]; oms=d.Omsetning20.iloc[-1]
    if oms<5e5: continue
    mot=d.High.iloc[-40:].max(); bunn=d.Low.iloc[-40:].min(); dy=(mot-bunn)/mot; avst=(mot-c)/mot
    tr=(c>d.SMA50.iloc[-1])&(d.SMA50.iloc[-1]>d.SMA200.iloc[-1])
    if 0<=avst<=0.05 and dy<=0.20 and tr:
        s.append(dict(type="40D",ticker=t.replace(".OL",""),pivot=round(mot,2),close=round(c,2),under_pivot_pct=round(avst*100,1),basedybde_pct=round(dy*100),stopp=round(max(bunn,mot*0.93),2),TT=int(d.TT.iloc[-1]),oms_mnok=round(oms/1e6,1)))
    a,f,sd,p,st,vr,sb=signaler._vcp_per_dag(d.High.to_numpy(),d.Low.to_numpy(),d.Volume.to_numpy().astype(float),120,5,0.03,1.15,6)
    if a[-1]>=2 and f[-1]<=0.40 and sd[-1]<=0.10 and d.TT.iloc[-1]>=6:
        av=(p[-1]-c)/p[-1]
        if 0<=av<=0.08:
            s.append(dict(type="VCP",ticker=t.replace(".OL",""),pivot=round(p[-1],2),close=round(c,2),under_pivot_pct=round(av*100,1),basedybde_pct=round(f[-1]*100),siste_kontr=round(sd[-1]*100),stopp=round(max(sb[-1],p[-1]*0.93),2),TT=int(d.TT.iloc[-1]),oms_mnok=round(oms/1e6,1),kontr=int(a[-1])))
S=pd.DataFrame(s); S=S[S.ticker!="OSEBX"]; S.to_csv("/mnt/project-files/backtest/setups_2026-12-04.csv",index=False); op.to_csv("/mnt/project-files/backtest/aapne_signaler_2026-12-04.csv",index=False) if False else None
S=S.sort_values(["type","under_pivot_pct"])
print("SETUPS:\n",S.to_string())
print(max(d.index[-1] for d in data.values()))
