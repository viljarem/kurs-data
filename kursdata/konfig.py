"""konfig.py – alle innstillinger og terskler samlet ett sted.

Repoet er laget for flere børser. Hver børs har sin egen mappe under data/:
    data/oslo/priser/2026-12.parquet   kurser, én fil per måned
    data/oslo/tickere.csv              tickerregister (aktive + avnoterte)
    data/oslo/ekstra.txt               egne ekstra tickere
    data/oslo/utelukk.txt              tickere som aldri skal hentes
    data/oslo/status.json              oppsummering av siste kjøring
    data/oslo/kvalitet_logg.csv        alt som er fjernet/rettet, med dato
Ny børs = ny oppføring i BORSER (+ evt. ny tickerkilde i univers.py).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

ROT = Path(__file__).resolve().parent.parent
DATA = ROT / "data"


@dataclass(frozen=True)
class Bors:
    kode: str                      # mappenavn og CLI-navn, f.eks. "oslo"
    navn: str
    tidssone: str
    stenger: str                   # lokal tid da dagens bar regnes som endelig
    kjor_fra: str                  # roboten starter tidligst da (lokal tid)
    tickerkilde: str               # nøkkel i univers.KILDER
    kilde_parametre: dict = field(default_factory=dict)
    benchmark: str | None = None   # indeks som lagres som vanlig ticker

    @property
    def mappe(self) -> Path:
        return DATA / self.kode

    @property
    def priser(self) -> Path:
        return self.mappe / "priser"

    tickere = property(lambda s: s.mappe / "tickere.csv")
    ekstra = property(lambda s: s.mappe / "ekstra.txt")
    utelukk = property(lambda s: s.mappe / "utelukk.txt")
    status = property(lambda s: s.mappe / "status.json")
    logg = property(lambda s: s.mappe / "kvalitet_logg.csv")


OSLO = Bors(
    kode="oslo",
    navn="Oslo Børs",
    tidssone="Europe/Oslo",
    # Handel stenger 16:20, sluttauksjon ferdig ~16:25. Litt slingringsmonn.
    stenger="16:45",
    kjor_fra="17:15",
    tickerkilde="euronext",
    # Oslo Børs + Euronext Expand + Euronext Growth – alle .OL hos Yahoo
    kilde_parametre={"mics": {"XOSL": ".OL", "XOAS": ".OL", "MERK": ".OL"}},
    benchmark="OSEBX.OL",
)

STOCKHOLM = Bors(
    kode="stockholm",
    navn="Nasdaq Stockholm",
    tidssone="Europe/Stockholm",
    # Handel stenger 17:30, sluttauksjon ferdig ~17:35.
    stenger="17:50",
    kjor_fra="18:15",
    tickerkilde="nasdaq_nordic",
    # Hovedlista + First North Sweden, kun aksjer handlet i SEK. Yahoo-suffiks .ST
    kilde_parametre={"marked": "STO", "suffiks": ".ST",
                     "kategorier": {"MAIN_MARKET": "XSTO", "FIRST_NORTH": "FNSE"}},
    benchmark="^OMXSPI",
)

BORSER = {b.kode: b for b in [OSLO, STOCKHOLM]}

# ---------------------------------------------------------------------------
# Henting
# ---------------------------------------------------------------------------
HISTORIKK = "10y"          # full historikk for nye tickere
OPPDATERING = "1mo"        # vindu for daglig oppdatering (overlapp gir kontroll)
BUNT = 40                  # tickere per Yahoo-kall

# ---------------------------------------------------------------------------
# Kvalitet (kalibrert mot Minervinis-dataene 2016–2026, se README)
# ---------------------------------------------------------------------------
# Dekning: andel "levende" tickere (handlet siste 5 dager) med bar for siste
# handelsdag. 2017–2026: median 100 %, 1-persentil 99,3 %, laveste 87 %.
# Under MIN_DEKNING avbrytes kjøringen uten å skrive (Yahoo-trøbbel).
# Under MAL_DEKNING lagres data, men kjøringen regnes ikke som komplett og
# roboten prøver igjen ved neste backup-tidspunkt samme kveld (Yahoo henger
# ofte etter for noen tickere rett etter børsslutt: 4. des 2026 manglet 8 %
# kl. 17).
MIN_DEKNING = 0.80
MAL_DEKNING = 0.98
# "Bad tick": hopp på >= +50 % eller <= -33 % som reverserer til innenfor 10 % av
# forrige close neste dag. Fanger f.eks. CRNA 27x (2023) og IDEX 3,9x (2024).
SPIKE_OPP = 0.50
SPIKE_NED = -1 / 3
SPIKE_REVERS = 0.10
# Overlappkontroll: avviker lagret close fra ny close med mer enn dette på
# overlappende dager, har Yahoo justert historikken (splitt, spleis, rettelse)
# og hele tickerens historikk hentes på nytt.
MAX_OVERLAPP_AVVIK = 0.005
# Aktive tickere uten ny bar på så mange handelsdager flagges som "stille"
STILLE_DAGER = 5
