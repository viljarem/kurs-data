import pickle, numpy as np, pandas as pd, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from backtest import sim
data=pickle.load(open("/tmp/data.pkl","rb"))
b=pd.read_parquet("/tmp/ev_40d.parquet")
UP,DN,INK,MUTED,GRID="#2E9E6B","#D2504B","#1F2328","#6B7280","#E6E8EB"
BX=dict(boxstyle="round,pad=0.25",fc="white",ec="none",alpha=0.9)
def chart(t,dato,fil,tittel):
    e=b[(b.ticker==t)&(b.n==40)&(b.dato==dato)]
    r=sim.simuler(data,e,0.07,"SMA50").iloc[0]; d=data[t]
    i=int(r.i); ui=int(r.ut_i); inn=d.Open.iloc[i+1]; stop=max(r.base_lav,inn*0.93)
    aapen=bool(r.aapen) or ui>=len(d)-1
    s=max(0,i-60); en=min(len(d),(ui if not aapen else len(d)-1)+25)
    w=d.iloc[s:en]; x=np.arange(len(w))
    fig,(ax,av)=plt.subplots(2,1,figsize=(13,7.5),dpi=150,sharex=True,gridspec_kw=dict(height_ratios=[3.2,1],hspace=0.05))
    for a in (ax,av):
        a.set_facecolor("white"); a.grid(axis="y",color=GRID,lw=0.8); a.set_axisbelow(True)
        for sp in ("top","right"): a.spines[sp].set_visible(False)
        for sp in ("left","bottom"): a.spines[sp].set_color("#C9CDD2")
        a.tick_params(colors=MUTED,labelsize=8)
    # base box
    bi0=i-40-s; bi1=i-1-s
    ax.add_patch(Rectangle((bi0-0.5,r.base_lav),bi1-bi0+1,r.pivot-r.base_lav,fc="#3B6FD4",alpha=0.08,ec="#3B6FD4",lw=1))
    ax.text(bi0,r.pivot,f" 40D-base · dybde {r.dybde*100:.0f} %",va="bottom",fontsize=8.5,color="#3B6FD4")
    for k,(o,h,l,c) in enumerate(w[["Open","High","Low","Close"]].to_numpy()):
        col=UP if c>=o else DN
        ax.vlines(k,l,h,color=col,lw=0.8)
        ax.add_patch(Rectangle((k-0.32,min(o,c)),0.64,max(abs(c-o),1e-9),fc=col,ec=col,lw=0.5))
    ax.plot(x,w.SMA50,color="#E08A1E",lw=1.6,label="SMA50 (salgslinje)")
    ax.plot(x,w.SMA200,color="#8B5CF6",lw=1.6,label="SMA200")
    ex=(ui-s) if not aapen else len(w)-1
    ax.hlines(r.pivot,bi0,ex,color=INK,lw=1.2,ls="--"); rng=w.High.max()-w.Low.min(); dy_=0.025*rng if abs(stop-r.pivot)<0.04*rng else 0
    ax.text(ex+0.5,r.pivot-(dy_ if r.pivot<stop else -dy_),f"Pivot {r.pivot:.2f}",va="center",fontsize=8.5,color=INK)
    ax.hlines(stop,i+1-s,ex,color=DN,lw=1.2,ls=":"); ax.text(ex+0.5,stop+(dy_ if stop>r.pivot else -dy_),f"Stopp {stop:.2f} (−{(1-stop/inn)*100:.1f} %)",va="center",fontsize=8.5,color=DN)
    ax.annotate(f"Kjøp {inn:.2f}\n{d.index[i+1]:%d.%m.%y}",xy=(i+1-s,w.Low.iloc[i+1-s]),xytext=(i+1-s+3,min(w.Low.iloc[i-40-s:i+1-s].min(),stop)-0.09*(w.High.max()-w.Low.min())),
        ha="left",fontsize=8.5,color=INK,bbox=BX,arrowprops=dict(arrowstyle="-|>",color=UP,lw=1.5))
    ax.annotate("40D-BRUDD",xy=(i-s,w.High.iloc[i-s]),xytext=(i-s-6,w.High.iloc[i-s]+0.10*(w.High.max()-w.Low.min())),fontsize=9,weight="bold",color="#3B6FD4",bbox=BX,arrowprops=dict(arrowstyle="-",color="#3B6FD4",lw=1))
    last=d.Close.iloc[min(ui,len(d)-1)] if aapen else None
    if aapen:
        c=d.Close.iloc[-1]; R=(c/inn-1-0.003)*inn/(inn-stop)
        res=f"ÅPEN · {c/inn*100-100:+.1f} % ({R:+.1f}R) per {d.index[-1]:%d.%m.%Y}"
        ax.text(len(w)-1,c,"  ← siste close",va="center",fontsize=8.5,color=MUTED)
    else:
        ut=d.Open.iloc[ui] if ui>i+1 else stop
        ax.annotate(f"Solgt {ut:.2f}\n{d.index[ui]:%d.%m.%y}\n(close < SMA50)",xy=(ui-s,w.High.iloc[ui-s]),xytext=(ui-s+4,w.High.max()+0.02*(w.High.max()-w.Low.min())),ha="left",va="bottom",fontsize=8.5,color=INK,bbox=BX,arrowprops=dict(arrowstyle="-|>",color=DN,lw=1.5))
        res=f"LUKKET · {r.pct*100:+.0f} % ({r.R:+.1f}R) på {((d.index[ui]-d.index[i+1]).days//7) if (d.index[ui]-d.index[i+1]).days>=14 else (d.index[ui]-d.index[i+1]).days} {'uker' if (d.index[ui]-d.index[i+1]).days>=14 else 'dager'}"
    vol=w.Volume.to_numpy(); vc=[UP if c>=o else DN for o,c in w[["Open","Close"]].to_numpy()]
    av.bar(x,vol,color=vc,width=0.7,alpha=0.55)
    av.bar(i-s,vol[i-s],color="#3B6FD4",width=0.7)
    av.plot(x,w.Vsnitt50,color=MUTED,lw=1.2); av.text(i-s+1,vol[i-s],f"{r.volratio:.1f}× snittvolum",fontsize=8.5,color="#3B6FD4",va="top",bbox=BX)
    from matplotlib.ticker import FuncFormatter
    av.yaxis.set_major_formatter(FuncFormatter((lambda v,_: f"{v/1e6:.1f}") if w.Volume.max()>=1e6 else (lambda v,_: f"{v/1e3:.0f}")))
    av.set_ylabel("Volum (mill.)" if w.Volume.max()>=1e6 else "Volum (1000)",fontsize=8.5,color=MUTED)
    tk=np.linspace(0,len(w)-1,9).astype(int); av.set_xticks(tk); av.set_xticklabels([f"{w.index[k]:%d.%m.%y}" for k in tk])
    ax.set_xlim(-1,len(w)+9)
    ax.set_title(f"{tittel}   {res}",loc="left",fontsize=12,color=INK,weight="bold")
    ax.legend(loc="upper left",fontsize=8.5,frameon=False)
    fig.text(0.125,0.015,"Regler: 40d-motstand, volum ≥ 3×, basedybde ≤ 20 %, close ≤ 3 % over pivot, Close > SMA50 > SMA200. Kjøp på åpning dagen etter. Stopp maks 7 %. Salg neste åpning når close < SMA50.",fontsize=7.5,color=MUTED)
    fig.savefig(fil,bbox_inches="tight",facecolor="white"); plt.close(fig)
    print(fil,res)
#chart("MORLD.OL","2026-11-06","/mnt/project-files/backtest/charts/MORLD_40D_aapen.png","MORLD · 40D-brudd 06.11.2026")
#chart("SMOP.OL","2026-02-18","/mnt/project-files/backtest/charts/SMOP_40D_lukket.png","SMOP · 40D-brudd 18.02.2026")
chart("AFK.OL","2025-08-28","/mnt/project-files/backtest/charts/AFK_40D_tap.png","AFK · 40D-brudd 28.08.2025")
