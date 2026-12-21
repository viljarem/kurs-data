"""modell.py – regelfamilier, standardoppsett, walk-forward og robusthetstester for kontomodellen.

To bein på én konto (Oslo Børs):
  M  tilbakefall i sterke aksjer, kjøpt med limitordre under dagens sluttkurs, solgt etter få dager
  T  trendhandel: brudd i ledende aksjer, holdes så lenge trenden varer

    python -m backtest.forskning.modell familie      # alle regelkombinasjoner hver for seg
    python -m backtest.forskning.modell wf           # walk-forward: regler velges kun på fortiden
    python -m backtest.forskning.modell robust       # følsomhet for kostnader, bortfall av handler m.m.
"""
from __future__ import annotations

import itertools
import pickle
import sys

import numpy as np
import pandas as pd

from backtest.forskning import konto
from backtest.forskning.kjerne import DROPP

UT = "/tmp/forskning"

# ---------------------------------------------------------------------------
# Regelfamilier
# ---------------------------------------------------------------------------
M_OPPSETT = {
    "bred": lambda k: (k.rsi2 < 10) | (k.r3 <= -0.06),   # RSI(2) under 10 eller fall på minst 6 % på tre dager
    "rsi5": lambda k: k.rsi2 < 5,
    "r3": lambda k: k.r3 <= -0.06,
}
M_INN = {"L05": 0.5, "L10": 1.0, "L15": 1.5}             # limit = sluttkurs − k × ATR20
M_UT = ("XL5", "X5o")                                    # salgslimit på SMA5 / salg på åpning etter close over SMA5
M_PRIO = ("rs", "r3")                                    # sterkeste aksje først / dypeste fall først
T_TYPER = {"BRK40": ["BRK40"], "HH52": ["HH52"], "ALLE": ["BRK40", "VCP", "HHHL"]}
T_UT = ("SMA100", "SMA150", "SMA200")
T_RS = (60, 70, 80)

M_FAMILIE = list(itertools.product(M_OPPSETT, M_INN, M_UT, M_PRIO))
T_FAMILIE = list(itertools.product(T_TYPER, T_UT, T_RS))
# Kjernen: de tre strukturelle valgene som ga minst nedtur i hver eneste krise (2011, 2015, 2018, 2020, 2022):
# limit minst 1 ATR under sluttkurs, salg på første sprett (limit på SMA5) og sterkeste aksje først.
M_KJERNE = [f for f in M_FAMILIE if f[1:] == ("L10", "XL5", "rs")]
M_STD = ("bred", "L10", "XL5", "rs")
T_STD = ("BRK40", "SMA150", 70)
T_FILTER = "ix50"    # nye trendkjøp bare når OBX ligger over sitt 50-dagers snitt

# Størrelser: fire tilbakefallsposter à 20 % (80 % av kontoen står klar i kontanter til limitordrene) og
# fire trendposter à 5 %. Små trendposter fordi enkeltaksjer kan falle 70–90 % over natten, rett forbi stoppen.
# Ingen post større enn 3 % av aksjens daglige omsetning – ellers blir testen urealistisk når kontoen vokser.
OMS_TAK = 0.03
STR = dict(m_maks_pos=4, m_andel=0.20, m_maks_eksp=0.80, reserve=0.80,
           t_maks_pos=4, t_maks_vekt=0.05, t_maks_eksp=0.20, t_risiko=0.0075, t_min_pos=4_000.0, maks_andel_oms=OMS_TAK)
# Andre fordelinger som er testet (se LESMEG): mer trend gir høyere avkastning og større nedturer.
FORDELING = {
    "80/20 (standard)": STR,
    "60/40, T 4×10 %": dict(m_maks_pos=4, m_andel=0.15, m_maks_eksp=0.60, reserve=0.60, t_maks_pos=4, t_maks_vekt=0.10, t_maks_eksp=0.40, t_risiko=0.0075, maks_andel_oms=OMS_TAK),
    "60/40, T 8×5 %": dict(m_maks_pos=3, m_andel=0.20, m_maks_eksp=0.60, reserve=0.60, t_maks_pos=8, t_maks_vekt=0.05, t_maks_eksp=0.40, t_risiko=0.0075, t_min_pos=4_000.0, maks_andel_oms=OMS_TAK),
    "75/25, M 3×25 %": dict(m_maks_pos=3, m_andel=0.25, m_maks_eksp=0.75, reserve=0.75, t_maks_pos=5, t_maks_vekt=0.05, t_maks_eksp=0.25, t_risiko=0.0075, t_min_pos=4_000.0, maks_andel_oms=OMS_TAK),
    "bare tilbakefall 4×25 %": dict(m_maks_pos=4, m_andel=0.25, m_maks_eksp=1.0, reserve=1.0, t_maks_pos=0, maks_andel_oms=OMS_TAK),
    "bare trend 8×12,5 %": dict(m_maks_pos=0, reserve=0.0, t_maks_pos=8, t_maks_vekt=0.125, t_maks_eksp=1.0, t_risiko=0.01, maks_andel_oms=OMS_TAK),
}
ATR_MAKS = 0.10      # holder de aller villeste aksjene utenfor
TAK = 3.0            # en enkelt trendhandel teller maks +300 %
# Åpner aksjen under kjøpslimiten, fylles ordren i åpningsauksjonen. Kjøpskursen regnes da som åpningskurs pluss
# samme kursglidning som for markedsordre (aldri over limiten) – vår egen ordre kan flytte en tynn auksjon.
AAPNING = "glidning"
FORSIKTIGE_UT = ("XL5i", "XL5n", "X5oi", "XL5im3", "XL5im5")   # avkastningen er regnet fra limiten


class Data:
    def __init__(self, marked: str = "oslo", indeks: str = "OBX.OL"):
        self.K = konto.Kontekst([marked])
        ikke = DROPP.get(marked, ())                     # bl.a. hovedindeksen, som ligger i kursfilen men ikke kan handles
        self.ev = pd.read_pickle(f"{UT}/ev_{marked}.pkl")
        self.ev = self.ev[~self.ev.ticker.isin(ikke)].reset_index(drop=True)
        self.kort = pd.read_pickle(f"{UT}/kort_{marked}.pkl")
        self.kort = self.kort[~self.kort.ticker.isin(ikke)].reset_index(drop=True)
        self._m, self._t = {}, {}
        # markedstilstand per dag (kjent etter børsslutt): indeksen mot glidende snitt, og bredde blant likvide aksjer
        ix = pickle.load(open(f"{UT}/indekser.pkl", "rb"))[indeks]
        ix = (ix["Close"] if isinstance(ix, pd.DataFrame) else ix).reindex(self.K.datoer).ffill()
        reg = pd.read_pickle(f"{UT}/reg_{marked}.pkl").reindex(self.K.datoer).ffill()
        self.tilstand = pd.DataFrame({
            "ix50": ix / ix.rolling(50).mean() - 1, "ix100": ix / ix.rolling(100).mean() - 1, "ix200": ix / ix.rolling(200).mean() - 1,
            "b50": reg.bredde50 - 0.5, "b200": reg.bredde200 - 0.5, "ew50": reg.ew / reg.ew_sma50 - 1, "ew200": reg.ew / reg.ew_sma200 - 1,
            "ix5": ix.pct_change(5), "ew5": reg.ew.pct_change(5),
        }, index=self.K.datoer)

    def marked_ok(self, E: pd.DataFrame, navn: str, nokkel: str = "d_inn", grense: float = 0.0) -> pd.DataFrame:
        """Beholder hendelser der markedstilstanden kvelden før (signaldagen) ikke er under grensen."""
        s = self.tilstand[navn].to_numpy()[np.maximum(E[nokkel].to_numpy() - 1, 0)]
        return E[~(s < grense)].reset_index(drop=True)

    def M(self, oppsett, inn, ut, prio, min_oms=None, aapning=AAPNING) -> pd.DataFrame:
        if ut in FORSIKTIGE_UT:
            aapning = "limit"
        n = (oppsett, inn, ut, prio, min_oms, aapning)
        if n not in self._m:
            k = self.kort
            g = k[M_OPPSETT[oppsett](k) & (k.d200 > 0) & (k.atr_pct <= ATR_MAKS)]
            if min_oms:
                g = g[g.oms >= min_oms]
            self._m[n] = konto.mr_hendelser(self.K, g, inn, ut, M_INN[inn], prio=prio, stigende=(prio == "r3"), aapning=aapning)
        return self._m[n]

    def T(self, typer, ut, rs, tak=TAK, min_oms=None, filter=None) -> pd.DataFrame:
        n = (typer, ut, rs, tak, min_oms, filter)
        if n not in self._t:
            e = self.ev
            g = e[e.type.isin(T_TYPER[typer]) & (e.tt >= 6) & (e.rs >= rs) & (e.atr_pct <= ATR_MAKS)]
            if min_oms:
                g = g[g.oms >= min_oms]
            E = konto.trend_hendelser(self.K, g, ut, tak=tak)
            self._t[n] = self.marked_ok(E, filter) if filter else E
        return self._t[n]


def tynn(E: pd.DataFrame, andel: float, rng) -> pd.DataFrame:
    """Fjerner en tilfeldig andel av hendelsene (handler vi av en eller annen grunn ikke får med oss)."""
    return E[rng.random(len(E)) >= andel].reset_index(drop=True)


def tall(r: dict, fra=None, til=None) -> dict:
    eq = r["eq"].loc[fra:til]
    n = konto.nokkeltall(eq)
    H = r["handler"]
    aar = (eq.index[-1] - eq.index[0]).days / 365.25
    ut = {"CAGR": n["CAGR"] * 100, "MaxDD": n["MaxDD"] * 100, "Sharpe": n["Sharpe"], "pos_aar": n["pos_aar"] * 100,
          "verste_aar": n["verste_aar"] * 100, "pos_mnd": n["pos_mnd"] * 100}
    if len(H):
        H = H[(H.ut_dato >= eq.index[0]) & (H.ut_dato <= eq.index[-1])]
        for b in ("M", "T"):
            h = H[H.bein == b]
            if len(h):
                ut[f"{b}_handler"] = len(h) / aar
                ut[f"{b}_treff"] = (h.pnl > 0).mean() * 100
                ut[f"{b}_snitt"] = h.pct.mean() * 100
    return ut


SCORE = {
    # årlig avkastning minus halve største nedtur
    "avk-dd": lambda cagr, dd, sh: cagr + 0.5 * dd,
    # avkastning delt på største nedtur
    "mar": lambda cagr, dd, sh: cagr / max(-dd, 0.02),
    "sharpe": lambda cagr, dd, sh: sh,
}


def fast_tall(r: dict, kapital: float = 100_000.0, fra=None, til=None) -> dict:
    """Nøkkeltall for kjøringer med fast kontostørrelse (fast=True): resultat per år i prosent av startkapitalen."""
    eq = r["eq"].loc[fra:til]
    pnl = eq.groupby(eq.index.year).last().diff()
    pnl.iloc[0] = eq.groupby(eq.index.year).last().iloc[0] - eq.iloc[0]
    aar = pnl / kapital * 100
    mnd = eq.resample("ME").last().diff().dropna() / kapital * 100
    r12 = eq.resample("ME").last().diff(12).dropna() / kapital * 100
    return {"snitt_aar": aar.mean(), "median_aar": aar.median(), "verste_aar": aar.min(), "beste_aar": aar.max(),
            "pos_aar": (aar > 0).mean() * 100, "nedtur": (eq - eq.cummax()).min() / kapital * 100,
            "pos_mnd": (mnd > 0).mean() * 100, "pos_12mnd": (r12 > 0).mean() * 100, "verste_12mnd": r12.min(), "aar": aar}


def score(eq: pd.Series, maal: str = "avk-dd") -> float:
    """Mål brukt til å velge regler på fortiden."""
    if len(eq) < 250:
        return -9.0
    aar = (eq.index[-1] - eq.index[0]).days / 365.25
    cagr = (eq.iloc[-1] / eq.iloc[0]) ** (1 / aar) - 1
    dd = (eq / eq.cummax() - 1).min()
    r = eq.pct_change().dropna()
    sh = r.mean() / r.std() * np.sqrt(252) if r.std() > 0 else 0.0
    return SCORE[maal](cagr, dd, sh)


# ---------------------------------------------------------------------------
# 1) Hele familien, hvert bein for seg (kurvene brukes til regelvalg i walk-forward)
# ---------------------------------------------------------------------------
def familie(D: Data, fra="2005-01-01", t_filter=None) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    kurver = {}
    rm = []
    for f in M_FAMILIE:
        r = konto.kjor(D.K, M=D.M(*f), fra=fra, **STR)
        kurver[("M",) + f] = r["eq"]
        rm.append({"oppsett": f[0], "inn": f[1], "ut": f[2], "prio": f[3], **tall(r)})
    rt = []
    for f in T_FAMILIE:
        r = konto.kjor(D.K, T=D.T(*f, filter=t_filter), fra=fra, **STR)
        kurver[("T",) + f] = r["eq"]
        rt.append({"typer": f[0], "ut": f[1], "rs": f[2], **tall(r)})
    return pd.DataFrame(rm), pd.DataFrame(rt), kurver


# ---------------------------------------------------------------------------
# 2) Walk-forward: for hvert år velges reglene som gjorde det best i årene før
# ---------------------------------------------------------------------------
def velg(kurver: dict, bein: str, aar: int, vindu: int | None, maal: str = "avk-dd", blant=None) -> tuple:
    best, bs = None, -9e9
    for n, eq in kurver.items():
        if n[0] != bein or (blant is not None and n[1:] not in blant):
            continue
        fra = f"{aar - vindu}-01-01" if vindu else None
        s = score(eq.loc[fra:f"{aar - 1}-12-31"], maal)
        if s > bs:
            best, bs = n[1:], s
    return best


def wf_plan(kurver: dict, forste: int = 2010, siste: int = 2026, vindu: int | None = None, maal: str = "avk-dd",
            m_blant=None, t_blant=None) -> pd.DataFrame:
    return pd.DataFrame([{"aar": a, "M": velg(kurver, "M", a, vindu, maal, m_blant), "T": velg(kurver, "T", a, vindu, maal, t_blant)}
                         for a in range(forste, siste + 1)]).set_index("aar")


def sett_sammen(D: Data, plan: pd.DataFrame, bein: str, t_filter=None) -> pd.DataFrame:
    """Hendelser for hele perioden der hvert års nye handler følger reglene som var valgt for det året."""
    deler = []
    nokkel = "d_ordre" if bein == "M" else "d_inn"
    for a, f in plan[bein].items():
        E = D.M(*f) if bein == "M" else D.T(*f, filter=t_filter)
        lo, hi = D.K.dag(f"{a}-01-01"), D.K.dag(f"{a + 1}-01-01")
        deler.append(E[(E[nokkel] >= lo) & (E[nokkel] < hi)])
    E = pd.concat(deler, ignore_index=True)
    return E.sort_values([nokkel, "prio"], ascending=[True, bein == "M"], kind="stable").reset_index(drop=True)


def wf(D: Data, kurver: dict, forste: int = 2010, vindu: int | None = None, maal: str = "avk-dd", m_blant=None, t_blant=None,
       t_filter=None, **kw) -> tuple[dict, pd.DataFrame]:
    plan = wf_plan(kurver, forste=forste, vindu=vindu, maal=maal, m_blant=m_blant, t_blant=t_blant)
    r = konto.kjor(D.K, M=sett_sammen(D, plan, "M"), T=sett_sammen(D, plan, "T", t_filter), fra=f"{forste}-01-01", **{**STR, **kw})
    return r, plan


# ---------------------------------------------------------------------------
# 3) Rutenett: alle kombinasjoner av regler på én konto
# ---------------------------------------------------------------------------
def rutenett(D: Data, m_fam=None, t_fam=None, t_filter=T_FILTER, **kw) -> pd.DataFrame:
    rader = []
    for fm in (m_fam or M_FAMILIE):
        for ft in (t_fam or T_FAMILIE):
            r = konto.kjor(D.K, M=D.M(*fm), T=D.T(*ft, filter=t_filter), **{**STR, **kw})
            a, h1, h2 = tall(r), tall(r, til="2015-12-31"), tall(r, fra="2016-01-01")
            rader.append({"M": "/".join(fm), "T": "/".join(map(str, ft)),
                          **{k: a[k] for k in ("CAGR", "MaxDD", "Sharpe", "pos_aar", "verste_aar")},
                          "CAGR_2005_15": h1["CAGR"], "CAGR_2016_26": h2["CAGR"]})
    return pd.DataFrame(rader)


def oppsummer(G: pd.DataFrame) -> dict:
    return {"antall": len(G), "CAGR median": G.CAGR.median(), "CAGR lavest": G.CAGR.min(), "CAGR høyest": G.CAGR.max(),
            "nedtur median": G.MaxDD.median(), "nedtur verst": G.MaxDD.min(), "positive år median": G.pos_aar.median(),
            "verste år median": G.verste_aar.median(), "verste år lavest": G.verste_aar.min(),
            "andel nedtur ≤ 20 %": (G.MaxDD >= -20).mean() * 100,
            "andel pluss i begge halvdeler": ((G.CAGR_2005_15 > 0) & (G.CAGR_2016_26 > 0)).mean() * 100}


# ---------------------------------------------------------------------------
# 4) Robusthet for standardmodellen
# ---------------------------------------------------------------------------
def uten_beste(E: pd.DataFrame, H: pd.DataFrame, bein: str, andel: float, K) -> pd.DataFrame:
    """Tar ut hendelsene bak de beste handlene (andel av antall handler) i et bein."""
    h = H[H.bein == bein]
    n = max(1, int(round(len(h) * andel)))
    topp = h.nlargest(n, "pnl")
    nokkel = "d_ordre" if bein == "M" else "d_inn"
    ut = set(zip(topp.ticker, topp.d_inn))
    behold = [(t, d) not in ut for t, d in zip(E.ticker, E[nokkel])]
    return E[behold].reset_index(drop=True)


def robust(D: Data, fm=M_STD, ft=T_STD, n_mc: int = 300, seed: int = 7) -> pd.DataFrame:
    K = D.K
    M, T = D.M(*fm), D.T(*ft, filter=T_FILTER)
    rader = []

    def legg(navn, r, fra=None, til=None):
        a = tall(r, fra, til)
        rader.append({"test": navn, **{k: a.get(k, np.nan) for k in ("CAGR", "MaxDD", "Sharpe", "pos_aar", "verste_aar", "M_handler", "M_treff", "M_snitt", "T_handler", "T_treff", "T_snitt")},
                      "slutt": r["eq"].loc[fra:til].iloc[-1] / r["eq"].loc[fra:til].iloc[0] * 100_000})
        return r

    basis = legg("standard 2005–2026", konto.kjor(K, M=M, T=T, **STR))
    legg("  første halvdel 2005–2015", basis, til="2015-12-31")
    legg("  andre halvdel 2016–2026", basis, fra="2016-01-01")
    for start in (2008, 2011, 2014, 2017, 2020, 2022):
        legg(f"  start {start}", konto.kjor(K, M=M, T=T, fra=f"{start}-01-01", **STR))
    # kostnader
    legg("dobbel kursglidning", konto.kjor(K, M=M, T=T, slip_faktor=2.0, **STR))
    legg("tredobbel kursglidning", konto.kjor(K, M=M, T=T, slip_faktor=3.0, **STR))
    dyr = {m: {**v, "minst": 49.0} for m, v in konto.KOST.items()}
    legg("minstekurtasje 49 kr", konto.kjor(K, M=M, T=T, kost=dyr, **STR))
    dyr2 = {m: {**v, "pst": 0.0030, "minst": 49.0} for m, v in konto.KOST.items()}
    legg("kurtasje 0,30 % / min 49 kr", konto.kjor(K, M=M, T=T, kost=dyr2, **STR))
    # fylling av limitordre: kursen må gå et stykke gjennom limiten (kjøp og salg)
    for navn, ut in (("limit må brytes med 0,3 %", "XL5m3"), ("limit må brytes med 0,5 %", "XL5m5"), ("limit må brytes med 1,0 %", "XL5m10")):
        legg(navn, konto.kjor(K, M=D.M(fm[0], fm[1], ut, fm[3]), T=T, **STR))
    # kursforbedring i auksjonene: åpner aksjen under kjøpslimiten (over salgslimiten), handles det i testen på åpningskursen
    legg("åpningskjøp på åpningskurs uten kursglidning", konto.kjor(K, M=D.M(*fm, aapning="kurs"), T=T, **STR))
    legg("kjøp aldri bedre enn limiten", konto.kjor(K, M=D.M(fm[0], fm[1], "XL5i", fm[3]), T=T, **STR))
    legg("  ... og limit må brytes med 0,3 %", konto.kjor(K, M=D.M(fm[0], fm[1], "XL5im3", fm[3]), T=T, **STR))
    legg("  ... og limit må brytes med 0,5 %", konto.kjor(K, M=D.M(fm[0], fm[1], "XL5im5", fm[3]), T=T, **STR))
    legg("verken kjøp eller salg bedre enn limiten", konto.kjor(K, M=D.M(fm[0], fm[1], "XL5n", fm[3]), T=T, **STR))
    legg("tilbakefall: maks 5 dager", konto.kjor(K, M=D.M(fm[0], fm[1], "XL5k", fm[3]), T=T, **STR))
    # likviditet
    for g in (3e6, 5e6, 1e7):
        legg(f"bare aksjer med omsetning ≥ {g / 1e6:.0f} mill/dag", konto.kjor(K, M=D.M(*fm, min_oms=g), T=D.T(*ft, filter=T_FILTER, min_oms=g), **STR))
    # uten de beste handlene
    for andel in (0.01, 0.05):
        M2 = uten_beste(M, basis["handler"], "M", andel, K)
        T2 = uten_beste(T, basis["handler"], "T", andel, K)
        legg(f"uten de {andel * 100:.0f} % beste handlene", konto.kjor(K, M=M2, T=T2, **STR))
    legg("uten tak på +300 % per handel", konto.kjor(K, M=M, T=D.T(*ft, filter=T_FILTER, tak=None), **STR))
    # hvert bein for seg og startkapital
    legg("bare tilbakefallsbeinet", konto.kjor(K, M=M, **STR))
    legg("bare trendbeinet", konto.kjor(K, T=T, **STR))
    legg("uten omsetningstak på postene", konto.kjor(K, M=M, T=T, **{**STR, "maks_andel_oms": None}))
    # Monte Carlo: en tilfeldig firedel av signalene faller bort
    rng = np.random.default_rng(seed)
    mc = []
    for _ in range(n_mc):
        r = konto.kjor(K, M=tynn(M, 0.25, rng), T=tynn(T, 0.25, rng), **STR)
        a = tall(r)
        mc.append((a["CAGR"], a["MaxDD"], a["pos_aar"], a["verste_aar"]))
    mc = pd.DataFrame(mc, columns=["CAGR", "MaxDD", "pos_aar", "verste_aar"])
    for navn, q in (("  dårligste 5 %", 0.05), ("  median", 0.5), ("  beste 5 %", 0.95)):
        rader.append({"test": f"Monte Carlo ({n_mc} kjøringer, 25 % av signalene borte){navn}", "CAGR": mc.CAGR.quantile(q), "MaxDD": mc.MaxDD.quantile(q),
                      "pos_aar": mc.pos_aar.quantile(q), "verste_aar": mc.verste_aar.quantile(q)})
    rader.append({"test": "  Monte Carlo: andel kjøringer med pluss / med nedtur ≤ 20 %", "CAGR": (mc.CAGR > 0).mean() * 100, "MaxDD": (mc.MaxDD >= -20).mean() * 100})
    return pd.DataFrame(rader), basis


def skala(D: Data, fm=M_STD, ft=T_STD) -> pd.DataFrame:
    """Fast kontostørrelse (ingen rentes rente): hva tjener en konto på X kroner per år?"""
    M, T = D.M(*fm), D.T(*ft, filter=T_FILTER)
    rader = []
    for kap in (50_000, 100_000, 200_000, 500_000, 1_000_000):
        r = konto.kjor(D.K, M=M, T=T, kapital=float(kap), fast=True, **STR)
        f = fast_tall(r, kap)
        rader.append({"konto": kap, **{k: v for k, v in f.items() if k != "aar"}})
    return pd.DataFrame(rader)


def perioder(eq: pd.Series) -> dict:
    """Rullerende 12-, 36- og 60-månedersperioder på månedsslutt."""
    m = eq.resample("ME").last()
    ut = {}
    for n in (12, 36, 60):
        r = m.pct_change(n).dropna()
        ut[f"{n} mnd: andel pluss"] = (r > 0).mean() * 100
        ut[f"{n} mnd: dårligste"] = r.min() * 100
        ut[f"{n} mnd: median"] = r.median() * 100
    return ut


RES = "backtest/forskning/resultater"

if __name__ == "__main__":
    import os
    pd.set_option("display.width", 250)
    os.makedirs(RES, exist_ok=True)
    hva = sys.argv[1] if len(sys.argv) > 1 else "familie"
    D = Data("oslo")
    if hva == "familie":
        for navn, filt in (("", None), ("_filter", T_FILTER)):
            rm, rt, kurver = familie(D, t_filter=filt)
            pickle.dump((rm, rt, kurver), open(f"{UT}/familie_oslo{navn}.pkl", "wb"))
            rt.round(2).to_csv(f"{RES}/trendbein_alene{navn}.csv", index=False)
        rm.round(2).to_csv(f"{RES}/tilbakefallsbein_alene.csv", index=False)
        print(rm.round(1).to_string(index=False))
        print(rt.round(1).to_string(index=False))
    elif hva == "rutenett":
        ut = []
        G = rutenett(D)
        G.round(2).to_csv(f"{RES}/rutenett_alle_972.csv", index=False)
        ut.append({"utvalg": "alle 972 regelkombinasjoner", **oppsummer(G)})
        kj = G[G.M.isin(["/".join(f) for f in M_KJERNE])]
        ut.append({"utvalg": "kjernen (81 kombinasjoner)", **oppsummer(kj)})
        G0 = rutenett(D, m_fam=M_KJERNE, t_filter=None)
        ut.append({"utvalg": "kjernen uten markedsfilter", **oppsummer(G0)})
        for navn, kw in list(FORDELING.items())[1:]:
            if kw.get("m_maks_pos", 1) == 0:
                g = rutenett(D, m_fam=[M_STD], **kw)
            elif kw.get("t_maks_pos", 1) == 0:
                g = rutenett(D, m_fam=M_KJERNE, t_fam=[T_STD], **kw)
            else:
                g = rutenett(D, m_fam=M_KJERNE, **kw)
            ut.append({"utvalg": f"kjernen, fordeling {navn}", **oppsummer(g)})
        O = pd.DataFrame(ut)
        O.round(1).to_csv(f"{RES}/rutenett_oppsummert.csv", index=False)
        print(O.round(1).T.to_string())
    elif hva == "wf":
        rader = []
        rm, rt, kurver = pickle.load(open(f"{UT}/familie_oslo_filter.pkl", "rb"))
        for fam, m_blant in (("kjernen (3 × 27)", M_KJERNE), ("hele familien (36 × 27)", None)):
            for maal in SCORE:
                for vnavn, vindu in (("alle år før", None), ("siste 5 år", 5)):
                    r, plan = wf(D, kurver, forste=2010, vindu=vindu, maal=maal, m_blant=m_blant, t_filter=T_FILTER)
                    rf, _ = wf(D, kurver, forste=2010, vindu=vindu, maal=maal, m_blant=m_blant, t_filter=T_FILTER, fast=True)
                    f = fast_tall(rf)
                    rader.append({"regler velges blant": fam, "mål": maal, "vindu": vnavn, **tall(r), **perioder(r["eq"]),
                                  "fast: snitt per år": f["snitt_aar"], "fast: verste år": f["verste_aar"], "fast: andel plussår": f["pos_aar"], "fast: nedtur": f["nedtur"]})
                    if m_blant and maal == "avk-dd" and vindu is None:
                        pickle.dump((r, plan), open(f"{UT}/wf_oslo.pkl", "wb"))
                        plan.to_csv(f"{RES}/wf_regelvalg.csv")
                        pd.DataFrame({"rentes_rente_pst": (konto.nokkeltall(r["eq"])["aar"] * 100).round(1), "fast_100k_pst": f["aar"].round(1)}).to_csv(f"{RES}/wf_aar.csv")
                        r["handler"].drop(columns=["d_inn", "d_ut"]).round(4).to_csv(f"{RES}/wf_handler.csv", index=False)
        r = konto.kjor(D.K, M=D.M(*M_STD), T=D.T(*T_STD, filter=T_FILTER), fra="2010-01-01", **STR)
        f = fast_tall(konto.kjor(D.K, M=D.M(*M_STD), T=D.T(*T_STD, filter=T_FILTER), fra="2010-01-01", fast=True, **STR))
        rader.append({"regler velges blant": "fast standard", "mål": "-", "vindu": "-", **tall(r), **perioder(r["eq"]),
                      "fast: snitt per år": f["snitt_aar"], "fast: verste år": f["verste_aar"], "fast: andel plussår": f["pos_aar"], "fast: nedtur": f["nedtur"]})
        R = pd.DataFrame(rader)
        R.round(2).to_csv(f"{RES}/walkforward.csv", index=False)
        print(R.drop(columns=["pos_mnd", "M_handler", "M_treff", "M_snitt", "T_handler", "T_treff", "T_snitt", "36 mnd: median", "60 mnd: median", "12 mnd: median"]).round(1).to_string(index=False))
    elif hva == "robust":
        R, basis = robust(D)
        R.round(2).to_csv(f"{RES}/robusthet.csv", index=False)
        print(R.round(1).to_string(index=False))
        S = skala(D)
        S.round(2).to_csv(f"{RES}/fast_konto.csv", index=False)
        print(S.round(1).to_string(index=False))
        rf = konto.kjor(D.K, M=D.M(*M_STD), T=D.T(*T_STD, filter=T_FILTER), fast=True, **STR)
        # strengeste fyllingstest: kjøp aldri bedre enn limiten, og limiten må brytes med 0,3 % (kjøp og salg)
        rs_ = konto.kjor(D.K, M=D.M(M_STD[0], M_STD[1], "XL5im3", M_STD[3]), T=D.T(*T_STD, filter=T_FILTER), fast=True, **STR)
        fs = fast_tall(rs_)
        print("streng fyllingstest, fast konto:", {k: round(v, 1) for k, v in fs.items() if k != "aar"})
        aar = pd.DataFrame({"rentes_rente_pst": (konto.nokkeltall(basis["eq"])["aar"] * 100).round(1), "fast_100k_pst": fast_tall(rf)["aar"].round(1),
                            "streng_fyll_fast_100k_pst": fs["aar"].round(1)})
        aar.to_csv(f"{RES}/standard_aar.csv")
        pd.DataFrame({"rentes_rente": basis["eq"].round(0), "fast_100k": rf["eq"].round(0)}).to_csv(f"{RES}/standard_kurve.csv")
        basis["handler"].drop(columns=["d_inn", "d_ut"]).round(4).to_csv(f"{RES}/standard_handler.csv", index=False)
        print(aar.T.to_string())
        print({k: round(v, 1) for k, v in perioder(basis["eq"]).items()})
