import time, numpy as np, pandas as pd, pickle
from backtest import forbered, signaler
from backtest import referanse_vcp as vcp
t0=time.time()
data = forbered.forbered(forbered.last_priser())
print("forbered", time.time()-t0, len(data))
pickle.dump(data, open("/tmp/data.pkl","wb"))
# verifiser VCP mot motor/vcp.finn_vcp på tilfeldige dager
rng=np.random.default_rng(1); mism=0; tot=0
for tk in rng.choice(list(data),25,replace=False):
    d=data[tk]; a,f,s,p,st,vr=signaler._vcp_per_dag(d.High.to_numpy(),d.Low.to_numpy(),d.Volume.to_numpy().astype(float),120,5,0.03,1.15,6)
    for t in rng.integers(130,len(d),40):
        r=vcp.finn_vcp(d.iloc[:t+1])
        mine = a[t]>=2 and f[t]<=0.40 and s[t]<=0.15
        tot+=1
        if r["har_vcp"]!=mine or (mine and abs(r["pivot"]-p[t])>1e-9):
            mism+=1
print("vcp mismatch", mism, "/", tot)
