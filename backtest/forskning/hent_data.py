"""hent_data.py – laster ned lang kurshistorikk for forskningsløpet (ikke lagret i repoet).

    python -m backtest.forskning.hent_data oslo stockholm kobenhavn helsinki usa

Kilde: Yahoo Finance (ujustert + utbytte, som kursdata). Renses med kursdata.kvalitet
(OHLC-retting, utbyttefeil, bad ticks) og utbyttejusteres. Til slutt fjernes åpenbart gale utbytter fra
justeringen (rens_utbytte). Kan også kjøres på lagrede paneler: --rens oslo stockholm ...
Lagres som brede paneler
(dato × ticker, float32) i /tmp/forskning/<marked>.pkl:
    {"Open","High","Low","Close": utbyttejustert, "Raa": ujustert close, "Volume"}
"""
from __future__ import annotations
import sys, time, pickle, os
import numpy as np, pandas as pd
from kursdata import kvalitet, lager, yahoo

UT = "/tmp/forskning"
UNIV = os.path.join(os.path.dirname(__file__), "univers")
START = {"oslo": "2000-01-01", "stockholm": "2000-01-01", "kobenhavn": "2000-01-01",
         "helsinki": "2000-01-01", "usa": "2004-01-01"}


def tickere(marked: str) -> list[str]:
    if marked == "oslo":
        return pd.read_csv("data/oslo/tickere.csv")["ticker"].tolist()
    if marked == "usa":
        s = pd.read_csv(f"{UNIV}/usa.csv")["symbol"].astype(str)
        return sorted(set(s.str.replace(".", "-", regex=False)))
    return open(f"{UNIV}/{marked}.txt").read().split()


def last_ned(tk: list[str], start: str) -> pd.DataFrame:
    import yfinance as yf
    for forsok in range(5):
        try:
            raa = yf.download(tickers=tk, start=start, interval="1d", auto_adjust=False, actions=True,
                              group_by="ticker", threads=True, progress=False)
            d = yahoo.til_langt_format(raa, tk)
            if len(d): return d
        except Exception as feil:  # noqa: BLE001
            print("   feil:", str(feil)[:100], flush=True)
        time.sleep(10 * (forsok + 1))
    return yahoo.tom()


def hent(marked: str, bunt: int = 100) -> None:
    tk = tickere(marked); deler = []
    naa = pd.Timestamp.now().normalize() + pd.Timedelta(hours=23)
    for i in range(0, len(tk), bunt):
        d = last_ned(tk[i:i + bunt], START[marked])
        if d.empty: print(f"   {marked} bunt {i}: tom", flush=True); continue
        d = d.dropna(subset=["Close"])
        d, _ = kvalitet.grunnrens(d, naa)
        d, _ = kvalitet.fjern_spikes(d)
        d = lager.utbyttejuster(d.assign(Raa=d["Close"]))
        deler.append(d)
        print(f"   {marked}: {min(i + bunt, len(tk))}/{len(tk)}  rader {sum(len(x) for x in deler):,}", flush=True)
        time.sleep(1.5)
    df = pd.concat(deler, ignore_index=True)
    ut = {k: df.pivot(index="Date", columns="Ticker", values=k).astype("float32")
          for k in ["Open", "High", "Low", "Close", "Raa", "Volume"]}
    os.makedirs(UT, exist_ok=True)
    pickle.dump(ut, open(f"{UT}/{marked}.pkl", "wb"), protocol=4)
    c = ut["Close"]
    print(f"{marked}: {c.shape[1]} tickere, {c.index[0].date()} – {c.index[-1].date()}, "
          f"{int(c.notna().sum().sum()):,} kursdager", flush=True)


def rens_utbytte(P: dict, grense: float = 0.10) -> tuple[dict, pd.DataFrame]:
    """Fjerner åpenbart gale utbytter fra utbyttejusteringen.

    Yahoo har for en del aksjer utbyttebeløp som ikke er splittjustert eller står i feil enhet. Da blir
    «utbyttet» 15–99 % av kursen, og den justerte serien får et falskt hopp på ex-dato. Regel: et utbytte
    over `grense` av forrige sluttkurs godtas bare hvis den ujusterte kursen faktisk falt minst halvparten
    så mye på ex-dato. Ellers regnes det som feil og tas ut av justeringen.
    Returnerer nytt panel og en logg over utbyttene som ble fjernet."""
    ny = {k: v.copy() for k, v in P.items()}
    logg = []
    C, R = P["Close"], P["Raa"]
    for t in C.columns:
        c = C[t].to_numpy(np.float64)
        r = R[t].to_numpy(np.float64)
        ok = np.isfinite(c) & np.isfinite(r) & (r > 0) & (c > 0)
        if ok.sum() < 3:
            continue
        ix = np.flatnonzero(ok)
        f = c[ix] / r[ix]
        d = np.zeros(len(ix))
        d[1:] = 1 - f[:-1] / f[1:]
        d[d < 3e-4] = 0.0
        rr = np.zeros(len(ix))
        rr[1:] = r[ix][1:] / r[ix][:-1] - 1
        feil = (d > grense) & (rr > -0.5 * d)
        if not feil.any():
            continue
        for k in np.flatnonzero(feil):
            logg.append((t, C.index[ix[k]], d[k], rr[k]))
        d[feil] = 0.0
        fn = np.ones(len(ix))
        fn[:-1] = np.cumprod((1 - d[1:])[::-1])[::-1]
        forhold = fn / f
        for kol in ("Open", "High", "Low", "Close"):
            a = ny[kol][t].to_numpy(np.float64).copy()
            raa_kol = P[kol][t].to_numpy(np.float64)[ix] / f      # tilbake til ujustert nivå
            a[ix] = raa_kol * fn
            ny[kol][t] = a.astype(np.float32)
    return ny, pd.DataFrame(logg, columns=["ticker", "dato", "utbytte_andel", "kursendring"])


def rens_lagret(marked: str) -> None:
    """Renser et allerede nedlastet panel (beholder originalen som <marked>_urenset.pkl)."""
    sti, orig = f"{UT}/{marked}.pkl", f"{UT}/{marked}_urenset.pkl"
    if not os.path.exists(orig):
        os.replace(sti, orig)
    P = pickle.load(open(orig, "rb"))
    ny, logg = rens_utbytte(P)
    pickle.dump(ny, open(sti, "wb"), protocol=4)
    logg.to_csv(f"{UT}/utbyttefeil_{marked}.csv", index=False)
    print(f"{marked}: fjernet {len(logg)} gale utbytter i {logg.ticker.nunique()} tickere", flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "--rens":
        for m in sys.argv[2:]:
            rens_lagret(m)
    else:
        for m in sys.argv[1:]:
            hent(m)
            rens_lagret(m)
