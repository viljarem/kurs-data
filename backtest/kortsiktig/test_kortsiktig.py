"""Kortsiktige strategier testet på daglige OHLC (Oslo + 100 store amerikanske aksjer), 2015–2026.
Måler BRUTTO snittavkastning per handel og sammenligner med hva én handel koster for en konto på 20 000 kr.

Kostnad tur/retur (anslag):
  Oslo:  2 × 29 kr på 20 000 kr = 0,29 % + spread ~0,2 %          = ~0,5 %
  USA:   2 × minstekurtasje ~0,29 % + spread ~0,05 % (+ valuta 0,5 % hvis NOK veksles hver gang) = ~0,35–0,85 %
"""
import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd

def oslo():
    from kursdata import les_priser
    df = les_priser("oslo", justert=False)
    w = lambda c: df.pivot_table(index="Date", columns="Ticker", values=c)
    return {k: w(k) for k in ["Open", "High", "Low", "Close", "Volume"]}

def usa():
    d = pd.read_pickle("/tmp/us.pkl"); f = d["Adj Close"] / d["Close"]
    out = {k: d[k] * f for k in ["Open", "High", "Low", "Close"]}; out["Volume"] = d["Volume"]
    for k in out: out[k] = out[k].drop(columns=[c for c in ["SPY", "QQQ"] if c in out[k].columns])
    return out

def rsi(c, n=2):
    d = c.diff(); up = d.clip(lower=0).ewm(alpha=1/n, adjust=False).mean(); dn = (-d.clip(upper=0)).ewm(alpha=1/n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn)

def test(D, navn, min_oms):
    O, H, L, C, V = D["Open"], D["High"], D["Low"], D["Close"], D["Volume"]
    O, H, L, C, V = [x.loc["2015-01-01":] for x in (O, H, L, C, V)]
    pc = C.shift(1); oms = (C * V).rolling(20).median().shift(1)
    lik = oms > min_oms
    s200 = C.rolling(200).mean().shift(1); s5 = C.rolling(5).mean()
    up = pc > s200  # opptrend kjent før åpning
    oc = C / O - 1; on = O.shift(-1) / C - 1; gap = O / pc - 1; dag = C / pc - 1
    res = {}
    def add(k, r, m):
        x = r[m & lik].stack().dropna(); x = x[(x > -0.5) & (x < 1)]
        res[k] = x
    # Daytrading (åpning -> slutt)
    add("DAY: alle dager åpning→slutt", oc, pd.DataFrame(True, index=oc.index, columns=oc.columns))
    add("DAY: gap ned ≥2 %, opptrend, kjøp åpning→slutt", oc, (gap <= -0.02) & up)
    add("DAY: gap ned ≥4 %, kjøp åpning→slutt", oc, gap <= -0.04)
    add("DAY: gap opp ≥3 %, kjøp åpning→slutt", oc, gap >= 0.03)
    add("DAY: gap opp ≥3 %, SHORT åpning→slutt", -oc, gap >= 0.03)
    # Over natten
    add("NATT: alle dager slutt→åpning", on, pd.DataFrame(True, index=on.index, columns=on.columns))
    add("NATT: etter fall ≥3 % i dag, opptrend", on, (dag <= -0.03) & (C > s200))
    # Swing 1–10 dager: RSI2 (Connors), kjøp på slutt, salg på slutt når close > SMA5 (maks 10 d)
    r2 = rsi(C, 2); sig = (r2 < 10) & (C > C.rolling(200).mean()) & lik
    Cv = C.to_numpy(); S5 = s5.to_numpy(); rr = []
    for j in range(C.shape[1]):
        idx = np.flatnonzero(sig.iloc[:, j].to_numpy()); last = -1
        for i in idx:
            if i <= last: continue
            for k in range(i + 1, min(i + 11, len(Cv))):
                if Cv[k, j] > S5[k, j] or k == i + 10: break
            if k < len(Cv) and np.isfinite(Cv[k, j]) and np.isfinite(Cv[i, j]):
                rr.append(Cv[k, j] / Cv[i, j] - 1); last = k
    res["SWING: RSI2<10 i opptrend, ut over SMA5 (≤10 d)"] = pd.Series(rr)
    yrs = 12
    print(f"\n=== {navn} (likvide aksjer, omsetning > {min_oms/1e6:.0f} M per dag) ===")
    print(f"{'Strategi':52s} {'n':>7s} {'per år':>7s} {'snitt brutto':>12s} {'median':>8s} {'treff':>6s}")
    for k, x in res.items():
        print(f"{k:52s} {len(x):7d} {len(x)/yrs:7.0f} {x.mean():12.2%} {x.median():8.2%} {(x>0).mean():6.0%}")

test(oslo(), "OSLO BØRS 2015–2026", 10e6)
test(usa(), "USA, 100 store aksjer 2015–2026", 50e6)
