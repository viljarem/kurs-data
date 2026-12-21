"""fyllkontroll.py – ville limitordrene faktisk blitt fylt?

Testen på dagskurser regner en kjøpslimit som fylt når dagens laveste kurs gikk under limiten. Her kontrolleres
det mot kurser gjennom dagen (timeskurser ca. 3 år tilbake, 5-minutterskurser 60 dager tilbake, fra Yahoo):

  1. Var kursen under limiten også i kursene gjennom dagen?
  2. Hvor mye ble omsatt under limiten? Det som ble omsatt under vår kurs måtte ha gått til vår ordre først,
     så er det minst like mye som ordren, ville hele ordren blitt fylt. Er det mindre, bare en del.

Yahoo mangler volum i dagens første bar (åpningsauksjon + første time/5 minutter). Det anslås som
dagsvolum − 20 % (sluttauksjon o.l.) − volumet i de andre barene, og fordeles jevnt mellom barens laveste og
høyeste kurs. Anslaget er sjekket med stikkprøver mot TradingView (se LESMEG).

    python -m backtest.forskning.fyllkontroll hent      # laster ned kurser gjennom dagen
    python -m backtest.forskning.fyllkontroll           # kontrollen (konto 100 000 kr)
"""
from __future__ import annotations

import pickle
import sys
import time

import numpy as np
import pandas as pd

from backtest.forskning import modell
from backtest.forskning.kjerne import DROPP, UT, last_panel

SLUTTAUKSJON = 0.20      # antatt andel av dagsvolumet som ikke ligger i den løpende handelen


def kandidater(marked: str = "oslo", fra: str = "2024-01-15") -> pd.DataFrame:
    k = pd.read_pickle(f"{UT}/kort_{marked}.pkl")
    g = k[modell.M_OPPSETT["bred"](k) & (k.d200 > 0) & (k.atr_pct <= modell.ATR_MAKS) & (k.dato >= fra)
          & ~k.ticker.isin(DROPP.get(marked, ()))]
    return g.reset_index(drop=True)


def hent(marked: str = "oslo") -> None:
    import yfinance as yf
    tk = sorted(kandidater(marked).ticker.unique())
    for intervall, periode in (("1h", "730d"), ("5m", "60d")):
        ut = {}
        for i in range(0, len(tk), 20):
            raa = None
            for forsok in range(4):
                try:
                    raa = yf.download(tk[i:i + 20], period=periode, interval=intervall, auto_adjust=False,
                                      group_by="ticker", threads=True, progress=False)
                    break
                except Exception as feil:  # noqa: BLE001
                    print("feil", str(feil)[:80], flush=True)
                    time.sleep(10 * (forsok + 1))
            if raa is None or len(raa) == 0:
                continue
            for t in tk[i:i + 20]:
                if t in raa.columns.get_level_values(0):
                    d = raa[t].dropna(subset=["Close"])
                    if len(d) > 20:
                        d.index = d.index.tz_convert("Europe/Oslo").tz_localize(None)
                        ut[t] = d[["Open", "High", "Low", "Close", "Volume"]].astype("float64")
            time.sleep(1.5)
        pickle.dump(ut, open(f"{UT}/fyll_intradag_{intervall}.pkl", "wb"), protocol=4)
        print(f"{intervall}: {len(ut)} aksjer, {sum(len(x) for x in ut.values()):,} barer", flush=True)


def _under(b: pd.DataFrame, lim: float, dagsvolum: float) -> dict:
    """Volum (antall aksjer) omsatt under limiten: i barer med volumtall, og anslått i barer uten."""
    lo, hi, v = b.Low.to_numpy(), b.High.to_numpy(), b.Volume.to_numpy()
    u = lo < lim
    # andel av barens volum som antas omsatt under limiten: jevnt fordelt mellom barens laveste og høyeste kurs
    andel = np.where(hi <= lim, 1.0, np.clip((lim - lo) / np.maximum(hi - lo, 1e-12), 0, 1))
    kjent = v > 0
    mangler = max(0.0, dagsvolum * (1 - SLUTTAUKSJON) - v.sum())      # anslått volum i barene uten volumtall
    n_ukjent = int((~kjent).sum())
    return dict(barer=float(u.sum()), kjent=float((v * andel)[u & kjent].sum()),
                anslag=float(mangler / n_ukjent * andel[u & ~kjent].sum()) if n_ukjent else 0.0,
                bare_ukjent=bool(u.any() and not (u & kjent).any()), lav=float(lo.min()) if len(lo) else np.nan)


def kontroll(marked: str = "oslo", konto: float = 100_000.0) -> pd.DataFrame:
    P = last_panel(marked)
    g = kandidater(marked)
    g = g[g.p_L10_XL5.notna()]                       # ordre som regnes som fylt i testen
    intr = {n: pickle.load(open(f"{UT}/fyll_intradag_{n}.pkl", "rb")) for n in ("1h", "5m")}
    dager = {n: {t: d.groupby(d.index.normalize()) for t, d in x.items()} for n, x in intr.items()}
    rader = []
    for t, e in g.groupby("ticker"):
        d = pd.DataFrame({k: P[k][t] for k in ("Open", "High", "Low", "Close", "Raa", "Volume")}).dropna(subset=["Close"]).astype("float64")
        for r in e.itertuples():
            j = r.i + 1
            dato = d.index[j]
            f = d.Raa.iloc[j] / d.Close.iloc[j]                       # fra justert til faktisk kurs
            lim = d.Close.iloc[r.i] * (1 - r.atr_pct) * f
            ordre = min(modell.STR["m_andel"] * konto, modell.OMS_TAK * r.oms)
            aapn = d.Open.iloc[j] * f
            rad = dict(ticker=t, dato=dato, lim=lim, ordre=ordre, oms=r.oms, pct=r.p_L10_XL5, aapning=aapn <= lim,
                       # avkastning hvis kjøpet i åpningsauksjonen regnes til limiten i stedet for åpningskursen
                       pct_lim=(1 + r.p_L10_XL5) * min(aapn, lim) / lim - 1,
                       gjennom=1 - d.Low.iloc[j] * f / lim, dagsvolum=d.Volume.iloc[j])
            for n in ("1h", "5m"):
                grp = dager[n].get(t)
                if grp is None or dato not in grp.groups:
                    rad[f"barer_{n}"] = np.nan
                    continue
                for k_, v_ in _under(grp.get_group(dato), lim, d.Volume.iloc[j]).items():
                    rad[f"{k_}_{n}"] = v_
            rader.append(rad)
    return pd.DataFrame(rader)


def klasser(R: pd.DataFrame, n: str) -> pd.DataFrame:
    """Deler testens fylte ordre i klasser etter hva kursene gjennom dagen viser."""
    x = R[R[f"barer_{n}"].notna()].copy()
    x["dekning_kjent"] = x[f"kjent_{n}"] * x.lim / x.ordre                           # bare barer med volumtall
    x["dekning"] = (x[f"kjent_{n}"] + x[f"anslag_{n}"]) * x.lim / x.ordre            # med anslag for første bar
    x["klasse"] = np.select(
        [x[f"barer_{n}"] == 0, x.dekning_kjent >= 1, x.aapning.astype(bool), x[f"bare_ukjent_{n}"].astype(bool)],
        ["5 kursen var ikke under limiten gjennom dagen", "1 minst hele ordren omsatt under limiten (målt)",
         "2 åpnet under limiten (åpningsauksjonen)", "3 under limiten bare i dagens første bar"],
        "4 mindre enn ordren omsatt under limiten (målt)")
    return x


def rapport(R: pd.DataFrame) -> pd.DataFrame:
    deler = []
    for n, navn in (("1h", "timeskurser"), ("5m", "5-minutterskurser")):
        x = klasser(R, n)
        if len(x) == 0:
            continue
        print(f"\n{navn}: {len(x)} fylte ordre i testen fra {x.dato.min().date()} til {x.dato.max().date()}, snitt {x.pct.mean():+.2%}")
        t = x.groupby("klasse").agg(antall=("pct", "size"), snitt_pct=("pct", "mean"), median_gjennom=("gjennom", "median"),
                                    median_dekning=("dekning", "median"))
        t["andel"] = t.antall / len(x)
        t["andel_av_gevinst"] = x.groupby("klasse").pct.sum() / x.pct.sum()
        t.insert(0, "kilde", navn)
        print(t[["antall", "andel", "snitt_pct", "andel_av_gevinst", "median_gjennom", "median_dekning"]].to_string(
            formatters={"andel": "{:.1%}".format, "snitt_pct": "{:+.2%}".format, "andel_av_gevinst": "{:.1%}".format,
                        "median_gjennom": "{:.2%}".format, "median_dekning": "{:.0f}x".format}))
        # hvor mye av gevinsten står igjen når bare den delen av ordren som ville blitt fylt, regnes med?
        print("  gevinst som står igjen (andel av testens):")
        for navn2, krav, kol in (("fylt andel = omsatt under limiten / ordren", 1, "pct"),
                                 ("... og det kreves 3× ordren for fullt fyll", 3, "pct"),
                                 ("... og 10× ordren", 10, "pct"),
                                 ("3× ordren, og åpningskjøp regnes til limiten", 3, "pct_lim"),
                                 ("10× ordren, og åpningskjøp regnes til limiten", 10, "pct_lim")):
            fylt = (x.dekning / krav).clip(upper=1.0).where(x[f"barer_{n}"] > 0, 0.0)
            print(f"    {navn2:46s} {(fylt * x[kol]).sum() / x.pct.sum():6.1%}   (fylt andel av ordrebeløpet {fylt.mean():.1%}, "
                  f"snitt per fylt krone {np.average(x[kol], weights=np.maximum(fylt, 1e-12)):+.2%})")
        deler.append(t.reset_index())
    return pd.concat(deler, ignore_index=True)


def kalibrer(ordre: float = 20_000.0) -> pd.DataFrame:
    """Hvor godt treffer antakelsen «volumet er jevnt fordelt mellom timens laveste og høyeste kurs»?
    Anslaget fra hele timen sammenlignes med et finere anslag fra 5-minuttersbarene i samme time, for limiter som
    ligger 2–50 % opp i timens kursspenn. feil_ved_N = andel tilfeller der timesanslaget sier minst N × ordren
    omsatt under limiten, mens det finere anslaget sier mindre enn én ordre."""
    M5 = pickle.load(open(f"{UT}/fyll_intradag_5m.pkl", "rb"))
    deler = []
    for t, d in M5.items():
        d = d[d.Volume > 0]
        if len(d) < 200 or t in DROPP.get("oslo", ()):
            continue
        gid = d.index.floor("h")
        g = d.groupby(gid)
        lo, hi = g.Low.transform("min"), g.High.transform("max")
        siste, vol, n = g.Close.last(), g.Volume.sum(), g.size()
        ok = (n >= 3) & (g.High.max() > g.Low.min())
        for dyp in (0.02, 0.05, 0.10, 0.25, 0.50):
            lim = lo + dyp * (hi - lo)
            a = np.where(d.High <= lim, 1.0, np.clip((lim - d.Low) / np.maximum(d.High - d.Low, 1e-12), 0, 1))
            a = np.where(d.High == d.Low, (d.Low < lim).astype(float), a)
            fin = (d.Volume * a).groupby(gid).sum()
            deler.append(pd.DataFrame({"dyp": dyp, "fin_kr": fin * siste, "grov_kr": vol * siste * dyp})[ok])
    R = pd.concat(deler, ignore_index=True)
    R["forhold"] = R.fin_kr / R.grov_kr
    T = R.groupby("dyp").agg(timer=("forhold", "size"), median_forhold=("forhold", "median"), p10_forhold=("forhold", lambda x: x.quantile(0.10)))
    for krav in (1, 3, 10):
        m = R[R.grov_kr >= ordre * krav]
        T[f"feil_ved_{krav}x"] = m.groupby("dyp").fin_kr.apply(lambda x: (x < ordre).mean())
    return T


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "hent":
        hent()
    elif len(sys.argv) > 1 and sys.argv[1] == "kalibrer":
        T = kalibrer()
        T.round(3).to_csv("backtest/forskning/resultater/fyllkontroll_kalibrering.csv")
        print(T.round(3).to_string())
    else:
        R = kontroll()
        R.to_pickle(f"{UT}/fyllkontroll.pkl")
        rapport(R).round(4).to_csv("backtest/forskning/resultater/fyllkontroll.csv", index=False)
