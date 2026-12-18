import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from backtest.kortsiktig.test_kortsiktig import oslo
D = oslo(); O, H, L, C, V = [D[k].loc["2015-01-01":] for k in ["Open", "High", "Low", "Close", "Volume"]]
pc = C.shift(1); oms = (C * V).rolling(20).median().shift(1); gap = O / pc - 1; oc = C / O - 1
for lo, hi in [(10e6, 50e6), (50e6, 200e6), (200e6, 1e13)]:
    m = (gap <= -0.04) & (oms > lo) & (oms <= hi)
    x = oc[m].stack(); print(f"omsetning {lo/1e6:.0f}-{hi/1e6:.0f} M: n={len(x)} snitt {x.mean():.2%} median {x.median():.2%}")
m = (gap <= -0.04) & (oms > 10e6)
x = oc[m].stack().dropna()
print(x.groupby(x.index.get_level_values(0).year).agg(["size", "mean", "median"]).round(4))
# åpning lik høy/lav? (mistenkelig: open = dagens low eller high nøyaktig)
s = pd.DataFrame({"oc": x, "open_er_low": (O[m] == L[m]).stack().reindex(x.index), "open_er_high": (O[m] == H[m]).stack().reindex(x.index)})
print("andel der open == dagens Low:", s.open_er_low.mean().round(3), " open == High:", s.open_er_high.mean().round(3))
print("snitt når open != Low og != High:", s[~s.open_er_low & ~s.open_er_high].oc.mean().round(4))
# eksempel til kontroll mot TradingView (nyeste 8)
ex = x.sort_index(level=0).tail(8)
for (d, t), r in ex.items(): print(d.date(), t, f"open {O.at[d,t]:.2f} prev close {pc.at[d,t]:.2f} close {C.at[d,t]:.2f} -> {r:.2%}")
