"""oppdater.py – den daglige jobben for én børs.

    python -m kursdata.oppdater oslo              # vanlig daglig kjøring
    python -m kursdata.oppdater oslo --full EQNR.OL NHY.OL   # hent hele historikken på nytt
    python -m kursdata.oppdater oslo --full alle             # ... for alle tickere
    python -m kursdata.oppdater oslo --uten-univers          # ikke spør Euronext

Steg:
  1. Oppdater tickerregisteret (nye noteringer inn, avnoterte merkes aktiv=0).
  2. Nye tickere: hent 10 års historikk. Kjente: hent siste måned.
  3. Kvalitetssjekk: ugyldige rader, OHLC-feil, bad ticks, ufullstendig dagsbar.
  4. Overlappkontroll: har Yahoo endret gammel historikk (splitt o.l.)?
     Da hentes hele historikken for den tickeren på nytt.
  5. Dekningssjekk: har nok tickere fått dagens bar? Hvis ikke avbrytes det
     UTEN å skrive noe (exit-kode 1), så dårlige data aldri havner i repoet.
  6. Skriv endrede månedsfiler, register, status.json og kvalitetslogg.
"""
from __future__ import annotations

import argparse
import json
import sys

import pandas as pd

from . import __version__, konfig, kvalitet, lager, univers, yahoo


def _skriv_logg(bors: konfig.Bors, hendelser: list[dict], kjort: str) -> None:
    if not hendelser:
        return
    df = pd.DataFrame(hendelser)
    df.insert(0, "kjort", kjort)
    ny_fil = not bors.logg.exists()
    df.to_csv(bors.logg, mode="a", header=ny_fil, index=False)


def kjor(bors: konfig.Bors, full: list[str] | None = None, uten_univers: bool = False,
         naa: pd.Timestamp | None = None) -> dict:
    naa = naa or pd.Timestamp.now(tz=bors.tidssone).tz_localize(None)
    dag = str(naa.date())
    hendelser: list[dict] = []
    bors.mappe.mkdir(parents=True, exist_ok=True)

    # 1. Tickerregister ------------------------------------------------------
    print(f"[{bors.navn}] Oppdaterer tickerregister ...")
    ferske = pd.DataFrame() if uten_univers else univers.hent_ferske(bors)
    if ferske.empty and not uten_univers:
        print("   ADVARSEL: fikk ingen tickerliste, bruker lagret register uendret")
    reg, endr = univers.oppdater_register(
        univers.les_register(bors), ferske, univers.les_ekstra(bors),
        univers.les_utelukk(bors), dag, bors.benchmark)
    for t in endr["nye"]:
        hendelser.append({"ticker": t, "dato": dag, "type": "ny_ticker", "detalj": ""})
    for t in endr["avnoterte"]:
        hendelser.append({"ticker": t, "dato": dag, "type": "avnotert", "detalj": "beholdes med aktiv=0"})
    aktive = sorted(reg.loc[reg["aktiv"] == 1, "ticker"])

    # 2. Henting ---------------------------------------------------------------
    gammel = lager.les_priser(bors)
    kjente = set(gammel["Ticker"]) if not gammel.empty else set()
    full = set(full or [])
    if "ALLE" in full:
        full = set(aktive)
    full_sett = full | {t for t in aktive if t not in kjente}
    korte = [t for t in aktive if t not in full_sett]

    print(f"   {len(korte)} kjente (siste {konfig.OPPDATERING}), {len(full_sett)} full historikk")
    ny_kort, h = kvalitet.grunnrens(yahoo.hent(korte, konfig.OPPDATERING, konfig.BUNT), naa, bors.stenger)
    hendelser += h

    # 4. Overlappkontroll (før full henting, så vi kan hente alt i én runde)
    avvik = kvalitet.overlapp_avvik(gammel, ny_kort)
    for t, a in avvik.items():
        hendelser.append({"ticker": t, "dato": dag, "type": "historikk_endret",
                          "detalj": f"maks avvik {a:.2%}, henter alt på nytt"})
    full_sett |= set(avvik)

    ny_full = yahoo.tom()
    if full_sett:
        ny_full, h = kvalitet.grunnrens(
            yahoo.hent(sorted(full_sett), konfig.HISTORIKK, konfig.BUNT), naa, bors.stenger)
        hendelser += h
    mangler = sorted(full_sett - set(ny_full["Ticker"]))
    for t in mangler:
        hendelser.append({"ticker": t, "dato": dag, "type": "ingen_data_yahoo", "detalj": ""})

    ny_kort = kvalitet.stabiliser_utbytte(gammel, ny_kort)

    # Flett: tickere som hentes fullt erstatter all gammel historikk
    if ny_kort.empty and ny_full.empty:
        raise SystemExit("FEIL: Yahoo returnerte ingen data i det hele tatt – avbryter uten å skrive.")
    behold = gammel[~gammel["Ticker"].isin(set(ny_full["Ticker"]))] if not gammel.empty else gammel
    alt = pd.concat([d for d in (behold, ny_full, ny_kort) if not d.empty], ignore_index=True)
    alt = alt.sort_values(["Ticker", "Date"]).drop_duplicates(["Ticker", "Date"], keep="last")

    # 5. Dekningssjekk -----------------------------------------------------------
    siste_dag = pd.concat([ny_kort["Date"], ny_full["Date"]]).max()
    dekn, uten_bar = kvalitet.dekning(alt, siste_dag, aktive)
    print(f"   Siste handelsdag {siste_dag.date()}, dekning {dekn:.1%} "
          f"({len(uten_bar)} levende tickere mangler bar)")
    if dekn < konfig.MIN_DEKNING:
        raise SystemExit(f"FEIL: dekning {dekn:.1%} < {konfig.MIN_DEKNING:.0%} – "
                         "trolig Yahoo-problem. Avbryter uten å skrive.")

    # 3. Bad ticks (på hele serien, så også gårsdagens spike fanges når i dag reverserer)
    alt, h = kvalitet.fjern_spikes(alt)
    hendelser += h

    # 6. Skriv -------------------------------------------------------------------
    endret = lager.skriv_priser(bors, alt)
    univers.lagre_register(bors, reg)
    stille = kvalitet.stille_tickere(alt, aktive, siste_dag)
    status = {
        "bors": bors.navn,
        "kursdata_versjon": __version__,
        "kjort": naa.strftime("%Y-%m-%d %H:%M"),
        "kjoredato": dag,
        "siste_handelsdag": str(siste_dag.date()),
        "dekning": round(dekn, 4),
        "komplett": dekn >= konfig.MAL_DEKNING,
        "mangler_bar_siste_dag": uten_bar,
        "tickere_aktive": len(aktive),
        "tickere_avnoterte": int((reg["aktiv"] == 0).sum()),
        "tickere_med_data": int(alt["Ticker"].nunique()),
        "rader": int(len(alt)),
        "forste_dato": str(alt["Date"].min().date()),
        "nye_tickere": endr["nye"],
        "avnoterte": endr["avnoterte"],
        "historikk_hentet_paa_nytt": sorted(avvik),
        "ingen_data_yahoo": mangler,
        "stille_tickere": stille,
        "spikes_fjernet": sum(1 for x in hendelser if x["type"] == "spike_fjernet"),
        "ohlc_rettet": sum(1 for x in hendelser if x["type"] == "ohlc_rettet"),
        "utbytte_close_rettet": sum(1 for x in hendelser if x["type"] == "utbytte_close_rettet"),
        "endrede_maaneder": endret,
    }
    bors.status.write_text(json.dumps(status, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    _skriv_logg(bors, hendelser, naa.strftime("%Y-%m-%d %H:%M"))
    print(json.dumps(status, ensure_ascii=False, indent=2))
    return status


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("bors", choices=sorted(konfig.BORSER))
    p.add_argument("--full", nargs="*", default=[], help="tickere som skal hentes fullt på nytt")
    p.add_argument("--uten-univers", action="store_true", help="ikke hent fersk tickerliste")
    a = p.parse_args(argv)
    kjor(konfig.BORSER[a.bors], full=[t.upper() for t in a.full], uten_univers=a.uten_univers)
    return 0


if __name__ == "__main__":
    sys.exit(main())
