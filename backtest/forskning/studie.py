"""studie.py – hendelsesstudie: forventning per handel for hvert mønster og hver exit, per marked og periode.

    python -m backtest.forskning.studie oslo stockholm ...

Én posisjon per ticker om gangen. Netto = brutto minus anslått kostnad tur/retur for en posisjon på ~20 000 kr.
Referansen RAND er tilfeldige dager med samme stopp og exit (og samme trendfilter der det er brukt).
"""
from __future__ import annotations
import sys, warnings
import numpy as np, pandas as pd
from numba import njit

warnings.filterwarnings("ignore")
UT = "/tmp/forskning"
# tur/retur: kurtasje + valutapåslag + spread/glidning
KOST = {"oslo": 0.006, "stockholm": 0.011, "kobenhavn": 0.011, "helsinki": 0.011, "usa": 0.011}


@njit(cache=True)
def _en_per_ticker(tk, i, ui):
    behold = np.zeros(len(i), np.bool_)
    forrige = -1
    ut = -1
    for k in range(len(i)):
        if tk[k] != forrige:
            forrige = tk[k]
            ut = -1
        if i[k] >= ut:
            behold[k] = True
            ut = ui[k]
    return behold


def en_per_ticker(e: pd.DataFrame, exit_: str) -> pd.DataFrame:
    e = e.sort_values(["ticker", "i"])
    tk = pd.factorize(e.ticker)[0]
    return e[_en_per_ticker(tk, e.i.to_numpy(np.int64), e[f"ui_{exit_}"].to_numpy(np.int64))]


def tall(e: pd.DataFrame, exit_: str, kost: float, tak: float = 1.5) -> dict:
    p = e[f"pct_{exit_}"].dropna().astype(float)
    if len(p) < 5:
        return {"n": len(p)}
    netto = p.clip(upper=tak) - kost
    aar = e.loc[p.index, "dato"].dt.year
    pa = netto.groupby(aar).mean()
    dager = (e.loc[p.index, f"ui_{exit_}"] - e.loc[p.index, "i"]).median()
    v, t = netto[netto > 0], netto[netto <= 0]
    return {"n": len(p), "brutto": p.clip(upper=tak).mean(), "netto": netto.mean(), "median": netto.median(),
            "treff": (netto > 0).mean(), "pf": v.sum() / -t.sum() if len(t) and t.sum() < 0 else np.nan,
            "aar_pos": (pa > 0).mean(), "dager": dager,
            "t": netto.mean() / netto.std() * np.sqrt(len(netto)) if netto.std() > 0 else np.nan}


FILTRE = {
    "BRK20": lambda e: e[(e.type == "BRK20") & (e.tt >= 6) & (e.volratio >= 1.5) & (e.ext <= 0.05)],
    "BRK40": lambda e: e[(e.type == "BRK40") & (e.tt >= 6) & (e.volratio >= 1.5) & (e.ext <= 0.05)],
    "BRK40 K2": lambda e: e[(e.type == "BRK40") & (e.tt >= 6) & (e.volratio >= 3) & (e.dybde <= 0.20) & (e.ext <= 0.03)],
    "BRK60": lambda e: e[(e.type == "BRK60") & (e.tt >= 6) & (e.volratio >= 1.5) & (e.ext <= 0.05)],
    "HH52": lambda e: e[(e.type == "HH52") & (e.volratio >= 1.5) & (e.ext <= 0.05)],
    "VCP K2": lambda e: e[(e.type == "VCP") & (e.tt >= 6) & (e.volratio >= 1.4) & (e.siste_dyp <= 0.10) & (e.ext <= 0.03)],
    "FLAGG": lambda e: e[(e.type == "BRK20") & (e.fl_stang >= 0.30) & (e.fl_dybde <= 0.15) & (e.fl_lengde >= 4) & (e.volratio >= 1.5)],
    "EXPL 8%/3x": lambda e: e[(e.type == "EXPL") & (e.dag_avk >= 0.08) & (e.volratio >= 3) & (e.close_pos >= 0.7)],
    "EXPL 8%/3x TT6": lambda e: e[(e.type == "EXPL") & (e.dag_avk >= 0.08) & (e.volratio >= 3) & (e.close_pos >= 0.7) & (e.tt >= 6)],
    "EXPL gap5%": lambda e: e[(e.type == "EXPL") & (e.gap >= 0.05) & (e.volratio >= 3) & (e.close_pos >= 0.5)],
    "HHHL": lambda e: e[(e.type == "HHHL") & (e.tt >= 6) & (e.ext <= 0.05)],
    "HHHL alle": lambda e: e[(e.type == "HHHL") & (e.ext <= 0.05)],
    "DBOT8": lambda e: e[(e.type == "DBOT8")],
    "DBOT10": lambda e: e[(e.type == "DBOT10")],
    "DBOT alle >200": lambda e: e[e.type.isin(["DBOT6", "DBOT8", "DBOT10"]) & e.over200].drop_duplicates(["ticker", "i"]),
    "DBOT alle <200": lambda e: e[e.type.isin(["DBOT6", "DBOT8", "DBOT10"]) & ~e.over200].drop_duplicates(["ticker", "i"]),
    "RAND alle": lambda e: e[e.type == "RAND"],
    "RAND TT6": lambda e: e[(e.type == "RAND") & (e.tt >= 6)],
}
VIS_EXITS = ["T5", "T20", "SMA20", "SMA50", "SMA100", "SMA150", "SMA200", "SL", "DON20"]


def tabell(ev: pd.DataFrame, marked: str, fra: str, til: str, kol: str = "netto") -> pd.DataFrame:
    e0 = ev[(ev.dato >= fra) & (ev.dato <= til)]
    rader = {}
    for navn, f in FILTRE.items():
        e = f(e0)
        rad = {}
        for x in VIS_EXITS:
            r = tall(en_per_ticker(e, x), x, KOST[marked])
            rad[x] = r.get(kol, np.nan)
            if x == "SMA50":
                rad["n(SMA50)"] = r["n"]
        rader[navn] = rad
    return pd.DataFrame(rader).T


if __name__ == "__main__":
    pd.set_option("display.width", 250)
    for m in sys.argv[1:]:
        ev = pd.read_pickle(f"{UT}/ev_{m}.pkl")
        print(f"\n===== {m.upper()}: netto snitt per handel (%), én posisjon per ticker, kostnad {KOST[m]:.1%} =====")
        for fra, til in (("2001-01-01", "2012-12-31"), ("2013-01-01", "2026-12-31")):
            t = tabell(ev, m, fra, til)
            n = t.pop("n(SMA50)")
            print(f"--- {fra[:4]}–{til[:4]}")
            print((t * 100).round(2).assign(n=n.astype(int)).to_string())
