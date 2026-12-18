"""Daytrading «kjøp åpningsfall» på Oslo Børs som ekte konto på 20 000 kr.
Hver dag: aksjer som åpner ≥ X % under gårsdagens close (ikke ex-utbytte-dag), omsetning > min_oms.
Kjøp på åpning, selg på close samme dag. Velg de N største fallene. Hele kontoen fordeles likt på N handler.
Walk-forward: X og trendfilter velges hvert år kun fra årene før (score = CAGR/|MaxDD|)."""
import warnings, itertools; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from kursdata import les_priser
df = les_priser("oslo", justert=False)
w = lambda c: df.pivot_table(index="Date", columns="Ticker", values=c)
O, C, V, DIV = w("Open"), w("Close"), w("Volume"), w("Dividends").fillna(0)
O, C, V, DIV = [x.loc["2015-01-01":] for x in (O, C, V, DIV)]
pc = C.shift(1); gap = O / pc - 1; oc = C / O - 1
oms = (C * V).rolling(20).median().shift(1); s200 = C.rolling(200).mean().shift(1)
exdiv = DIV > 0

def konto(X, trend, N, min_oms=10e6, slip=0.002, kap=20_000, fra="2016-01-01", til="2026-12-31", maks_oc=None):
    m = (gap <= -X) & (oms > min_oms) & ~exdiv & oc.notna()
    if trend: m &= pc > s200
    eq = kap; ut = []; n = 0
    for d in gap.loc[fra:til].index:
        row = gap.loc[d][m.loc[d]]
        if len(row):
            valgt = row.nsmallest(N).index
            del_ = eq / N; r = 0.0
            for t in valgt:
                f = 2 * max(29, 0.0015 * del_) + 2 * slip * del_
                r += del_ * oc.at[d, t] - f; n += 1
            eq += r
        ut.append(eq)
    return pd.Series(ut, index=gap.loc[fra:til].index), n

def nok(e):
    y = (e.index[-1] - e.index[0]).days / 365.25
    return (e.iloc[-1] / e.iloc[0]) ** (1 / y) - 1, (e / e.cummax() - 1).min()

print("Fast regel, hele 2016–2026:")
for X, trend, N, slip in [(0.04, False, 1, 0.002), (0.04, False, 2, 0.002), (0.04, False, 1, 0.004), (0.03, False, 1, 0.002), (0.06, False, 1, 0.002), (0.04, True, 1, 0.002)]:
    e, n = konto(X, trend, N, slip=slip); c, dd = nok(e)
    print(f"  gap≥{X:.0%} trend={trend!s:5s} N={N} slip/side {slip:.1%}: CAGR {c:6.1%} MaxDD {dd:6.1%} handler {n} (≈{n/11:.0f}/år) 20k -> {e.iloc[-1]:,.0f}")

# Walk-forward
GRID = list(itertools.product([0.03, 0.04, 0.05, 0.06, 0.08], [False, True], [1, 2]))
kurver = {g: konto(*g)[0] for g in GRID}
R = pd.DataFrame({g: k.pct_change().fillna(0) for g, k in kurver.items()})
oos = []
for Y in range(2019, 2027):
    tr = R[R.index.year < Y]
    sc = {g: (lambda c, d: c / max(abs(d), 0.1))(*nok((1 + tr[g]).cumprod())) for g in GRID}
    g = max(sc, key=sc.get); r = R.loc[R.index.year == Y, g]; oos.append(r)
    print(f"  WF {Y}: valgt gap≥{g[0]:.0%} trend={g[1]} N={g[2]} -> {(1+r).prod()-1:6.1%}")
e = (1 + pd.concat(oos)).cumprod() * 20_000; c, dd = nok(e)
print(f"WALK-FORWARD 2019–2026: CAGR {c:.1%}  MaxDD {dd:.1%}  20 000 -> {e.iloc[-1]:,.0f}")

print("\nVariant: gap mellom X og 10 %, velg MEST LIKVIDE (ikke største fall), N=1–2:")
def konto2(X, N, min_oms=20e6, slip=0.002, kap=20_000, fra="2016-01-01", til="2026-12-31"):
    m = (gap <= -X) & (gap >= -0.10) & (oms > min_oms) & ~exdiv & oc.notna()
    eq = kap; ut = []; n = 0; rr = []
    for d in gap.loc[fra:til].index:
        valgt = oms.loc[d][m.loc[d]].nlargest(N).index
        if len(valgt):
            del_ = eq / N
            for t in valgt:
                f = 2 * max(29, 0.0015 * del_) + 2 * slip * del_
                eq += del_ * oc.at[d, t] - f; n += 1; rr.append(oc.at[d, t])
        ut.append(eq)
    return pd.Series(ut, index=gap.loc[fra:til].index), n, np.array(rr)
for X in (0.03, 0.04, 0.05):
    for N in (1, 2):
        for per in [("2016-01-01", "2020-12-31"), ("2021-01-01", "2026-12-31")]:
            e, n, rr = konto2(X, N, fra=per[0], til=per[1]); c, dd = nok(e)
            print(f"  gap {X:.0%}-10% N={N} {per[0][:4]}-{per[1][:4]}: CAGR {c:6.1%} MaxDD {dd:6.1%} n={n} brutto snitt {rr.mean():.2%} verste dag {rr.min():.1%}")
