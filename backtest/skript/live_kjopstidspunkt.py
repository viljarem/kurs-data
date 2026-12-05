import pickle, numpy as np, pandas as pd
from numba import njit
from backtest import sim, evaluer
from backtest.sweep import merk_datafeil
data=pickle.load(open("/tmp/data.pkl","rb"))

@njit
def simE(o,h,l,c,ma,i_sig,E,base,sp,kost):
    n=len(c); m=len(i_sig); R=np.full(m,np.nan); P=np.full(m,np.nan); U=np.full(m,-1)
    for e in range(m):
        i=i_sig[e]; inn=E[e]; stop=max(base[e],inn*(1-sp))
        if not inn>stop: continue
        j=i; ut=np.nan
        while True:
            if j>i and l[j]<=stop: ut=min(o[j],stop); break
            if j==i and c[j]<=stop: ut=c[j]; break
            if c[j]<ma[j]:
                if j+1<n: ut=o[j+1]; j+=1
                else: ut=c[j]
                break
            if j-i>=250 or j+1>=n: ut=c[j]; break
            j+=1
        P[e]=ut/inn-1-kost; R[e]=P[e]*inn/(inn-stop); U[e]=j
    return R,P,U

rows=[]
for t,d in data.items():
    o,h,l,c,v=[d[k].to_numpy() for k in ("Open","High","Low","Close","Volume")]
    mot=d.High.rolling(40).max().shift(1).to_numpy(); bunn=d.Low.rolling(40).min().shift(1).to_numpy()
    tr=((d.Close>d.SMA50)&(d.SMA50>d.SMA200)).to_numpy()
    vr=v/d.Vsnitt50.to_numpy(); oms=d.Omsetning20.to_numpy()
    i=np.flatnonzero((h>mot)&(np.roll(c,1)<=mot)); i=i[i>1]
    for typ in ("intradag","close","nesteopen"):
        if typ=="intradag":
            ii=i[tr[i-1]]; E=np.maximum(o[ii],mot[ii])*1.002; ok=(o[ii]<=mot[ii]*1.03)
        else:
            ii=i[(c[i]>mot[i])&tr[i]]; ok=c[ii]<=mot[ii]*1.03
            E=c[ii]*1.0 if typ=="close" else np.where(ii+1<len(o),o[np.minimum(ii+1,len(o)-1)],np.nan)
            if typ=="nesteopen":
                ii=ii[ii+1<len(o)]; E=o[ii+1]; ok=c[ii]<=mot[ii]*1.03
        ii,E=ii[ok],E[ok]
        dy=(mot[ii]-bunn[ii])/mot[ii]
        if typ=="nesteopen":
            R,P,U=simE(o,h,l,c,d.SMA50.to_numpy(),ii+1,E,bunn[ii],0.07,0.003)
        else:
            R,P,U=simE(o,h,l,c,d.SMA50.to_numpy(),ii,E,bunn[ii],0.07,0.003)
        rows.append(pd.DataFrame(dict(ticker=t,typ=typ,i=ii,dato=d.index[ii],pivot=mot[ii],stop=np.maximum(bunn[ii],E*0.93),inn=E,dybde=dy,vr=vr[ii],oms=oms[ii],close_over=c[ii]>mot[ii],R=R,pct=P,ut_i=U)))
ev=pd.concat(rows,ignore_index=True)
ev=ev[(ev.oms>=5e5)&(ev.dato.dt.year>=2017)&(ev.dybde<=0.20)]
ev=ev[~merk_datafeil(data,ev)].dropna(subset=["R"])
ev["R"]=ev.R.clip(upper=10); ev["pct"]=ev.pct.clip(upper=1)
ev.to_parquet("/tmp/live_ev.parquet")
def stat(x):
    x=evaluer.en_posisjon_per_ticker(x)
    return pd.Series(dict(n=len(x),per_aar=len(x)/10,win=(x.R>0).mean(),expR=x.R.mean(),exp_pct=x.pct.mean()*100,IS=x[x.dato.dt.year<=2022].R.mean(),OOS=x[x.dato.dt.year>2022].R.mean()))
res={}
for vol in (0,1.4,2.0,2.5,3.0):
    for typ in ("nesteopen","close","intradag"):
        x=ev[(ev.typ==typ)&(ev.vr.fillna(0)>=vol)]
        res[(typ,vol)]=stat(x)
    x=ev[(ev.typ=="intradag")&(ev.vr.fillna(0)>=vol)&(~ev.close_over)]
    res[("intradag, lukket under pivot",vol)]=stat(x)
print(pd.DataFrame(res).T.round(2).to_string())
