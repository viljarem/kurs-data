"""hent_data.py – laster ned lang kurshistorikk for forskningsløpet (ikke lagret i repoet).

    python -m backtest.forskning.hent_data oslo stockholm kobenhavn helsinki usa indekser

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


def rens_ohlc(P: dict) -> tuple[dict, dict]:
    """Fjerner dager uten omsetning og retter åpenbare feilkurser i Open/High/Low.

    1) Dager med volum 0 er ikke handelsdager (helligdager, ingen handler). Yahoo har ofte tullete
       Open/High/Low på slike rader. Hele raden tas ut.
    2) Åpning mer enn 25 % fra forrige slutt samtidig som dagens slutt er innen 10 %, eller åpning mer enn
       25 % under / 35 % over både forrige slutt og dagens slutt: Open settes til forrige slutt.
       Unntak: dager som selv ender mer enn 25 % ned (opp) – der beholdes en lav (høy) åpning som ekte.
    3) Low mer enn 25 % under både Open, Close og forrige slutt: Low settes til laveste av Open/Close.
       High mer enn 35 % over alle tre: High settes til høyeste av Open/Close.
    Regel 3 er bevisst forsiktig for limitordre-testene: en tvilsom bunnotering gir ikke «fylt ordre»."""
    V = P["Volume"].to_numpy(np.float64)
    C = P["Close"].to_numpy(np.float64)
    null = np.isfinite(C) & ~(V > 0)
    ny = {}
    for k in ("Open", "High", "Low", "Close", "Raa", "Volume"):
        a = P[k].to_numpy(np.float64).copy()
        a[null] = np.nan
        ny[k] = a
    O, H, L, C = ny["Open"], ny["High"], ny["Low"], ny["Close"]
    pc = pd.DataFrame(C).ffill().shift(1).to_numpy()
    with np.errstate(invalid="ignore", divide="ignore"):
        aapn = np.isfinite(C) & (np.abs(O / pc - 1) > 0.25) & (np.abs(C / pc - 1) < 0.10)
        # Ender dagen selv mer enn 25 % ned (opp), er en lav (høy) åpning troverdig: ekte krakk åpner ofte på bunnen.
        # Da skal åpningen stå, ellers ser det ut som om stopp-tap ble fylt på stoppkursen når kursen gapet rett forbi.
        ned_ekte, opp_ekte = C / pc - 1 < -0.25, C / pc - 1 > 0.25
        aapn |= np.isfinite(C) & (((O < 0.75 * np.fmin(pc, C)) & ~ned_ekte) | ((O > 1.35 * np.fmax(pc, C)) & ~opp_ekte))
        O[aapn] = pc[aapn]
        gulv = np.fmin(np.fmin(O, C), pc)
        tak = np.fmax(np.fmax(O, C), pc)
        lav = np.isfinite(C) & (L < 0.75 * gulv)
        hoy = np.isfinite(C) & (H > 1.35 * tak)
        L[lav] = np.fmin(O, C)[lav]
        H[hoy] = np.fmax(O, C)[hoy]
        # konsistens: Low <= min(O, C) og High >= max(O, C)
        np.fmin(L, np.fmin(O, C), out=L, where=np.isfinite(C))
        np.fmax(H, np.fmax(O, C), out=H, where=np.isfinite(C))
    ut = {k: pd.DataFrame(v.astype(np.float32), index=P[k].index, columns=P[k].columns) for k, v in ny.items()}
    return ut, {"volum0": int(null.sum()), "aapning": int(aapn.sum()), "lav": int(lav.sum()), "hoy": int(hoy.sum())}


INDEKSER = ["OSEBX.OL", "OBX.OL", "^OMXSPI", "^GSPC", "^OMXC25", "^OMXH25", "SEKNOK=X", "DKKNOK=X", "EURNOK=X", "USDNOK=X"]


def hent_indekser() -> None:
    """Sluttkurser for indekser og valuta (brukes til markedsfilter og sammenligning): /tmp/forskning/indekser.pkl."""
    import yfinance as yf
    ut = {}
    for t in INDEKSER:
        try:
            c = yf.download(t, start="2000-01-01", interval="1d", auto_adjust=False, progress=False)["Close"]
            c = c.iloc[:, 0] if isinstance(c, pd.DataFrame) else c
            ut[t] = c.dropna().astype("float64").rename(t)
        except Exception as feil:  # noqa: BLE001
            print("   indeks", t, "feil:", str(feil)[:80], flush=True)
    os.makedirs(UT, exist_ok=True)
    pickle.dump(ut, open(f"{UT}/indekser.pkl", "wb"), protocol=4)
    print("indekser:", {k: str(v.index[-1].date()) for k, v in ut.items()}, flush=True)


def rens_lagret(marked: str, ny: bool = False) -> None:
    """Renser et nedlastet panel (beholder originalen som <marked>_urenset.pkl).
    ny=True: panelet i <marked>.pkl er nettopp lastet ned og erstatter den gamle originalen."""
    sti, orig = f"{UT}/{marked}.pkl", f"{UT}/{marked}_urenset.pkl"
    if ny or not os.path.exists(orig):
        os.replace(sti, orig)
    P = pickle.load(open(orig, "rb"))
    ny, logg = rens_utbytte(P)
    ny, ant = rens_ohlc(ny)
    pickle.dump(ny, open(sti, "wb"), protocol=4)
    logg.to_csv(f"{UT}/utbyttefeil_{marked}.csv", index=False)
    print(f"{marked}: fjernet {len(logg)} gale utbytter i {logg.ticker.nunique()} tickere; "
          f"dager uten omsetning {ant['volum0']:,}, rettet åpning {ant['aapning']}, lav {ant['lav']}, høy {ant['hoy']}", flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "--rens":
        for m in sys.argv[2:]:
            rens_lagret(m)
    else:
        for m in sys.argv[1:]:
            if m == "indekser":
                hent_indekser()
                continue
            hent(m)
            rens_lagret(m, ny=True)
