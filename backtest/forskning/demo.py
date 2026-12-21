"""demo.py – demokonto (papirhandel) som følger modellen dag for dag, uten ekte ordre.

Hver kveld etter børsslutt, for hver handelsdag som ikke er ført ennå:
  1. Gårsdagens kjøpsordre sjekkes mot dagens kurser:
       tilbakefall: fylt hvis dagens laveste kurs var under limiten (kurs = åpning hvis den var lavere, ellers limiten)
       trend:       kjøpt på åpningskurs
  2. Salg for postene som var eid fra før:
       tilbakefall: salgslimit på 5-dagers snitt fra kvelden før (åpning hvis den var høyere); dag 10 -> sluttkurs
       trend:       stopp truffet -> stoppkurs (åpning hvis den var lavere); sluttkurs under SMA150 kvelden før -> åpning
  3. Nye ordre for neste dag lages med kveld.lag_ordre (samme regler som testen), innenfor kontantene:
       tilbakefallsordre binder kontanter; trendkjøp bare med kontanter utover 80 % av kontoen.
Kurtasje 0,15 % (minst 29 kr) og samme kursglidning som i testen på markedsordre.

    python -m backtest.forskning.demo --start 100000          # første gang: oppretter kontoen
    python -m backtest.forskning.demo                         # hver kveld (etter kveld --hent eller hent_data)
    python -m backtest.forskning.demo --mappe /tmp/x --fra 2026-10-01 --start 100000   # gjenspill historikk (test)

Filer i mappen (standard backtest/forskning/demo/):
  konto.json  kontanter, startkapital, siste førte dag
  poster.csv  åpne poster          ordre.csv  ordre for neste handelsdag
  logg.csv    alle kjøp, salg og ordre som ikke ble fylt       dag.csv  kontoverdi per dag
"""
from __future__ import annotations

import argparse
import json
import os

import numpy as np
import pandas as pd

from backtest.forskning import kveld, modell
from backtest.forskning.kjerne import last_panel
from backtest.forskning.konto import glidning

MAPPE = "backtest/forskning/demo"
POST_KOL = ["bein", "ticker", "antall", "kjopskurs", "kjopsdato", "kost", "stopp", "salgslimit", "selg_aapning"]
ORDRE_KOL = ["signaldato", "bein", "ticker", "limit", "antall", "belop", "bunn40", "oms"]


def kurtasje(v: float) -> float:
    return max(29.0, 0.0015 * v)


def _les(f, kol):
    return pd.read_csv(f) if os.path.exists(f) and os.path.getsize(f) > 0 else pd.DataFrame(columns=kol)


def _dag(P: dict, t: str, D: pd.Timestamp):
    """Faktiske (ujusterte) kurser for aksjen på dag D, eller None."""
    try:
        c = P["Close"].at[D, t]
    except KeyError:
        return None
    if not (c > 0):
        return None
    f = P["Raa"].at[D, t] / c
    return {k: float(P[k].at[D, t] * f) for k in ("Open", "High", "Low", "Close")} | {"Volume": float(P["Volume"].at[D, t])}


class Demo:
    def __init__(self, mappe: str = MAPPE):
        self.m = mappe
        self.k = json.load(open(f"{mappe}/konto.json"))
        self.poster = _les(f"{mappe}/poster.csv", POST_KOL)
        self.ordre = _les(f"{mappe}/ordre.csv", ORDRE_KOL)
        self.logg = _les(f"{mappe}/logg.csv", [])
        self.dag = _les(f"{mappe}/dag.csv", [])
        self.nye_logg, self.nye_dag = [], []

    @staticmethod
    def opprett(mappe: str, start: float) -> None:
        os.makedirs(mappe, exist_ok=True)
        json.dump({"start": start, "kontanter": start, "siste_dag": None}, open(f"{mappe}/konto.json", "w"), indent=1)

    def lagre(self) -> None:
        self.k["kontanter"] = round(self.k["kontanter"], 2)
        json.dump(self.k, open(f"{self.m}/konto.json", "w"), indent=1)
        self.poster.to_csv(f"{self.m}/poster.csv", index=False)
        self.ordre.to_csv(f"{self.m}/ordre.csv", index=False)
        L = pd.concat([self.logg, pd.DataFrame(self.nye_logg)], ignore_index=True)
        L.to_csv(f"{self.m}/logg.csv", index=False)
        pd.concat([self.dag, pd.DataFrame(self.nye_dag)], ignore_index=True).to_csv(f"{self.m}/dag.csv", index=False)

    def _logg(self, **kw):
        self.nye_logg.append(kw)

    def _selg(self, r, D, kurs, grunn, slip=0.0, oms=None):
        v = r.antall * kurs * (1 - slip)
        netto = v - kurtasje(v)
        self.k["kontanter"] += netto
        self._logg(dato=D.date(), hendelse="SALG", bein=r.bein, ticker=r.ticker, antall=int(r.antall), kurs=round(kurs * (1 - slip), 4),
                   belop=round(v), resultat_pct=round((netto / r.kost - 1) * 100, 2), resultat_kr=round(netto - r.kost), grunn=grunn,
                   kjopsdato=r.kjopsdato)

    def kjor_dag(self, P: dict, D: pd.Timestamp) -> dict:
        """Fører én handelsdag D. P er kurspanelet (kan inneholde senere dager; bare kurser t.o.m. D brukes)."""
        Pd = {k: v.loc[:D] for k, v in P.items()}
        # 1) salg av poster eid fra før D
        behold = []
        for r in self.poster.itertuples():
            x = _dag(Pd, r.ticker, D)
            if x is None or pd.Timestamp(r.kjopsdato) >= D:
                behold.append(r._asdict()); continue
            if r.bein == "M":
                tgt = r.salgslimit
                dager = int((Pd["Close"][r.ticker].dropna().index >= pd.Timestamp(r.kjopsdato)).sum())
                if tgt == tgt and x["Open"] >= tgt:
                    self._selg(r, D, x["Open"], "åpnet over salgslimiten")
                elif tgt == tgt and x["High"] > tgt:
                    self._selg(r, D, tgt, "salgslimit nådd")
                elif dager >= 10:
                    self._selg(r, D, x["Close"], "dag 10: solgt i sluttauksjonen", slip=self._slip(Pd, r.ticker))
                else:
                    behold.append(r._asdict())
            else:
                if r.selg_aapning in (True, "True", 1, "1"):
                    self._selg(r, D, x["Open"], "sluttkurs under 150-dagers snitt", slip=self._slip(Pd, r.ticker))
                elif x["Low"] <= r.stopp:
                    self._selg(r, D, min(x["Open"], r.stopp), "stopp", slip=self._slip(Pd, r.ticker))
                else:
                    behold.append(r._asdict())
        self.poster = pd.DataFrame(behold, columns=["Index"] + POST_KOL).drop(columns="Index") if behold else pd.DataFrame(columns=POST_KOL)
        # 2) kjøp fra gårsdagens ordre
        nye = []
        for o in self.ordre.itertuples():
            x = _dag(Pd, o.ticker, D)
            if x is None:
                self._logg(dato=D.date(), hendelse="IKKE FYLT", bein=o.bein, ticker=o.ticker, grunn="ingen kurs i dag"); continue
            slip = self._slip(Pd, o.ticker)
            if o.bein == "M":
                if not (x["Low"] < o.limit):
                    self._logg(dato=D.date(), hendelse="IKKE FYLT", bein="M", ticker=o.ticker, kurs=o.limit,
                               grunn=f"laveste {x['Low']:.4g} over limit {o.limit:.4g}"); continue
                kurs = min(x["Open"] * (1 + slip), o.limit)
                n = int(o.antall)
                merk = f"{(1 - x['Low'] / o.limit) * 100:.2f} % gjennom limiten" + (", åpnet under" if x["Open"] <= o.limit else "")
            else:
                kurs = x["Open"] * (1 + slip)
                n = int(o.belop / kurs)
                merk = "kjøpt på åpning"
            v = n * kurs
            kost = v + kurtasje(v)
            if n <= 0 or kost > self.k["kontanter"]:
                self._logg(dato=D.date(), hendelse="IKKE FYLT", bein=o.bein, ticker=o.ticker, grunn="for lite kontanter"); continue
            self.k["kontanter"] -= kost
            stopp = max(o.bunn40, 0.93 * kurs) if o.bein == "T" else np.nan
            nye.append({"bein": o.bein, "ticker": o.ticker, "antall": n, "kjopskurs": round(kurs, 4), "kjopsdato": D.date(), "kost": round(kost, 2),
                        "stopp": round(stopp, 4) if stopp == stopp else np.nan, "salgslimit": np.nan, "selg_aapning": False})
            self._logg(dato=D.date(), hendelse="KJØP", bein=o.bein, ticker=o.ticker, antall=n, kurs=round(kurs, 4), belop=round(v), grunn=merk)
        if nye:
            self.poster = pd.concat([self.poster, pd.DataFrame(nye)], ignore_index=True)
        # 3) kveld: oppdater salgslimiter/flagg, verdi og nye ordre
        S, siste = kveld.tilstand(Pd)
        verdi = 0.0
        for i, r in self.poster.iterrows():
            if r.ticker in S.index:
                s = S.loc[r.ticker]
                if r.bein == "M":
                    self.poster.at[i, "salgslimit"] = kveld._ned(float(s.sma5))
                else:
                    self.poster.at[i, "selg_aapning"] = bool(s.close < s.sma150)
            x = _dag(Pd, r.ticker, D)
            verdi += r.antall * (x["Close"] if x else r.kjopskurs)
        eq = self.k["kontanter"] + verdi
        pos = self.poster.rename(columns={})[["bein", "ticker", "antall", "kjopskurs", "kjopsdato", "stopp"]]
        o = kveld.lag_ordre(eq, pos, Pd, (S, siste))
        ordre = []
        bundet = 0.0
        if len(o["kjop_m"]):
            for r in o["kjop_m"][o["kjop_m"]["legg inn"] == "JA"].itertuples():
                if bundet + r.beløp > self.k["kontanter"] * 0.995 - 60:
                    break
                bundet += r.beløp
                ordre.append({"signaldato": D.date(), "bein": "M", "ticker": r.ticker, "limit": r.limit, "antall": r.antall, "belop": r.beløp,
                              "bunn40": np.nan, "oms": S.loc[r.ticker].oms})
        fri = max(0.0, self.k["kontanter"] - 0.80 * eq)
        if len(o["kjop_t"]):
            for r in o["kjop_t"][o["kjop_t"]["legg inn"] == "JA"].itertuples():
                b = min(r.beløp, fri - 60)
                if b < modell.STR["t_min_pos"]:
                    break
                fri -= b
                ordre.append({"signaldato": D.date(), "bein": "T", "ticker": r.ticker, "limit": np.nan, "antall": np.nan, "belop": round(b),
                              "bunn40": S.loc[r.ticker].bunn40, "oms": S.loc[r.ticker].oms})
        self.ordre = pd.DataFrame(ordre, columns=ORDRE_KOL)
        self.nye_dag.append({"dato": D.date(), "kontanter": round(self.k["kontanter"]), "poster": round(verdi), "total": round(eq),
                             "avkastning_pst": round((eq / self.k["start"] - 1) * 100, 2), "obx_over_snitt50": o["trend_ok"]})
        self.k["siste_dag"] = str(D.date())
        return {"dato": D, "total": eq, "ordre": self.ordre, "trend_ok": o["trend_ok"]}

    @staticmethod
    def _slip(P, t) -> float:
        oms = (P["Raa"][t] * P["Volume"][t]).iloc[-20:].median()
        return float(glidning(np.array([oms]))[0])


def rapport(d: Demo, siste: dict | None) -> None:
    L = pd.concat([d.logg, pd.DataFrame(d.nye_logg)], ignore_index=True)
    i_dag = pd.DataFrame(d.nye_logg)
    print(f"DEMOKONTO – ført til og med {d.k['siste_dag']}")
    if siste:
        print(f"Kontoverdi {siste['total']:,.0f} kr ({(siste['total'] / d.k['start'] - 1) * 100:+.2f} % siden start), kontanter {d.k['kontanter']:,.0f} kr".replace(",", " "))
    if len(i_dag):
        print("\nI dag:"); print(i_dag.drop(columns=[c for c in ("kjopsdato",) if c in i_dag]).to_string(index=False))
    print("\nÅpne poster:"); print(d.poster[["bein", "ticker", "antall", "kjopskurs", "kjopsdato", "stopp", "salgslimit"]].to_string(index=False) if len(d.poster) else "  ingen")
    print("\nOrdre for neste handelsdag:"); print(d.ordre[["bein", "ticker", "limit", "antall", "belop"]].to_string(index=False) if len(d.ordre) else "  ingen")
    s = L[L.hendelse == "SALG"] if len(L) else L
    k = L[L.hendelse.isin(["KJØP", "IKKE FYLT"]) & (L.bein == "M")] if len(L) else L
    if len(s):
        print(f"\nTotalt: {len(s)} avsluttede handler, {(s.resultat_kr > 0).mean():.0%} i pluss, snitt {s.resultat_pct.mean():+.2f} %, sum {s.resultat_kr.sum():+,.0f} kr".replace(",", " "))
        for b, navn in (("M", "tilbakefall"), ("T", "trend")):
            x = s[s.bein == b]
            if len(x):
                print(f"  {navn}: {len(x)} handler, {(x.resultat_kr > 0).mean():.0%} i pluss, snitt {x.resultat_pct.mean():+.2f} %")
    if len(k):
        print(f"  limitordre fylt: {(k.hendelse == 'KJØP').sum()} av {len(k)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--mappe", default=MAPPE)
    ap.add_argument("--start", type=float, default=None, help="opprett kontoen med denne startkapitalen")
    ap.add_argument("--fra", default=None, help="første dag som føres (gjenspill); standard: dagen etter siste førte dag")
    a = ap.parse_args()
    if a.start is not None and not os.path.exists(f"{a.mappe}/konto.json"):
        Demo.opprett(a.mappe, a.start)
    d = Demo(a.mappe)
    P = last_panel(kveld.MARKED)
    datoer = P["Close"].index
    if d.k["siste_dag"]:
        dager = datoer[datoer > pd.Timestamp(d.k["siste_dag"])]
    else:
        dager = datoer[datoer >= pd.Timestamp(a.fra)] if a.fra else datoer[-1:]
    siste = None
    for D in dager:
        siste = d.kjor_dag(P, D)
    d.lagre()
    if not len(dager):
        print("Ingen nye handelsdager å føre.")
    rapport(d, siste)
