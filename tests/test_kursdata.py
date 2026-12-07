"""Tester uten nett: Yahoo og Euronext erstattes med syntetiske data."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from kursdata import konfig, kvalitet, lager, oppdater, univers, yahoo


def lag_serie(ticker, start="2026-10-01", n=40, pris=100.0, seed=0):
    dager = pd.bdate_range(start, periods=n)
    rng = np.random.default_rng(seed)
    close = pris * np.cumprod(1 + rng.normal(0, 0.01, n))
    return pd.DataFrame({"Date": dager, "Ticker": ticker, "Open": close, "High": close * 1.01,
                         "Low": close * 0.99, "Close": close, "Volume": 1000.0,
                         "Dividends": 0.0, "Splits": 0.0})


# --- kvalitet ------------------------------------------------------------------
def test_grunnrens_fjerner_ugyldig_helg_og_ufullstendig_dag():
    df = lag_serie("A", n=5)
    df.loc[1, "Close"] = 0
    helg = df.iloc[[0]].assign(Date=pd.Timestamp("2026-10-04"))  # søndag
    df = pd.concat([df, helg])
    df.loc[2, "High"] = 1  # High lavere enn Close -> rettes
    naa = pd.Timestamp(f"{df['Date'].max().date()} 15:00")  # før stengetid
    ut, h = kvalitet.grunnrens(df, naa, "16:45")
    assert len(ut) == 3  # 5 - ugyldig - dagens ufullstendige (helg også borte)
    assert (ut["High"] >= ut[["Open", "Close", "Low"]].max(axis=1)).all()
    typer = {x["type"] for x in h}
    assert {"helgedato_fjernet", "ohlc_rettet"} <= typer


def test_dagens_bar_beholdes_etter_stengetid():
    df = lag_serie("A", n=5)
    naa = pd.Timestamp(f"{df['Date'].max().date()} 17:30")
    ut, _ = kvalitet.grunnrens(df, naa, "16:45")
    assert len(ut) == 5


def test_spike_som_reverserer_fjernes_men_ekte_hopp_beholdes():
    df = lag_serie("A", n=10)
    df.loc[4, "Close"] = df.loc[3, "Close"] * 27       # CRNA-lignende feil
    ekte = lag_serie("B", n=10)
    ekte.loc[5:, "Close"] *= 1.8                        # varig hopp (oppkjøp e.l.)
    ut, h = kvalitet.fjern_spikes(pd.concat([df, ekte]))
    assert len(ut) == 19
    assert [x["ticker"] for x in h] == ["A"]


def test_overlapp_avvik_oppdager_splitt():
    g = lag_serie("A", n=20)
    n = g.copy()
    n[["Open", "High", "Low", "Close"]] /= 10           # 10:1-splitt justerer historikken
    ok = lag_serie("B", n=20)
    assert kvalitet.overlapp_avvik(pd.concat([g, ok]), pd.concat([n, ok])) .keys() == {"A"}


def test_overlapp_godtar_rettet_siste_dag():
    g = lag_serie("A", n=20)
    n = g.copy()
    n.loc[19, "Close"] *= 1.02
    assert kvalitet.overlapp_avvik(g, n) == {}


# --- lager -------------------------------------------------------------------------
def test_utbyttejustering_som_yahoo():
    df = lag_serie("A", n=4, pris=100)
    df["Close"] = [100.0, 100.0, 95.0, 95.0]
    df.loc[2, "Dividends"] = 5.0                         # ex-dato dag 3
    j = lager.utbyttejuster(df)
    assert j["Close"].tolist() == pytest.approx([95.0, 95.0, 95.0, 95.0])


def test_skriv_og_les_per_maaned(tmp_path):
    df = pd.concat([lag_serie("A", "2026-10-20", 20), lag_serie("B", "2026-10-20", 20)])
    endret = lager.skriv_priser(tmp_path, df)
    assert endret == ["2026-10", "2026-11"]
    assert lager.skriv_priser(tmp_path, df) == []        # uendret -> ingen skriving
    ut = lager.les_priser(tmp_path, tickere=["A"])
    assert len(ut) == 20 and set(ut["Ticker"]) == {"A"}


# --- univers -----------------------------------------------------------------------
def test_euronext_csv_parsing():
    tekst = ("﻿Name;ISIN;Symbol;Market;Trading Currency\n"
             "European Equities;;;;\n"
             "EQUINOR;NO0010096985;EQNR;Oslo Børs;NOK\n"
             "NORSK HYDRO;NO0005052605;NHY;Oslo Børs;NOK\n")
    df = univers.parse_euronext_csv(tekst, "XOSL", ".OL")
    assert df["ticker"].tolist() == ["EQNR.OL", "NHY.OL"]


def test_register_nye_avnoterte_og_euronext_nede():
    ferske = pd.DataFrame({"ticker": ["A.OL", "B.OL"], "navn": ["A", "B"],
                           "isin": ["NO0000000001", "NO0000000002"], "marked": "XOSL"})
    reg, e = univers.oppdater_register(pd.DataFrame(columns=univers.REGISTER_KOLONNER),
                                       ferske, [], set(), "2026-12-01", "OSEBX.OL")
    assert set(e["nye"]) == {"A.OL", "B.OL", "OSEBX.OL"}
    reg, e = univers.oppdater_register(reg, ferske.iloc[[0]], [], set(), "2026-12-02", "OSEBX.OL")
    assert e["avnoterte"] == ["B.OL"]
    assert reg.set_index("ticker").at["B.OL", "aktiv"] == 0   # beholdes, ikke slettes
    # Euronext nede: ingen endring i aktiv-status
    reg2, e = univers.oppdater_register(reg, pd.DataFrame(), [], set(), "2026-12-03", "OSEBX.OL")
    assert e["avnoterte"] == [] and reg2.set_index("ticker").at["A.OL", "aktiv"] == 1


# --- hele jobben -------------------------------------------------------------------
@pytest.fixture
def falsk_verden(tmp_path, monkeypatch):
    monkeypatch.setattr(konfig, "DATA", tmp_path)
    kilde = {t: lag_serie(t, "2026-09-01", 70, seed=i) for i, t in
             enumerate(["A.OL", "B.OL", "C.OL", "OSEBX.OL"])}
    tilstand = {"liste": ["A.OL", "B.OL", "C.OL"], "kilde": kilde}

    def falsk_univers(bors):
        lst = tilstand["liste"]
        return pd.DataFrame({"ticker": lst, "navn": lst, "isin": "NO0000000000", "marked": "XOSL"})

    def falsk_hent(tickere, periode, bunt=40):
        d = [tilstand["kilde"][t] for t in tickere if t in tilstand["kilde"]]
        if not d:
            return yahoo.tom()
        df = pd.concat(d)
        if periode == konfig.OPPDATERING:
            df = df[df["Date"] >= df["Date"].max() - pd.Timedelta(days=30)]
        return df

    monkeypatch.setattr(univers, "hent_ferske", falsk_univers)
    monkeypatch.setattr(yahoo, "hent", falsk_hent)
    return tilstand


def test_hele_kjoringen(falsk_verden):
    bors = konfig.OSLO
    siste = falsk_verden["kilde"]["A.OL"]["Date"].max()
    naa = pd.Timestamp(f"{siste.date()} 17:30")
    s = oppdater.kjor(bors, naa=naa)
    assert s["tickere_med_data"] == 4 and s["dekning"] == 1.0
    assert s["siste_handelsdag"] == str(siste.date())

    # Neste dag: splitt i B (Yahoo justerer historikken) + ny ticker D uten data
    kilde = falsk_verden["kilde"]
    for t in kilde:
        ny = lag_serie(t, siste + pd.offsets.BDay(1), 1, pris=float(kilde[t]["Close"].iloc[-1]))
        kilde[t] = pd.concat([kilde[t], ny], ignore_index=True)
    kilde["B.OL"][["Open", "High", "Low", "Close"]] /= 2
    falsk_verden["liste"] = ["A.OL", "B.OL", "C.OL", "D.OL"]
    s = oppdater.kjor(bors, naa=naa + pd.offsets.BDay(1))
    assert s["historikk_hentet_paa_nytt"] == ["B.OL"]
    assert s["ingen_data_yahoo"] == ["D.OL"]
    b = lager.les_priser(bors, tickere=["B.OL"])
    assert b["Close"].tolist() == pytest.approx(kilde["B.OL"]["Close"].tolist())


def test_lav_dekning_avbryter_uten_aa_skrive(falsk_verden):
    bors = konfig.OSLO
    siste = falsk_verden["kilde"]["A.OL"]["Date"].max()
    oppdater.kjor(bors, naa=pd.Timestamp(f"{siste.date()} 17:30"))
    for t in ["A.OL", "B.OL", "C.OL"]:      # bare indeksen får ny dag
        falsk_verden["kilde"].pop(t)
    k = falsk_verden["kilde"]["OSEBX.OL"]
    falsk_verden["kilde"]["OSEBX.OL"] = pd.concat(
        [k, lag_serie("OSEBX.OL", siste + pd.offsets.BDay(1), 1)], ignore_index=True)
    for_ = bors.status.read_text()
    with pytest.raises(SystemExit):
        oppdater.kjor(bors, naa=pd.Timestamp(f"{siste.date()} 17:30") + pd.offsets.BDay(1))
    assert bors.status.read_text() == for_


def test_vakt(tmp_path, monkeypatch):
    from kursdata import vakt
    monkeypatch.setattr(konfig, "DATA", tmp_path)
    b = konfig.OSLO
    assert not vakt.skal_kjore(b, pd.Timestamp("2026-12-07 16:50"))[0]   # mandag, for tidlig
    assert not vakt.skal_kjore(b, pd.Timestamp("2026-12-05 18:00"))[0]   # lørdag
    assert vakt.skal_kjore(b, pd.Timestamp("2026-12-07 17:40"))[0]
    b.mappe.mkdir(parents=True)
    b.status.write_text('{"kjoredato": "2026-12-07", "komplett": false}')
    assert vakt.skal_kjore(b, pd.Timestamp("2026-12-07 18:40"))[0]       # ufullstendig -> prøv igjen
    b.status.write_text('{"kjoredato": "2026-12-07", "komplett": true}')
    assert not vakt.skal_kjore(b, pd.Timestamp("2026-12-07 19:40"))[0]


def test_close_dagen_for_ex_dato_rettes():
    # 2020.OL rundt 15.04.2024 slik Yahoo leverer det
    df = pd.DataFrame({"Date": pd.to_datetime(["2024-04-12", "2024-04-15", "2024-04-16"]),
                       "Ticker": "2020.OL", "Open": [169.0, 171.0, 151.9],
                       "High": [170.9, 173.2, 151.9], "Low": [165.2, 167.4, 146.2],
                       "Close": [170.0, 152.2, 148.0], "Volume": 1.0,
                       "Dividends": [0, 0, 17.74069], "Splits": 0.0})
    ut, h = kvalitet.grunnrens(df, pd.Timestamp("2024-04-17 18:00"))
    assert ut["Close"].tolist() == pytest.approx([170.0, 169.94069, 148.0])
    assert [x["type"] for x in h] == ["utbytte_close_rettet"]


def test_nasdaq_nordic_parsing():
    svar = {"data": {"instrumentListing": {"rows": [
        {"symbol": "VOLV B", "fullName": "Volvo, AB ser. B", "isin": "SE0000115446", "currency": "SEK"},
        {"symbol": "ABB", "fullName": "ABB Ltd", "isin": "CH0012221716", "currency": "SEK"},
        {"symbol": "SBB D", "fullName": "SBB D", "isin": "SE0", "currency": "SEK"},
        {"symbol": "XYZ PREF", "fullName": "Pref", "isin": "SE1", "currency": "SEK"},
        {"symbol": "EURO", "fullName": "Euro-aksje", "isin": "SE2", "currency": "EUR"},
    ]}}}
    df = univers.parse_nasdaq_nordic(svar, "XSTO", ".ST")
    assert list(df["ticker"]) == ["VOLV-B.ST", "ABB.ST", "SBB-D.ST"]
    assert (df["marked"] == "XSTO").all()
