"""konto.py – kontosimulator for to bein på én konto.

  T (trend)       kjøp på åpning dagen etter signal, størrelse etter risiko (avstand til stopp),
                  salg etter regelen som ligger i hendelsen (f.eks. close under SMA100 -> neste åpning)
  M (tilbakefall) limitordre legges om morgenen for de beste kandidatene (kjent kvelden før).
                  Hver ordre binder kontanter hele dagen, fylt eller ikke. Fast andel av kontoen per ordre.

Felles regler: salgssum er først tilgjengelig neste dag (forsiktig), kurtasje etter Nordnets Mini-klasse
(prosent med minstebeløp), valutaveksling og kursglidning per marked. Verdien regnes hver dag på sluttkurs.
Ledige kontanter utover en reserve kan stå i indeksfond (valgfritt).
"""
from __future__ import annotations

import pickle

import numpy as np
import pandas as pd

UT = "/tmp/forskning"

# Nordnet Mini: prosent, minstebeløp (kr), valutaveksling per vei
KOST = {
    "oslo": dict(pst=0.0015, minst=29.0, fx=0.0),
    "stockholm": dict(pst=0.0015, minst=29.0, fx=0.0025),
    "kobenhavn": dict(pst=0.0015, minst=29.0, fx=0.0025),
    "helsinki": dict(pst=0.0015, minst=29.0, fx=0.0025),
    "usa": dict(pst=0.0020, minst=49.0, fx=0.0025),
}
# omsetningsgrenser for kursglidning oppgis i NOK; lokal valuta regnes om grovt
VALUTA = {"oslo": 1.0, "stockholm": 1.0, "kobenhavn": 1.5, "helsinki": 11.5, "usa": 10.5}


def glidning(oms_nok: np.ndarray) -> np.ndarray:
    """Antatt kursglidning per vei for markedsordre (auksjon/åpning), etter daglig omsetning."""
    return np.select([oms_nok < 3e6, oms_nok < 1e7, oms_nok < 5e7], [0.005, 0.003, 0.0015], 0.0007)


class Kontekst:
    """Felles kalender og sluttkurser for ett eller flere markeder."""

    def __init__(self, markeder: list[str]):
        self.markeder = markeder
        C, O, self.pos, self.marked = [], [], {}, {}
        paneler = {}
        for m in markeder:
            P = pickle.load(open(f"{UT}/{m}.pkl", "rb"))
            paneler[m] = P
            C.append(P["Close"])
            for t in P["Close"].columns:
                self.marked[t] = m
        self.datoer = C[0].index
        for c in C[1:]:
            self.datoer = self.datoer.union(c.index)
        self.tickere = [t for c in C for t in c.columns]
        self.kol = {t: k for k, t in enumerate(self.tickere)}
        self.close = np.full((len(self.datoer), len(self.tickere)), np.nan, np.float32)
        self.kompakt = {}
        k0 = 0
        for m, c in zip(markeder, C):
            rad = self.datoer.get_indexer(c.index)
            P = paneler[m]
            a = c.to_numpy(np.float32)
            self.close[rad, k0:k0 + a.shape[1]] = a
            o = P["Open"].to_numpy(np.float32)
            for j, t in enumerate(c.columns):
                ok = ~np.isnan(a[:, j])
                self.pos[t] = rad[ok]
                self.kompakt[t] = (a[ok, j].astype(np.float64), o[ok, j].astype(np.float64))
            k0 += a.shape[1]
        # fyll hull framover (helligdager, handelsstans)
        df = pd.DataFrame(self.close).ffill()
        self.close = df.to_numpy(np.float32)
        del paneler

    def dag(self, dato) -> int:
        return int(self.datoer.searchsorted(pd.Timestamp(dato)))


def trend_hendelser(K: Kontekst, ev: pd.DataFrame, exit_: str, prio: str = "rs", tak: float | None = None) -> pd.DataFrame:
    """Standardiserer trendhendelser (fra kjerne.bygg) for simulatoren.
    tak: øvre grense for gevinsten i én handel (3.0 = +300 %), slik at enkeltstående ekstremvinnere ikke styrer resultatet."""
    e = ev[ev[f"pct_{exit_}"].notna()].copy()
    d_inn = np.empty(len(e), np.int64)
    d_ut = np.empty(len(e), np.int64)
    ii, ui = e.i.to_numpy(np.int64), e[f"ui_{exit_}"].to_numpy(np.int64)
    for t, idx in e.groupby("ticker").indices.items():
        p = K.pos[t]
        d_inn[idx] = p[np.minimum(ii[idx] + 1, len(p) - 1)]
        d_ut[idx] = p[np.minimum(ui[idx], len(p) - 1)]
    inn = e.inn.to_numpy(np.float64)
    ut = pd.DataFrame({
        "ticker": e.ticker.to_numpy(), "kol": e.ticker.map(K.kol).to_numpy(), "marked": e.marked.to_numpy(),
        "type": e.type.to_numpy(), "d_inn": d_inn, "d_ut": d_ut, "inn": inn,
        "ut_px": inn * (1 + (e[f"pct_{exit_}"].to_numpy(np.float64) if tak is None else np.minimum(e[f"pct_{exit_}"].to_numpy(np.float64), tak))),
        "risiko": e.risiko.to_numpy(np.float64), "tak_px": inn * (1 + tak) if tak is not None else np.full(len(e), np.inf),
        "prio": e[prio].to_numpy(np.float64),
        "oms": e.oms.to_numpy(np.float64) * e.marked.map(VALUTA).to_numpy(),
        "slip": glidning(e.oms.to_numpy(np.float64) * e.marked.map(VALUTA).to_numpy()),
    })
    return ut.sort_values(["d_inn", "prio"], ascending=[True, False], kind="stable").reset_index(drop=True)


def mr_hendelser(K: Kontekst, ev: pd.DataFrame, inn: str, ut: str, k_atr: float, prio: str = "r3",
                 stigende: bool = True, aapning: str = "glidning") -> pd.DataFrame:
    """Standardiserer tilbakefallskandidater (fra korte.bygg). Alle kandidater er med – også ordre som ikke fylles.
    aapning: kjøpskurs når aksjen åpner under limiten (ordren fylles da i åpningsauksjonen):
      "glidning" = åpningskurs pluss kursglidning som for markedsordre, men aldri over limiten (standard)
      "kurs"     = åpningskursen uten påslag
      "limit"    = limiten (brukes med de forsiktige utgangene ...i/...n, der avkastningen er regnet fra limiten)"""
    e = ev
    pct = e[f"p_{inn}_{ut}"].to_numpy(np.float64)
    fylt = ~np.isnan(pct)
    d_ordre = np.empty(len(e), np.int64)
    d_ut = np.full(len(e), -1, np.int64)
    lim = np.full(len(e), np.nan)
    o1 = np.full(len(e), np.nan)
    ii, ui = e.i.to_numpy(np.int64), e[f"ui_{inn}_{ut}"].to_numpy(np.int64)
    atr = e.atr_pct.to_numpy(np.float64)
    for t, idx in e.groupby("ticker").indices.items():
        p = K.pos[t]
        c, o = K.kompakt[t]
        d_ordre[idx] = p[np.minimum(ii[idx] + 1, len(p) - 1)]
        f = idx[fylt[idx]]
        d_ut[f] = p[np.minimum(ui[f], len(p) - 1)]
        lim[idx] = c[ii[idx]] * (1 - k_atr * atr[idx])
        o1[idx] = o[np.minimum(ii[idx] + 1, len(o) - 1)]
    oms = e.oms.to_numpy(np.float64) * e.marked.map(VALUTA).to_numpy()
    slip = glidning(oms)
    if aapning == "limit":
        basis = innpx = lim
    else:
        basis = np.minimum(o1, lim)
        innpx = np.minimum(o1 * (1 + slip), lim) if aapning == "glidning" else basis
    res = pd.DataFrame({
        "ticker": e.ticker.to_numpy(), "kol": e.ticker.map(K.kol).to_numpy(), "marked": e.marked.to_numpy(),
        "d_ordre": d_ordre, "fylt": fylt, "d_ut": d_ut, "inn": innpx, "ut_px": basis * (1 + pct),
        "prio": e[prio].to_numpy(np.float64) * (1 if stigende else -1), "atr": atr, "oms": oms, "slip": slip,
    })
    return res.sort_values(["d_ordre", "prio"], kind="stable").reset_index(drop=True)


STD = dict(
    kapital=100_000.0, fra="2005-01-01", til="2026-12-31",
    # trendbeinet
    t_risiko=0.01, t_maks_vekt=0.15, t_maks_pos=8, t_maks_eksp=1.0, t_min_pos=5_000.0,
    # tilbakefallsbeinet
    m_andel=0.10, m_maks_pos=5, m_maks_eksp=0.5, m_min_pos=5_000.0, m_slip_ut=None, m_ordre_per_dag=None,
    # m_risiko: størrelse etter svingning – posten settes slik at én ATR tilsvarer denne andelen av kontoen (maks m_andel)
    m_risiko=None,
    # brems: (terskel, faktor) – når kontoen ligger mer enn terskel under toppen, ganges nye poster med faktor
    brems=None,
    # maks_andel_oms: en post kan ikke være større enn denne andelen av aksjens daglige omsetning (median 20 d)
    maks_andel_oms=None,
    # fast: True = postene regnes av startkapitalen hele veien (gevinst tas ut, ingen rentes rente).
    #       Viser hva en konto på denne størrelsen tjener per år, uavhengig av hvor stor den ville vokst seg.
    fast=False,
    # reserve: andel av kontoen som alltid står i kontanter til limitordrene (trendbeinet og fondet rører den ikke)
    # fond: daglig avkastningsserie (på K.datoer) for ledige kontanter utover reserven
    fond=None, reserve=0.0,
    slip_faktor=1.0, kost=KOST,
)


def kjor(K: Kontekst, T: pd.DataFrame | None = None, M: pd.DataFrame | None = None, **kw) -> dict:
    p = {**STD, **kw}
    kost = p["kost"]
    d0, d1 = K.dag(p["fra"]), min(K.dag(p["til"]), len(K.datoer) - 1)
    close = K.close

    def avgift(v: float, m: str, slip: float) -> float:
        k = kost[m]
        return max(k["minst"], k["pst"] * v) + (k["fx"] + slip * p["slip_faktor"]) * v

    def forbered(E, nokkel):
        if E is None or len(E) == 0:
            return None, None, None
        d = E[nokkel].to_numpy()
        start = np.searchsorted(d, np.arange(len(K.datoer) + 1), side="left")
        return E.to_dict("list"), start, len(E)

    Tl, Ts, _ = forbered(T, "d_inn")
    Ml, Ms, _ = forbered(M, "d_ordre")
    fond_r = p["fond"]
    cash = float(p["kapital"])
    pa_vei = 0.0          # salgssum som blir tilgjengelig neste dag
    fond = 0.0
    posT: dict[str, list] = {}
    posM: dict[str, list] = {}
    eq = np.empty(d1 - d0 + 1)
    ekspT = np.zeros(d1 - d0 + 1)
    ekspM = np.zeros(d1 - d0 + 1)
    handler = []
    sum_kost = 0.0
    eq_forr = cash
    topp = cash
    for d in range(d0, d1 + 1):
        cash += pa_vei
        pa_vei = 0.0
        topp = max(topp, eq_forr)
        skala = p["brems"][1] if p["brems"] is not None and eq_forr < (1 - p["brems"][0]) * topp else 1.0
        if p["fast"]:
            eq_forr = float(p["kapital"])      # størrelsene regnes av startkapitalen
        if fond_r is not None and fond > 0:
            fond *= 1 + fond_r[d]
        vT = sum(q[0] * min(close[d - 1, q[1]], q[9]) for q in posT.values()) if d > 0 else 0.0
        vM = sum(q[0] * close[d - 1, q[1]] for q in posM.values()) if d > 0 else 0.0
        # --- trend: kjøp på åpning
        if Tl is not None:
            for k in range(Ts[d], Ts[d + 1]):
                t = Tl["ticker"][k]
                if len(posT) >= p["t_maks_pos"]:
                    break
                if t in posT or not (Tl["risiko"][k] > 0):
                    continue
                inn = Tl["inn"][k]
                fri = max(0.0, cash - p["reserve"] * eq_forr)
                tilgj = fri + (fond if fond_r is not None else 0.0)
                belop = min(skala * p["t_risiko"] * eq_forr / Tl["risiko"][k], skala * p["t_maks_vekt"] * eq_forr,
                            p["t_maks_eksp"] * eq_forr - vT, tilgj * 0.995 - 60)
                if p["maks_andel_oms"] is not None:
                    belop = min(belop, p["maks_andel_oms"] * Tl["oms"][k])
                if belop < p["t_min_pos"]:
                    continue
                n = int(belop / inn)
                if n <= 0:
                    continue
                v = n * inn
                f = avgift(v, Tl["marked"][k], Tl["slip"][k])
                fra_kontant = min(v + f, fri)      # først frie kontanter, så fondet
                cash -= fra_kontant
                fond -= (v + f) - fra_kontant
                sum_kost += f
                vT += v
                posT[t] = [n, Tl["kol"][k], Tl["d_ut"][k], Tl["ut_px"][k], v + f, Tl["marked"][k], Tl["slip"][k], d, Tl["type"][k], Tl["tak_px"][k]]
        # --- tilbakefall: limitordre som binder kontanter
        if Ml is not None:
            bundet = 0.0
            ordre = 0
            aapne = len(posM)
            for k in range(Ms[d], Ms[d + 1]):
                if aapne + ordre >= p["m_maks_pos"]:
                    break
                if p["m_ordre_per_dag"] is not None and ordre >= p["m_ordre_per_dag"]:
                    break
                t = Ml["ticker"][k]
                if t in posM:
                    continue
                belop = min(skala * p["m_andel"] * eq_forr, p["m_maks_eksp"] * eq_forr - vM - bundet, (cash - bundet) * 0.995 - 60)
                if belop < p["m_min_pos"]:
                    break
                if p["m_risiko"] is not None:
                    belop = min(belop, skala * p["m_risiko"] * eq_forr / max(Ml["atr"][k], 0.005))
                if p["maks_andel_oms"] is not None:
                    belop = min(belop, p["maks_andel_oms"] * Ml["oms"][k])
                if belop < p["m_min_pos"]:
                    continue
                ordre += 1
                bundet += belop
                if not Ml["fylt"][k]:
                    continue
                inn = Ml["inn"][k]
                n = int(belop / inn)
                if n <= 0:
                    continue
                v = n * inn
                f = avgift(v, Ml["marked"][k], 0.0)
                cash -= v + f
                bundet -= belop
                sum_kost += f
                vM += v
                slip_ut = Ml["slip"][k] if p["m_slip_ut"] is None else p["m_slip_ut"]
                posM[t] = [n, Ml["kol"][k], Ml["d_ut"][k], Ml["ut_px"][k], v + f, Ml["marked"][k], slip_ut, d, "M"]
        # --- salg som skjer i dag (også posisjoner åpnet i dag)
        for pos, bein in ((posT, "T"), (posM, "M")):
            for t in [t for t, q in pos.items() if q[2] <= d]:
                q = pos.pop(t)
                v = q[0] * q[3]
                f = avgift(v, q[5], q[6])
                pa_vei += v - f
                sum_kost += f
                handler.append((bein, t, q[5], q[8], q[7], d, q[4], v - f))
        # --- verdi ved dagens slutt
        vT = sum(q[0] * min(close[d, q[1]], q[9]) for q in posT.values())
        vM = sum(q[0] * close[d, q[1]] for q in posM.values())
        # --- fond: flytt ledige kontanter utover reserven (til dagens sluttkurs)
        if fond_r is not None:
            mal = p["reserve"] * (cash + pa_vei + fond + vT + vM)
            ledig = cash + pa_vei - mal
            if ledig > 0:
                flytt = min(ledig, cash)
                cash -= flytt
                fond += flytt
            elif ledig < 0 and fond > 0:
                trekk = min(fond, -ledig)
                fond -= trekk
                cash += trekk
        e_ = cash + pa_vei + fond + vT + vM
        eq[d - d0] = e_
        ekspT[d - d0] = vT / e_
        ekspM[d - d0] = vM / e_
        eq_forr = e_
    idx = K.datoer[d0:d1 + 1]
    H = pd.DataFrame(handler, columns=["bein", "ticker", "marked", "type", "d_inn", "d_ut", "kost", "netto"])
    if len(H):
        H["inn_dato"] = K.datoer[H.d_inn.to_numpy()]
        H["ut_dato"] = K.datoer[H.d_ut.to_numpy()]
        H["pct"] = H.netto / H.kost - 1
        H["pnl"] = H.netto - H.kost
    return {"eq": pd.Series(eq, index=idx), "handler": H, "kost": sum_kost,
            "ekspT": pd.Series(ekspT, index=idx), "ekspM": pd.Series(ekspM, index=idx)}


def nokkeltall(eq: pd.Series) -> dict:
    aar = (eq.index[-1] - eq.index[0]).days / 365.25
    r = eq.pct_change().dropna()
    topp = eq.cummax()
    dd = eq / topp - 1
    pa = eq.groupby(eq.index.year).last().pct_change()
    pa.iloc[0] = eq.groupby(eq.index.year).last().iloc[0] / eq.iloc[0] - 1
    mnd = eq.resample("ME").last().pct_change().dropna()
    return {
        "CAGR": (eq.iloc[-1] / eq.iloc[0]) ** (1 / aar) - 1, "MaxDD": dd.min(),
        "Sharpe": r.mean() / r.std() * np.sqrt(252) if r.std() > 0 else np.nan,
        "pos_aar": (pa > 0).mean(), "verste_aar": pa.min(), "pos_mnd": (mnd > 0).mean(), "slutt": eq.iloc[-1],
        "aar": pa,
    }
