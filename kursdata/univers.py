"""univers.py – vedlikehold av tickerlista per børs.

For Oslo hentes alle tre listene (Oslo Børs, Euronext Expand, Euronext Growth)
fra Euronext hver kjøring. Resultatet flettes inn i data/<børs>/tickere.csv, som er et register over
ALLE tickere vi noen gang har sett:

  - nye noteringer legges til automatisk (aktiv=1, forst_sett=i dag)
  - avnoterte tickere beholdes med aktiv=0, slik at historikken deres blir
    liggende (viktig for backtest uten overlevelsesskjevhet)
  - navn og ISIN lagres, så navnebytter kan spores

Hvis Euronext ikke svarer, brukes registeret som det er (ingen endring).
"""
from __future__ import annotations

import io
import re
import time

import pandas as pd

from . import konfig

REGISTER_KOLONNER = ["ticker", "navn", "isin", "marked", "aktiv", "kilde",
                     "forst_sett", "sist_sett"]

_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
    "Referer": "https://live.euronext.com/en/products/equities/list",
}


def _les_liste(sti) -> list[str]:
    if not sti.exists():
        return []
    ut = []
    for linje in sti.read_text(encoding="utf-8").splitlines():
        t = linje.split("#")[0].strip().upper()
        if t:
            ut.append(t)
    return ut


def les_utelukk(bors: konfig.Bors) -> set[str]:
    return set(_les_liste(bors.utelukk))


def les_ekstra(bors: konfig.Bors) -> list[str]:
    return _les_liste(bors.ekstra)


def parse_euronext_csv(tekst: str, mic: str, suffiks: str) -> pd.DataFrame:
    """Gjør Euronext sin CSV-nedlasting om til (ticker, navn, isin, marked)."""
    linjer = tekst.replace("﻿", "").splitlines()
    start = next(i for i, l in enumerate(linjer) if "ISIN" in l and "Symbol" in l)
    df = pd.read_csv(io.StringIO("\n".join(linjer[start:])), sep=";", dtype=str)
    df = df[df["ISIN"].astype(str).str.len() == 12].dropna(subset=["Symbol"])
    sym = df["Symbol"].astype(str).str.strip()
    ut = pd.DataFrame({
        "ticker": sym + suffiks,
        "navn": df["Name"].astype(str).str.strip() if "Name" in df else "",
        "isin": df["ISIN"].astype(str).str.strip(),
        "marked": mic,
    })
    ut = ut[sym.ne("") & sym.str.lower().ne("nan")]
    return ut.reset_index(drop=True)


def hent_fra_euronext(mics: dict[str, str]) -> pd.DataFrame:
    """Henter alle Euronext-lister i `mics` (MIC -> Yahoo-suffiks). Tom hvis ALT feiler."""
    from curl_cffi import requests  # importeres her så testene ikke trenger nett

    deler = []
    for mic, suffiks in mics.items():
        url = f"https://live.euronext.com/en/pd_es/data/stocks/download?mics={mic}"
        for forsok in range(3):
            try:
                r = requests.get(url, headers=_HEADERS, impersonate="chrome", timeout=30)
                r.raise_for_status()
                df = parse_euronext_csv(r.text, mic, suffiks)
                print(f"   Euronext {mic}: {len(df)} tickere")
                deler.append(df)
                break
            except Exception as feil:  # noqa: BLE001
                print(f"   Euronext {mic} feilet ({feil}), forsøk {forsok + 1}/3")
                time.sleep(3 * (forsok + 1))
    if not deler:
        return pd.DataFrame(columns=["ticker", "navn", "isin", "marked"])
    alle = pd.concat(deler, ignore_index=True)
    return alle.drop_duplicates("ticker").reset_index(drop=True)


_NASDAQ_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
    "Accept": "application/json, text/plain, */*",
    "Origin": "https://www.nasdaq.com",
    "Referer": "https://www.nasdaq.com/european-market-activity/shares",
}
# Rettigheter, preferanseaksjer, BTA/TO o.l. er ikke vanlige aksjer for oss
_NASDAQ_HOPP = re.compile(r"(\bPREF\b|\bBTA\b|\bBTU\b|\bTO\d*\b|\bTR\b|\bUR\b|\bSDB\b)")


def _finn_rader(obj):
    """Finner første liste av dicter med 'symbol' i et vilkårlig JSON-svar."""
    if isinstance(obj, list):
        if obj and isinstance(obj[0], dict) and "symbol" in obj[0]:
            return obj
        for x in obj:
            r = _finn_rader(x)
            if r:
                return r
    elif isinstance(obj, dict):
        for x in obj.values():
            r = _finn_rader(x)
            if r:
                return r
    return []


def nasdaq_til_yahoo(symbol: str, suffiks: str) -> str:
    """'VOLV B' -> 'VOLV-B.ST', 'ABB' -> 'ABB.ST' (Yahoo bruker bindestrek for klasse)."""
    return re.sub(r"[\s.]+", "-", symbol.strip().upper()) + suffiks


def parse_nasdaq_nordic(svar: dict, marked: str, suffiks: str,
                        valuta: str | None = "SEK") -> pd.DataFrame:
    rader = _finn_rader(svar)
    df = pd.DataFrame(rader)
    if df.empty:
        return pd.DataFrame(columns=["ticker", "navn", "isin", "marked"])
    if valuta and "currency" in df:
        df = df[df["currency"].astype(str).str.upper() == valuta]
    sym = df["symbol"].astype(str).str.strip()
    df = df[sym.ne("") & ~sym.str.upper().str.contains(_NASDAQ_HOPP)]
    ut = pd.DataFrame({
        "ticker": df["symbol"].map(lambda s: nasdaq_til_yahoo(s, suffiks)),
        "navn": df.get("fullName", df.get("name", "")).astype(str).str.strip(),
        "isin": df.get("isin", "").astype(str).str.strip(),
        "marked": marked,
    })
    return ut.drop_duplicates("ticker").reset_index(drop=True)


def hent_fra_nasdaq_nordic(marked: str, kategorier: dict[str, str], suffiks: str,
                           valuta: str | None = "SEK") -> pd.DataFrame:
    """Henter aksjelister fra Nasdaq Nordic (api.nasdaq.com) for ett land/marked.

    kategorier: Nasdaq-kategori -> markedskode i registeret, f.eks.
    {"MAIN_MARKET": "XSTO", "FIRST_NORTH": "FNSE"}. Tom hvis ALT feiler.
    """
    from curl_cffi import requests

    deler = []
    for kat, kode in kategorier.items():
        url = ("https://api.nasdaq.com/api/nordic/screener/shares"
               f"?category={kat}&tableonly=false&market={marked}")
        for forsok in range(3):
            try:
                r = requests.get(url, headers=_NASDAQ_HEADERS, impersonate="chrome", timeout=30)
                r.raise_for_status()
                df = parse_nasdaq_nordic(r.json(), kode, suffiks, valuta)
                print(f"   Nasdaq {marked} {kat}: {len(df)} tickere")
                if df.empty:
                    print(f"   (svar starter: {r.text[:400]!r})")
                    raise ValueError("ingen rader")
                deler.append(df)
                break
            except Exception as feil:  # noqa: BLE001
                print(f"   Nasdaq {marked} {kat} feilet ({feil}), forsøk {forsok + 1}/3")
                time.sleep(3 * (forsok + 1))
    if not deler:
        return pd.DataFrame(columns=["ticker", "navn", "isin", "marked"])
    alle = pd.concat(deler, ignore_index=True)
    return alle.drop_duplicates("ticker").reset_index(drop=True)


# Tickerkilder per børs. Ny børs med annen kilde: legg til en funksjon her.
KILDER = {"euronext": hent_fra_euronext, "nasdaq_nordic": hent_fra_nasdaq_nordic}


def hent_ferske(bors: konfig.Bors) -> pd.DataFrame:
    return KILDER[bors.tickerkilde](**bors.kilde_parametre)


def les_register(bors: konfig.Bors) -> pd.DataFrame:
    if bors.tickere.exists():
        df = pd.read_csv(bors.tickere, dtype=str, keep_default_na=False)
        df["aktiv"] = df["aktiv"].astype(int)
        return df[REGISTER_KOLONNER]
    return pd.DataFrame(columns=REGISTER_KOLONNER)


def lagre_register(bors: konfig.Bors, df: pd.DataFrame) -> None:
    bors.tickere.parent.mkdir(parents=True, exist_ok=True)
    df.sort_values("ticker").to_csv(bors.tickere, index=False)


def oppdater_register(register: pd.DataFrame, ferske: pd.DataFrame,
                      ekstra: list[str], utelukk: set[str], dag: str,
                      benchmark: str | None = None) -> tuple[pd.DataFrame, dict]:
    """Fletter fersk Euronext-liste + ekstra-tickere inn i registeret.

    Returnerer (nytt register, endringer). Hvis `ferske` er tom (Euronext nede)
    røres ikke aktiv-statusen til Euronext-tickere.
    """
    reg = register.set_index("ticker") if not register.empty else \
        pd.DataFrame(columns=REGISTER_KOLONNER).set_index("ticker")
    nye, avnoterte, gjenopptatt = [], [], []

    kilder = []
    if not ferske.empty:
        f = ferske.copy()
        if "kilde" not in f:
            f["kilde"] = "euronext"
        kilder.append(f)
    if ekstra:
        kilder.append(pd.DataFrame({"ticker": ekstra, "navn": "", "isin": "",
                                    "marked": "", "kilde": "ekstra"}))
    if benchmark and benchmark not in set(ekstra):
        kilder.append(pd.DataFrame({"ticker": [benchmark], "navn": ["indeks"],
                                    "isin": [""], "marked": ["INDEKS"], "kilde": ["indeks"]}))
    sett_na = pd.concat(kilder, ignore_index=True).drop_duplicates("ticker")
    sett_na = sett_na[~sett_na["ticker"].isin(utelukk)]

    for rad in sett_na.itertuples(index=False):
        t = rad.ticker
        if t in reg.index:
            if int(reg.at[t, "aktiv"]) == 0:
                gjenopptatt.append(t)
            reg.at[t, "aktiv"] = 1
            reg.at[t, "sist_sett"] = dag
            for felt in ("navn", "isin", "marked"):
                verdi = getattr(rad, felt)
                if verdi:
                    reg.at[t, felt] = verdi
            reg.at[t, "kilde"] = rad.kilde
        else:
            reg.loc[t] = {"navn": rad.navn, "isin": rad.isin, "marked": rad.marked,
                          "aktiv": 1, "kilde": rad.kilde, "forst_sett": dag, "sist_sett": dag}
            nye.append(t)

    # Avnotering: bare vurdert når vi faktisk fikk en fersk liste
    sett = set(sett_na["ticker"])
    for t in reg.index:
        kilde = reg.at[t, "kilde"]
        borte = t not in sett and int(reg.at[t, "aktiv"]) == 1
        if borte and (kilde != "euronext" or not ferske.empty):
            reg.at[t, "aktiv"] = 0
            avnoterte.append(t)
    for t in utelukk & set(reg.index):
        reg.at[t, "aktiv"] = 0

    reg = reg.reset_index().rename(columns={"index": "ticker"})
    reg["aktiv"] = reg["aktiv"].astype(int)
    return reg[REGISTER_KOLONNER], {"nye": sorted(nye), "avnoterte": sorted(avnoterte),
                                    "gjenopptatt": sorted(gjenopptatt)}
