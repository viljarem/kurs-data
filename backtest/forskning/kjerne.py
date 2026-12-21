"""kjerne.py – felles rammeverk for forskningsløpet: indikatorer, mønsterdetektorer og handelssimulering.

Alt regnes per ticker på kompakte arrays (uten hull). Signal på dag i er kjent ved close dag i.
Kjøp skjer på åpning dag i+1 (unntatt PB_C, som kjøper på close dag i).

Mønstre (type):
  BRK20/40/60   brudd over høyeste High siste n dager (første kryss)
  HH52          brudd over høyeste High siste 252 dager («ny 52-ukers topp»)
  VCP           volatilitetskontraksjon (samme kode som backtest/signaler.py)
  EXPL          eksplosjonsdag: stor oppgang på høyt volum, close høyt i dagens intervall
  HHHL          higher low + brudd over siste svingtopp (Dow-struktur)
  DBOT6/8/10    dobbel bunn (sikksakk med 6/8/10 % terskel), brudd over midttoppen
  PB_C / PB_O   tilbakefall i opptrend (RSI2 lav), kjøp på close / neste åpning
  RAND          referanse: tilfeldige dager (hver 15. dag per ticker)
"""
from __future__ import annotations

import os
import pickle
import zlib

import numpy as np
import pandas as pd
from numba import njit

from backtest.signaler import _vcp_per_dag

UT = "/tmp/forskning"
# Likviditet i lokal valuta per dag (median 20 d) og minste kurs
MIN_OMS = {"oslo": 1e6, "stockholm": 1e6, "kobenhavn": 0.7e6, "helsinki": 1e5, "usa": 2e6}
MIN_KURS = {"oslo": 1.0, "stockholm": 1.0, "kobenhavn": 1.0, "helsinki": 0.2, "usa": 3.0}
MAKS_DAGER = 750
# Tickere som er kopier av en annen i samme marked (samme selskap: A/B-aksjer eller navnebytte hos Yahoo).
# Den minst omsatte i hvert par holdes utenfor, ellers telles samme handel to ganger.
DROPP = {
    "oslo": {"AHTS.OL", "OSEBX.OL"},      # OSEBX.OL er hovedindeksen, ikke en aksje
    "stockholm": {"ATCO-B.ST", "ERIC-A.ST", "INVE-A.ST", "VOLV-A.ST", "SKF-A.ST", "SSAB-A.ST"},
    "kobenhavn": {"MAERSK-A.CO", "ROCK-A.CO", "HLUN-A.CO"},
    "helsinki": {"ORNAV.HE", "KESKOA.HE"},
    "usa": {"GOOG", "FOX", "NWS", "UA", "BATRA", "CENT", "FWONA", "LBTYK", "LEN-B", "LILA", "LLYVA", "ZG", "GLIBA"},
}

# exit-regler: (slag, kolonne/antall). slag 0 = close under kolonne -> selg neste åpning,
# 1 = tidsexit (selg på close etter N dager), 2 = close over kolonne -> selg på close (maks N dager)
EXITS = {
    "SMA10": (0, "SMA10"), "SMA20": (0, "SMA20"), "SMA50": (0, "SMA50"), "SMA100": (0, "SMA100"),
    "SMA150": (0, "SMA150"), "SMA200": (0, "SMA200"), "SL": (0, "SvingLav"), "DON20": (0, "Don20"),
    "T1": (1, 1), "T3": (1, 3), "T5": (1, 5), "T10": (1, 10), "T20": (1, 20),
}
EXITS_PB = {"X5": (2, "SMA5", 10), "T2": (1, 2), "T5": (1, 5)}


def last_panel(marked: str) -> dict[str, pd.DataFrame]:
    return pickle.load(open(f"{UT}/{marked}.pkl", "rb"))


# ---------------------------------------------------------------------------
# numba-kjerner
# ---------------------------------------------------------------------------
@njit(cache=True)
def _sim(o, h, l, c, arr, i_sig, stop_ref, stop_cap, slag, ndager, inn_close, maks_dager):
    n_ev = len(i_sig)
    n = len(c)
    pct = np.full(n_ev, np.nan)
    ut_i = np.full(n_ev, -1, np.int64)
    risiko = np.full(n_ev, np.nan)
    aapen = np.zeros(n_ev, np.bool_)
    for e in range(n_ev):
        i = i_sig[e]
        if inn_close:
            j0 = i
            inn = c[i]
        else:
            if i + 1 >= n:
                continue
            j0 = i + 1
            inn = o[j0]
        if not (inn > 0):
            continue
        stop = inn * (1 - stop_cap)
        sr = stop_ref[e]
        if sr == sr and sr > stop:
            stop = sr
        if not (inn > stop):
            continue
        ut = np.nan
        j = j0
        while True:
            if not (inn_close and j == j0):
                if l[j] <= stop:
                    ut = min(o[j], stop) if j > j0 else stop
                    break
            holdt = j - j0 + (0 if inn_close else 1)
            if slag == 0:
                a = arr[j]
                if a == a and c[j] < a:
                    if j + 1 < n:
                        ut = o[j + 1]
                        j = j + 1
                    else:
                        ut = c[j]
                        aapen[e] = True
                    break
            elif slag == 1:
                if holdt >= ndager:
                    ut = c[j]
                    break
            else:
                a = arr[j]
                if (j > j0 or not inn_close) and ((a == a and c[j] > a) or holdt >= ndager):
                    ut = c[j]
                    break
            if j - j0 >= maks_dager or j + 1 >= n:
                ut = c[j]
                aapen[e] = j + 1 >= n
                break
            j += 1
        pct[e] = ut / inn - 1
        ut_i[e] = j
        risiko[e] = (inn - stop) / inn
    return pct, ut_i, risiko, aapen


@njit(cache=True)
def _sving_struktur(h, l, w):
    """Siste og nest siste bekreftede svingtopp/-bunn, slik de er kjent på dag i (bekreftes w dager etter)."""
    n = len(h)
    sh = np.full(n, np.nan)
    psh = np.full(n, np.nan)
    sl = np.full(n, np.nan)
    psl = np.full(n, np.nan)
    c_sh = np.nan
    c_psh = np.nan
    c_sl = np.nan
    c_psl = np.nan
    for i in range(n):
        k = i - w
        if k >= w:
            er_h = True
            er_l = True
            for j in range(k - w, k + w + 1):
                if h[j] > h[k]:
                    er_h = False
                if l[j] < l[k]:
                    er_l = False
            if er_h:
                c_psh = c_sh
                c_sh = h[k]
            if er_l:
                c_psl = c_sl
                c_sl = l[k]
        sh[i] = c_sh
        psh[i] = c_psh
        sl[i] = c_sl
        psl[i] = c_psl
    return sh, psh, sl, psl


@njit(cache=True)
def _dobbel_bunn(h, l, c, theta, tol, min_avst, maks_avst, min_fall):
    """Sikksakk med terskel theta. Signal dag i: siste fire vendepunkter er H0, L1, M, L2 med
    L2 ≈ L1 (innen tol), fall H0->L1 >= min_fall, og close krysser over M første gang etter L2."""
    n = len(c)
    sig = np.zeros(n, np.bool_)
    nakke = np.full(n, np.nan)
    bunn2 = np.full(n, np.nan)
    avst = np.zeros(n, np.int64)
    pp = np.zeros(4)      # priser for siste fire vendepunkter (eldst først)
    pi = np.zeros(4, np.int64)
    pt = np.zeros(4, np.int64)   # 1 = topp, -1 = bunn
    ant = 0
    retning = 1
    ekst_p = h[0]
    ekst_i = 0
    signalert = False
    for i in range(1, n):
        ny = False
        if retning == 1:
            if h[i] > ekst_p:
                ekst_p = h[i]
                ekst_i = i
            elif l[i] < ekst_p * (1 - theta):
                for q in range(3):
                    pp[q] = pp[q + 1]; pi[q] = pi[q + 1]; pt[q] = pt[q + 1]
                pp[3] = ekst_p; pi[3] = ekst_i; pt[3] = 1
                ant += 1
                retning = -1
                ekst_p = l[i]
                ekst_i = i
        else:
            if l[i] < ekst_p:
                ekst_p = l[i]
                ekst_i = i
            elif h[i] > ekst_p * (1 + theta):
                for q in range(3):
                    pp[q] = pp[q + 1]; pi[q] = pi[q + 1]; pt[q] = pt[q + 1]
                pp[3] = ekst_p; pi[3] = ekst_i; pt[3] = -1
                ant += 1
                retning = 1
                ekst_p = h[i]
                ekst_i = i
                ny = True
        if ny:
            signalert = False
        if retning == 1 and ant >= 4 and pt[3] == -1 and not signalert:
            h0 = pp[0]; l1 = pp[1]; m = pp[2]; l2 = pp[3]
            d = pi[3] - pi[1]
            if (abs(l2 / l1 - 1) <= tol and d >= min_avst and d <= maks_avst
                    and (h0 - l1) / h0 >= min_fall and c[i] > m and c[i - 1] <= m):
                sig[i] = True
                nakke[i] = m
                bunn2[i] = l2
                avst[i] = d
                signalert = True
    return sig, nakke, bunn2, avst


@njit(cache=True)
def _flagg(h, l, n_vindu, stang_vindu):
    """For hver dag i: toppen i de n_vindu foregående dagene (tH), flaggets lengde og dybde, og
    stangens høyde (toppen mot laveste Low i stang_vindu dager før toppen)."""
    n = len(h)
    lengde = np.zeros(n, np.int64)
    dybde = np.full(n, np.nan)
    stang = np.full(n, np.nan)
    for i in range(n_vindu + stang_vindu, n):
        th = i - 1
        for j in range(i - 1, i - n_vindu - 1, -1):
            if h[j] > h[th]:
                th = j
        hh = h[th]
        fl = hh
        for j in range(th + 1, i):
            if l[j] < fl:
                fl = l[j]
        pl = l[th]
        for j in range(th - stang_vindu, th + 1):
            if l[j] < pl:
                pl = l[j]
        lengde[i] = i - th
        dybde[i] = 1 - fl / hh
        stang[i] = hh / pl - 1 if pl > 0 else np.nan
    return lengde, dybde, stang


def _rsi(c: pd.Series, n: int = 2) -> pd.Series:
    d = c.diff()
    opp = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    ned = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + opp / ned)


# ---------------------------------------------------------------------------
# indikatorer per ticker
# ---------------------------------------------------------------------------
def indikatorer(d: pd.DataFrame) -> pd.DataFrame:
    c, h, l, v = d["Close"], d["High"], d["Low"], d["Volume"]
    for p in (5, 10, 20, 50, 100, 150, 200):
        d[f"SMA{p}"] = c.rolling(p).mean()
    d["Hi52"] = h.rolling(252, min_periods=200).max()
    d["Lo52"] = l.rolling(252, min_periods=200).min()
    d["Vsnitt50"] = v.rolling(50, min_periods=10).mean().shift(1)
    d["Oms20"] = (d["Raa"] * v).rolling(20).median()
    pc = c.shift(1)
    tr = np.maximum(h - l, np.maximum((h - pc).abs(), (l - pc).abs()))
    d["ATR20"] = tr.rolling(20).mean()
    d["Don20"] = l.rolling(20).min().shift(1)
    d["RSI2"] = _rsi(c, 2)
    s50, s150, s200 = d["SMA50"], d["SMA150"], d["SMA200"]
    k = np.vstack([
        ((c > s150) & (c > s200)).to_numpy(), (s150 > s200).to_numpy(),
        (s200 > s200.shift(22)).to_numpy(), ((s50 > s150) & (s150 > s200)).to_numpy(),
        (c > s50).to_numpy(), (c >= d["Lo52"] * 1.30).to_numpy(), (c >= d["Hi52"] * 0.75).to_numpy(),
    ])
    d["TT"] = k.sum(axis=0)
    sh, psh, sl, psl = _sving_struktur(h.to_numpy(np.float64), l.to_numpy(np.float64), 5)
    d["SvingHoy"], d["SvingHoy2"], d["SvingLav"], d["SvingLav2"] = sh, psh, sl, psl
    return d


def _felles(d: pd.DataFrame, i: np.ndarray) -> dict:
    c = d["Close"].to_numpy()
    h, l = d["High"].to_numpy(), d["Low"].to_numpy()
    return {
        "volratio": (d["Volume"].to_numpy() / np.where(d["Vsnitt50"].to_numpy() > 0, d["Vsnitt50"].to_numpy(), np.nan))[i],
        "tt": d["TT"].to_numpy()[i], "rs": d["RS"].to_numpy()[i], "oms": d["Oms20"].to_numpy()[i],
        "kurs": d["Raa"].to_numpy()[i], "dag_avk": c[i] / c[i - 1] - 1,
        "gap": d["Open"].to_numpy()[i] / c[i - 1] - 1,
        "close_pos": ((c - l) / np.maximum(h - l, 1e-12))[i],
        "atr_pct": (d["ATR20"].to_numpy() / c)[i], "d52": (c / d["Hi52"].to_numpy() - 1)[i],
        "over200": (c > d["SMA200"].to_numpy())[i], "rsi2": d["RSI2"].to_numpy()[i],
    }


# ---------------------------------------------------------------------------
# detektorer: returnerer DataFrame med i, type, stop_ref + egne egenskaper
# ---------------------------------------------------------------------------
def det_brk(d: pd.DataFrame, n: int, navn: str) -> pd.DataFrame | None:
    c = d["Close"]
    mot = d["High"].rolling(n).max().shift(1)
    bunn = d["Low"].rolling(n).min().shift(1)
    kryss = ((c > mot) & (c.shift(1) <= mot.shift(1))).to_numpy()
    i = np.flatnonzero(kryss)
    if len(i) == 0:
        return None
    m, b = mot.to_numpy()[i], bunn.to_numpy()[i]
    ut = {"i": i, "type": navn, "stop_ref": b, "pivot": m, "dybde": (m - b) / m, "ext": c.to_numpy()[i] / m - 1}
    if n == 20:
        lg, dy, st = _flagg(d["High"].to_numpy(np.float64), d["Low"].to_numpy(np.float64), 20, 25)
        ut.update({"fl_lengde": lg[i], "fl_dybde": dy[i], "fl_stang": st[i]})
    return pd.DataFrame(ut)


def det_vcp(d: pd.DataFrame) -> pd.DataFrame | None:
    hoy, lav, c = d["High"].to_numpy(np.float64), d["Low"].to_numpy(np.float64), d["Close"].to_numpy(np.float64)
    a, f, s, p, st, vr, sb = _vcp_per_dag(hoy, lav, d["Volume"].to_numpy(np.float64), 120, 5, 0.03, 1.15, 6)
    pf, af = np.roll(p, 1), np.roll(a, 1)
    ok = np.zeros(len(c), bool)
    ok[1:] = (af[1:] >= 2) & (c[:-1] <= pf[1:]) & (c[1:] > pf[1:])
    i = np.flatnonzero(ok)
    if len(i) == 0:
        return None
    return pd.DataFrame({"i": i, "type": "VCP", "stop_ref": np.roll(sb, 1)[i], "pivot": pf[i],
                         "dybde": np.roll(f, 1)[i], "siste_dyp": np.roll(s, 1)[i], "antall": af[i],
                         "ext": c[i] / pf[i] - 1})


def det_expl(d: pd.DataFrame) -> pd.DataFrame | None:
    c, v = d["Close"].to_numpy(), d["Volume"].to_numpy()
    r = np.full(len(c), np.nan)
    r[1:] = c[1:] / c[:-1] - 1
    vr = v / np.where(d["Vsnitt50"].to_numpy() > 0, d["Vsnitt50"].to_numpy(), np.nan)
    i = np.flatnonzero((r >= 0.04) & (vr >= 2.0))
    if len(i) == 0:
        return None
    return pd.DataFrame({"i": i, "type": "EXPL", "stop_ref": d["Low"].to_numpy()[i]})


def det_hhhl(d: pd.DataFrame) -> pd.DataFrame | None:
    c = d["Close"].to_numpy()
    sh, sl, psl, psh = d["SvingHoy"].to_numpy(), d["SvingLav"].to_numpy(), d["SvingLav2"].to_numpy(), d["SvingHoy2"].to_numpy()
    ok = np.zeros(len(c), bool)
    ok[1:] = (c[1:] > sh[1:]) & (c[:-1] <= sh[1:]) & (sl[1:] > psl[1:])
    i = np.flatnonzero(ok)
    if len(i) == 0:
        return None
    return pd.DataFrame({"i": i, "type": "HHHL", "stop_ref": sl[i], "pivot": sh[i], "hh": sh[i] > psh[i],
                         "ext": c[i] / sh[i] - 1})


def det_dbot(d: pd.DataFrame, theta: float, navn: str) -> pd.DataFrame | None:
    sig, nakke, b2, av = _dobbel_bunn(d["High"].to_numpy(np.float64), d["Low"].to_numpy(np.float64),
                                      d["Close"].to_numpy(np.float64), theta, 0.04, 10, 80, 0.15)
    i = np.flatnonzero(sig)
    if len(i) == 0:
        return None
    return pd.DataFrame({"i": i, "type": navn, "stop_ref": b2[i], "pivot": nakke[i], "avstand": av[i],
                         "ext": d["Close"].to_numpy()[i] / nakke[i] - 1})


def det_pb(d: pd.DataFrame) -> pd.DataFrame | None:
    c = d["Close"].to_numpy()
    ok = (d["RSI2"].to_numpy() < 10) & (c > d["SMA200"].to_numpy())
    i = np.flatnonzero(ok)
    if len(i) == 0:
        return None
    ned = pd.Series(c).diff().lt(0)
    rekke = ned.groupby((~ned).cumsum()).cumsum().to_numpy()
    return pd.DataFrame({"i": i, "type": "PB", "stop_ref": np.nan, "ned_dager": rekke[i],
                         "d50": (c / d["SMA50"].to_numpy() - 1)[i], "d20": (c / d["SMA20"].to_numpy() - 1)[i]})


def det_rand(d: pd.DataFrame, ticker: str) -> pd.DataFrame | None:
    fase = zlib.crc32(ticker.encode()) % 15
    i = np.arange(260 + fase, len(d) - 1, 15)
    if len(i) == 0:
        return None
    return pd.DataFrame({"i": i, "type": "RAND", "stop_ref": np.nan})


# ---------------------------------------------------------------------------
# hendelser + utfall for én ticker
# ---------------------------------------------------------------------------
def _datafeil(c: np.ndarray, i: np.ndarray, for_: int = 60, etter: int = 250) -> np.ndarray:
    """Hendelser som må forkastes fordi kursserien er upålitelig rundt dem.

    Dagsbevegelser over +100 % eller under −67 % kan være datafeil, men store fall er ofte ekte (mislykkede
    studier, restruktureringer – kontrollert mot TradingView). Derfor skilles det på retning og tidspunkt:
      * en ekstremdag i vinduet FØR hendelsen forstyrrer indikatorene            -> hendelsen forkastes
      * et hopp OPP etter hendelsen regnes som mulig feil                         -> forkastes (ingen slike gevinster telles)
      * et fall etter hendelsen regnes som EKTE tap og beholdes, unntatt når det rettes opp av et hopp opp
        innen fem dager (da er det et feilpar i dataene)
    """
    r = np.ones(len(c))
    r[1:] = c[1:] / c[:-1]
    opp = np.flatnonzero(r > 2)
    ned = np.flatnonzero(r < 1 / 3)
    if len(opp) + len(ned) == 0:
        return np.zeros(len(i), bool)
    alle = np.sort(np.concatenate([opp, ned]))
    feil_etter = opp
    if len(ned) and len(opp):
        k = np.searchsorted(opp, ned, side="right")                     # første hopp opp etter hvert fall
        par = (k < len(opp)) & (opp[np.minimum(k, len(opp) - 1)] - ned <= 5)
        feil_etter = np.sort(np.concatenate([opp, ned[par]]))
    foer = np.searchsorted(alle, i, side="right") > np.searchsorted(alle, i - for_)
    etter_ = np.searchsorted(feil_etter, i + etter, side="right") > np.searchsorted(feil_etter, i, side="right")
    return foer | etter_


def ticker_hendelser(ticker: str, d: pd.DataFrame, marked: str) -> pd.DataFrame | None:
    if len(d) < 300:
        return None
    d = indikatorer(d)
    o, h, l, c = (d[k].to_numpy(np.float64) for k in ("Open", "High", "Low", "Close"))
    deler = []
    for det in (lambda: det_brk(d, 20, "BRK20"), lambda: det_brk(d, 40, "BRK40"), lambda: det_brk(d, 60, "BRK60"),
                lambda: det_brk(d, 252, "HH52"), lambda: det_vcp(d), lambda: det_expl(d), lambda: det_hhhl(d),
                lambda: det_dbot(d, 0.06, "DBOT6"), lambda: det_dbot(d, 0.08, "DBOT8"),
                lambda: det_dbot(d, 0.10, "DBOT10"), lambda: det_pb(d), lambda: det_rand(d, ticker)):
        e = det()
        if e is None:
            continue
        e = e[(e.i >= 260) & (e.i < len(d) - 1)]
        if len(e) == 0:
            continue
        i = e.i.to_numpy()
        e = e.assign(**_felles(d, i))
        e = e[(e.oms >= MIN_OMS[marked]) & (e.kurs >= MIN_KURS[marked]) & ~_datafeil(c, e.i.to_numpy())]
        if len(e):
            deler.append(e)
    if not deler:
        return None
    ev = pd.concat(deler, ignore_index=True)
    idx = d.index
    ut = []
    for typ, g in ev.groupby("type", sort=False):
        i = g.i.to_numpy(np.int64)
        sr = g.stop_ref.to_numpy(np.float64)
        g = g.copy()
        if typ == "PB":
            for inn_close, pre in ((True, "C_"), (False, "O_")):
                for navn, (slag, kol, *nd) in EXITS_PB.items():
                    arr = d[kol].to_numpy(np.float64) if slag != 1 else c
                    nd_ = nd[0] if nd else kol
                    pct, ui, ri, ap = _sim(o, h, l, c, arr, i, sr, 0.99, slag, int(nd_) if slag else 0, inn_close, MAKS_DAGER)
                    g[f"pct_{pre}{navn}"] = pct.astype(np.float32)
                    g[f"ui_{pre}{navn}"] = ui.astype(np.int32)
        else:
            for navn, (slag, kol) in EXITS.items():
                arr = d[kol].to_numpy(np.float64) if slag == 0 else c
                pct, ui, ri, ap = _sim(o, h, l, c, arr, i, sr, 0.07, slag, int(kol) if slag == 1 else 0, False, MAKS_DAGER)
                g[f"pct_{navn}"] = pct.astype(np.float32)
                g[f"ui_{navn}"] = ui.astype(np.int32)
            g["risiko"] = ri.astype(np.float32)
        g["inn_dato"] = idx[np.minimum(i + 1, len(idx) - 1)]
        g["inn"] = o[np.minimum(i + 1, len(o) - 1)]
        ut.append(g)
    ev = pd.concat(ut, ignore_index=True)
    ev.insert(0, "ticker", ticker)
    ev["dato"] = idx[ev.i.to_numpy()]
    for k in ev.columns:
        if ev[k].dtype == np.float64 and k not in ("inn", "stop_ref", "pivot"):
            ev[k] = ev[k].astype(np.float32)
    return ev


def _arbeid(marked: str, tickere: list[str]) -> pd.DataFrame | None:
    P = last_panel(marked)
    rs = pickle.load(open(f"{UT}/rs_{marked}.pkl", "rb"))
    deler = []
    for t in tickere:
        d = pd.DataFrame({k: P[k][t] for k in ("Open", "High", "Low", "Close", "Raa", "Volume")}).dropna(subset=["Close"]).astype("float64")
        if len(d) < 300:
            continue
        d["RS"] = rs[t].reindex(d.index).to_numpy()
        e = ticker_hendelser(t, d, marked)
        if e is not None:
            deler.append(e)
    return pd.concat(deler, ignore_index=True) if deler else None


def bygg(marked: str, n_jobber: int = 4) -> pd.DataFrame:
    """Bygger alle hendelser for et marked og lagrer /tmp/forskning/ev_<marked>.pkl + regime-serier."""
    from joblib import Parallel, delayed
    P = last_panel(marked)
    P = {k: v.drop(columns=[t for t in DROPP.get(marked, ()) if t in v.columns]) for k, v in P.items()}
    C = P["Close"].astype("float64")
    score = 0.0
    for p, w in zip((63, 126, 189, 252), (0.4, 0.2, 0.2, 0.2)):
        score = score + w * (C / C.shift(p) - 1)
    rs = (score.rank(axis=1, pct=True) * 98 + 1).where(score.notna()).astype("float32")
    pickle.dump(rs, open(f"{UT}/rs_{marked}.pkl", "wb"), protocol=4)
    # regime: bredde og likevektet indeks blant likvide aksjer
    oms = (P["Raa"].astype("float64") * P["Volume"].astype("float64")).rolling(20, min_periods=10).median()
    lik = oms >= MIN_OMS[marked]
    s200 = C.rolling(200).mean()
    s50 = C.rolling(50).mean()
    r = C.pct_change(fill_method=None).clip(-0.5, 1.0).where(lik.shift(1, fill_value=False))
    ew = (1 + r.mean(axis=1).fillna(0)).cumprod()
    reg = pd.DataFrame({
        "bredde200": ((C > s200) & lik).sum(axis=1) / (s200.notna() & lik).sum(axis=1),
        "bredde50": ((C > s50) & lik).sum(axis=1) / (s50.notna() & lik).sum(axis=1),
        "ew": ew, "ew_sma200": ew.rolling(200).mean(), "ew_sma50": ew.rolling(50).mean(),
        "n_likvide": lik.sum(axis=1),
    })
    pickle.dump(reg, open(f"{UT}/reg_{marked}.pkl", "wb"), protocol=4)
    tk = [t for t in C.columns if t not in DROPP.get(marked, ())]
    biter = [tk[k::n_jobber * 4] for k in range(n_jobber * 4)]
    del P, C, score, oms, s200, s50, r
    deler = Parallel(n_jobs=n_jobber)(delayed(_arbeid)(marked, b) for b in biter)
    ev = pd.concat([x for x in deler if x is not None], ignore_index=True)
    ev["marked"] = marked
    ev.to_pickle(f"{UT}/ev_{marked}.pkl")
    return ev


if __name__ == "__main__":
    import sys, time
    for m in sys.argv[1:]:
        t0 = time.time()
        ev = bygg(m)
        print(f"{m}: {len(ev):,} hendelser på {time.time() - t0:.0f} s", ev.type.value_counts().to_dict(), flush=True)
