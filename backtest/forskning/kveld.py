"""kveld.py – kveldsrutinen: lager morgendagens ordreliste etter modellens regler (Oslo Børs).

    python -m backtest.forskning.kveld --hent                      # last ned ferske kurser først (et par minutter)
    python -m backtest.forskning.kveld --konto 100000 --posisjoner backtest/forskning/posisjoner.csv --lagre
    python -m backtest.forskning.kveld --etterkontroll             # neste kveld: hvilke av gårsdagens ordre ble fylt i modellen?

Kjøres etter børsslutt. Skriver ut:
  1. markedstilstand (er nye trendkjøp tillatt?)
  2. salgsordre for åpne poster
  3. nye limitordre for tilbakefallsbeinet og nye kjøp for trendbeinet

posisjoner.csv (du fører den selv inntil Nordnet-koblingen er på plass):
    bein,ticker,antall,kjopskurs,kjopsdato,stopp
    M,AKSO.OL,450,43.76,2026-12-17,
    T,KOG.OL,4,1210.0,2026-11-03,1125.3

Reglene er de samme som i backtest/forskning/modell.py (M_STD, T_STD, STR). Ingen ordre sendes herfra.

Kurstrinn: kjøpslimiter rundes OPP og salgslimiter NED til fire sifre. Da er ordren sikkert fylt hver gang testen
regner den som fylt (kursen har handlet gjennom vår kurs). Avviser Nordnet kursen, juster til nærmeste gyldige
kurstrinn i samme retning.
"""
from __future__ import annotations

import argparse
import math
import os
import pickle

import numpy as np
import pandas as pd

from backtest.forskning import modell
from backtest.forskning.kjerne import DROPP, MIN_KURS, MIN_OMS, UT, indikatorer, last_panel

MARKED = "oslo"


ORDREMAPPE = "backtest/forskning/ordre"


def _ned(x: float, siffer: int = 4) -> float:
    """Runder ned til et gitt antall gjeldende sifre (salgslimit)."""
    if not (x > 0):
        return x
    f = 10 ** (siffer - 1 - math.floor(math.log10(x)))
    return math.floor(x * f) / f


def _opp(x: float, siffer: int = 4) -> float:
    """Runder opp til et gitt antall gjeldende sifre (kjøpslimit)."""
    if not (x > 0):
        return x
    f = 10 ** (siffer - 1 - math.floor(math.log10(x)))
    return math.ceil(x * f) / f


def tilstand(P: dict) -> tuple[pd.DataFrame, pd.Timestamp]:
    """Én rad per aksje med alt reglene trenger, regnet på siste handelsdag i panelet."""
    P = {k: v.drop(columns=[t for t in DROPP.get(MARKED, ()) if t in v.columns]) for k, v in P.items()}
    C = P["Close"].astype("float64")
    siste = C.index[-1]
    score = 0.0
    for p, w in zip((63, 126, 189, 252), (0.4, 0.2, 0.2, 0.2)):
        score = score + w * (C / C.shift(p) - 1)
    rs = (score.rank(axis=1, pct=True) * 98 + 1).where(score.notna())
    rader = []
    for t in C.columns:
        d = pd.DataFrame({k: P[k][t] for k in ("Open", "High", "Low", "Close", "Raa", "Volume")}).dropna(subset=["Close"]).astype("float64")
        if len(d) < 260 or d.index[-1] != siste:
            continue
        d["RS"] = rs[t].reindex(d.index).to_numpy()
        d = indikatorer(d)
        c = d["Close"].to_numpy()
        i = len(d) - 1
        q = c[1:] / c[:-1]
        mot = d["High"].rolling(40).max().shift(1).to_numpy()
        bunn = d["Low"].rolling(40).min().shift(1).to_numpy()
        rader.append({
            "ticker": t, "close": c[i], "rsi2": d["RSI2"].iloc[i], "r3": c[i] / c[i - 3] - 1,
            "sma5": d["SMA5"].iloc[i], "sma150": d["SMA150"].iloc[i], "sma200": d["SMA200"].iloc[i],
            "atr": d["ATR20"].iloc[i], "atr_pct": d["ATR20"].iloc[i] / c[i], "oms": d["Oms20"].iloc[i], "kurs": d["Raa"].iloc[i],
            "tt": d["TT"].iloc[i], "rs": d["RS"].iloc[i], "pivot40": mot[i], "bunn40": bunn[i],
            "brudd40": bool(c[i] > mot[i] and c[i - 1] <= mot[i - 1]),
            "ekstrem20": bool(((q[-20:] > 2) | (q[-20:] < 1 / 3)).any()), "ekstrem60": bool(((q[-60:] > 2) | (q[-60:] < 1 / 3)).any()),
            "dager": len(d),
        })
    return pd.DataFrame(rader).set_index("ticker"), siste


def handelsdager_siden(P: dict, ticker: str, dato: str) -> int:
    """Antall handelsdager aksjen har vært eid til og med siste dag i panelet (kjøpsdagen = 1)."""
    c = P["Close"][ticker].dropna()
    return int((c.index >= pd.Timestamp(dato)).sum())


def lag_ordre(konto: float, pos: pd.DataFrame, P: dict | None = None, S: tuple | None = None) -> dict:
    P = P or last_panel(MARKED)
    S, siste = S if S is not None else tilstand(P)
    ix = pickle.load(open(f"{UT}/indekser.pkl", "rb"))["OBX.OL"].dropna()
    ix = ix.loc[:siste]
    obx, obx50 = float(ix.iloc[-1]), float(ix.rolling(50).mean().iloc[-1])
    trend_ok = obx >= obx50
    str_ = modell.STR
    m_pos, t_pos = pos[pos.bein == "M"], pos[pos.bein == "T"]
    lik = (S.oms >= MIN_OMS[MARKED]) & (S.kurs >= MIN_KURS[MARKED])

    # --- salg: tilbakefallsposter (salgslimit på dagens SMA5; tidsgrense 10 handelsdager)
    salg = []
    for r in m_pos.itertuples():
        if r.ticker not in S.index:
            salg.append({"bein": "M", "ticker": r.ticker, "ordre": "MANGLER KURS – sjekk manuelt"})
            continue
        s = S.loc[r.ticker]
        dag_i_morgen = handelsdager_siden(P, r.ticker, r.kjopsdato) + 1
        tekst = f"salgslimit {_ned(s.sma5):g}"
        if dag_i_morgen >= 10:
            tekst += " – dag 10: selg uansett i sluttauksjonen i morgen"
        salg.append({"bein": "M", "ticker": r.ticker, "antall": r.antall, "kjøpskurs": r.kjopskurs, "sluttkurs": round(s.close, 3),
                     "dag nr i morgen": dag_i_morgen, "ordre": tekst})
    # --- salg: trendposter (close under SMA150 -> selg på åpning; ellers står stoppen)
    for r in t_pos.itertuples():
        if r.ticker not in S.index:
            salg.append({"bein": "T", "ticker": r.ticker, "ordre": "MANGLER KURS – sjekk manuelt"})
            continue
        s = S.loc[r.ticker]
        if s.close < s.sma150:
            tekst = "SELG på åpning i morgen (sluttkurs under 150-dagers snitt)"
        else:
            tekst = f"behold – stopp {r.stopp:g}, 150-dagers snitt {s.sma150:.2f}"
        salg.append({"bein": "T", "ticker": r.ticker, "antall": r.antall, "kjøpskurs": r.kjopskurs, "sluttkurs": round(s.close, 3), "ordre": tekst})

    # --- nye limitordre: tilbakefall (M_STD = bred / L10 / XL5 / høyest RS først)
    k = S[lik & ((S.rsi2 < 10) | (S.r3 <= -0.06)) & (S.close > S.sma200) & (S.atr_pct <= modell.ATR_MAKS) & ~S.ekstrem20 & (S.dager > 260)]
    k = k[~k.index.isin(m_pos.ticker)].sort_values("rs", ascending=False)
    ledige = max(0, str_["m_maks_pos"] - len(m_pos))
    kjop_m = []
    for n, (t, s) in enumerate(k.iterrows()):
        limit = _opp(s.close - s.atr)
        belop = min(str_["m_andel"] * konto, modell.OMS_TAK * s.oms)
        kjop_m.append({"ticker": t, "sluttkurs": round(s.close, 3), "limit": limit, "antall": int(belop / limit), "beløp": round(int(belop / limit) * limit),
                       "RS": round(s.rs) if s.rs == s.rs else None, "RSI2": round(s.rsi2, 1), "3 d": f"{s.r3 * 100:.1f} %", "oms mill": round(s.oms / 1e6, 1),
                       "legg inn": "JA" if n < ledige and belop >= 5000 else "reserve"})

    # --- nye trendkjøp (T_STD = brudd over 40-dagers topp, trendmal ≥ 6, RS ≥ 70)
    b = S[lik & S.brudd40 & (S.tt >= 6) & (S.rs >= modell.T_STD[2]) & (S.atr_pct <= modell.ATR_MAKS) & ~S.ekstrem60]
    b = b[~b.index.isin(t_pos.ticker)].sort_values("rs", ascending=False)
    ledige_t = max(0, str_["t_maks_pos"] - len(t_pos))
    kjop_t = []
    for n, (t, s) in enumerate(b.iterrows()):
        belop = min(str_["t_maks_vekt"] * konto, modell.OMS_TAK * s.oms)
        kjop_t.append({"ticker": t, "sluttkurs": round(s.close, 3), "antall (ca.)": int(belop / s.close), "beløp": round(belop),
                       "stopp": f"høyeste av {s.bunn40:.2f} og 7 % under kjøpskurs", "RS": round(s.rs), "trendmal": int(s.tt),
                       "legg inn": "JA" if trend_ok and n < ledige_t and belop >= str_["t_min_pos"] else ("nei – markedsfilter" if not trend_ok else "reserve")})
    return {"dato": siste, "obx": obx, "obx50": obx50, "trend_ok": trend_ok, "salg": pd.DataFrame(salg), "kjop_m": pd.DataFrame(kjop_m),
            "kjop_t": pd.DataFrame(kjop_t), "ledige_m": ledige, "ledige_t": ledige_t}


def skriv(o: dict, konto: float) -> None:
    pd.set_option("display.width", 220)
    print(f"KVELDSRUTINE – kurser til og med {o['dato'].date()} – konto {konto:,.0f} kr".replace(",", " "))
    print(f"\n1. Marked: OBX {o['obx']:.1f}, 50-dagers snitt {o['obx50']:.1f} -> nye trendkjøp er {'TILLATT' if o['trend_ok'] else 'IKKE tillatt'}")
    print("\n2. Åpne poster – ordre for i morgen")
    print(o["salg"].to_string(index=False) if len(o["salg"]) else "   (ingen åpne poster)")
    print(f"\n3. Tilbakefall – nye kjøpslimiter (gjelder bare i morgen, legges inn før åpning). Ledige plasser: {o['ledige_m']}")
    print(o["kjop_m"].head(max(o["ledige_m"] + 4, 6)).to_string(index=False) if len(o["kjop_m"]) else "   (ingen kandidater i dag)")
    print(f"\n4. Trend – nye kjøp på åpning i morgen. Ledige plasser: {o['ledige_t']}")
    print(o["kjop_t"].head(8).to_string(index=False) if len(o["kjop_t"]) else "   (ingen brudd i dag)")
    print("\nHusk:\n"
          " - Kjøpslimiter er rundet opp og salgslimiter ned til fire sifre. Avviser Nordnet kursen, juster til nærmeste\n"
          "   gyldige kurstrinn i samme retning. Ordrene skal ligge inne før børsen åpner (09:00) og gjelder bare i morgen.\n"
          " - Fylte tilbakefallsposter får salgslimit på 5-dagers snitt fra dagen etter kjøp (kjør rutinen hver kveld).\n"
          " - Stå over tilbakefallsordre i aksjer som går ex utbytte i morgen, og i aksjer som venter på en enten-eller-\n"
          "   nyhet (studieresultat, dom, refinansiering).")


def lagre(o: dict) -> str:
    """Lagrer kveldens kjøpsordre, slik at de kan etterkontrolleres neste kveld."""
    os.makedirs(ORDREMAPPE, exist_ok=True)
    deler = []
    if len(o["kjop_m"]):
        m = o["kjop_m"][o["kjop_m"]["legg inn"] == "JA"]
        deler.append(pd.DataFrame({"bein": "M", "ticker": m.ticker, "limit": m.limit, "antall": m.antall}))
    if len(o["kjop_t"]):
        t = o["kjop_t"][o["kjop_t"]["legg inn"] == "JA"]
        deler.append(pd.DataFrame({"bein": "T", "ticker": t.ticker, "limit": np.nan, "antall": t["antall (ca.)"]}))
    fil = f"{ORDREMAPPE}/ordre_{o['dato'].date()}.csv"
    ut = pd.concat(deler, ignore_index=True) if deler else pd.DataFrame(columns=["bein", "ticker", "limit", "antall"])
    ut.insert(0, "signaldato", o["dato"].date())
    ut["fylt_hos_megler"] = ""          # fyll inn selv: antall aksjer som faktisk ble kjøpt
    ut["kurs_hos_megler"] = ""
    ut.to_csv(fil, index=False)
    return fil


def etterkontroll(P: dict | None = None) -> pd.DataFrame | None:
    """Hva sier modellen om de sist lagrede ordrene? Sammenlign med det megleren faktisk fylte.
    Dette er den viktigste kontrollen i prøveperioden: testen forutsetter at limitordrene fylles når kursen går gjennom."""
    P = P or last_panel(MARKED)
    filer = sorted(f for f in os.listdir(ORDREMAPPE) if f.startswith("ordre_")) if os.path.isdir(ORDREMAPPE) else []
    siste = P["Close"].index[-1]
    filer = [f for f in filer if pd.Timestamp(f[6:16]) < siste]
    if not filer:
        print("Ingen lagrede ordre å kontrollere.")
        return None
    O = pd.read_csv(f"{ORDREMAPPE}/{filer[-1]}")
    sig = pd.Timestamp(filer[-1][6:16])
    rader = []
    for r in O.itertuples():
        d = pd.DataFrame({k: P[k][r.ticker] for k in ("Open", "Low", "Close")}).dropna()
        etter = d[d.index > sig]
        if len(etter) == 0:
            continue
        x = etter.iloc[0]
        if r.bein == "M":
            fylt = x.Low < r.limit
            rader.append({"ticker": r.ticker, "bein": "M", "dato": etter.index[0].date(), "limit": r.limit, "åpning": round(x.Open, 3), "lavest": round(x.Low, 3),
                          "fylt i modellen": "ja" if fylt else "nei", "modellkurs": round(min(x.Open, r.limit), 4) if fylt else np.nan,
                          "gjennom limiten": f"{(1 - x.Low / r.limit) * 100:.2f} %" if fylt else ""})
        else:
            rader.append({"ticker": r.ticker, "bein": "T", "dato": etter.index[0].date(), "åpning": round(x.Open, 3), "fylt i modellen": "ja", "modellkurs": round(x.Open, 4)})
    R = pd.DataFrame(rader)
    print(f"ETTERKONTROLL av ordre fra {sig.date()} (fil {filer[-1]}):")
    print(R.to_string(index=False) if len(R) else "   (ingen kurser etter signaldagen ennå)")
    print("Før inn hva megleren faktisk fylte i ordrefilen (fylt_hos_megler, kurs_hos_megler). Avvik over tid viser om testens antakelse holder.")
    return R


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Lager morgendagens ordreliste (ingen ordre sendes).")
    ap.add_argument("--konto", type=float, default=100_000.0, help="kontoens verdi i kroner")
    ap.add_argument("--posisjoner", default=None, help="CSV med åpne poster (bein,ticker,antall,kjopskurs,kjopsdato,stopp)")
    ap.add_argument("--hent", action="store_true", help="last ned ferske kurser fra Yahoo først")
    ap.add_argument("--lagre", action="store_true", help=f"lagre kveldens kjøpsordre i {ORDREMAPPE}/ for etterkontroll")
    ap.add_argument("--etterkontroll", action="store_true", help="vis hva modellen sier om de sist lagrede ordrene, og avslutt")
    a = ap.parse_args()
    if a.hent:
        from backtest.forskning import hent_data
        hent_data.hent(MARKED)
        hent_data.rens_lagret(MARKED, ny=True)
        hent_data.hent_indekser()
    if a.etterkontroll:
        etterkontroll()
        raise SystemExit
    kol = ["bein", "ticker", "antall", "kjopskurs", "kjopsdato", "stopp"]
    pos = pd.read_csv(a.posisjoner) if a.posisjoner and os.path.exists(a.posisjoner) else pd.DataFrame(columns=kol)
    o = lag_ordre(a.konto, pos)
    skriv(o, a.konto)
    if a.lagre:
        print("\nOrdre lagret i", lagre(o))
