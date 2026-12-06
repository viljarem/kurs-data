"""parametre.py – terskler backtesten bruker som utgangspunkt.

Kopiert fra Minervinis motor/konfig.py (5. des 2026) så kurs-data ikke er avhengig
av det repoet. Det er disse "dagens verdier" kalibreringen sammenligner mot.
"""

# ---------------------------------------------------------------------------
# Regelsett K1 – anbefalte verdier fra kalibreringen 2026-12-05 (se VERSJONER.md).
# Pine-scriptene v1.0.0 bruker disse som standard. Ny tuning = nytt regelsett
# (K2, ...) her, i VERSJONER.md og i begge Pine-filene samtidig.
# ---------------------------------------------------------------------------
REGELSETT = "K2"   # gjeldende (2026-12-06). K1 beholdes for sammenligning.
K1 = {
    "40D": {"lookback": 40, "volum_faktor": 3.0, "basedybde_maks": 0.20,
            "trend": "Close > SMA50 > SMA200", "maks_over_pivot": 0.03},
    "VCP": {"siste_kontraksjon_maks": 0.10, "tt_min": 6, "volum_faktor": 1.4},
    "felles": {"min_omsetning20": 500_000, "stopp_maks": 0.07, "exit": "close < SMA50"},
}

# Regelsett K2 – forenklet K1 (2026-12-06): samme trendkrav (TT >= 6) og samme
# «ikke jag»-grense (3 %) for begge typer; VCP-kravet til første kontraksjon er fjernet.
K2 = {
    "40D": {"lookback": 40, "volum_faktor": 3.0, "basedybde_maks": 0.20},
    "VCP": {"siste_kontraksjon_maks": 0.10, "volum_faktor": 1.4},
    "felles": {"tt_min": 6, "maks_over_pivot": 0.03, "min_omsetning20": 500_000,
               "stopp_maks": 0.07, "exit": "close < SMA50"},
}

# Utgangsverdier (Minervinis), det kalibreringen sammenligner mot:
OMSETNING_VINDU = 20
VINDU_52U = 252               # ~52 uker i handelsdager
SMA200_STIGNING_DAGER = 22    # SMA200 i dag sammenlignes med for 22 dager siden
RS_PERIODER = (63, 126, 189, 252)      # 3, 6, 9, 12 måneder målt i handelsdager
RS_VEKTER = (0.40, 0.20, 0.20, 0.20)
RS_MIN = 70                            # Minervinis fulle template krever RS >= 70
VCP_LOOKBACK = 120            # se på de siste ~120 dagene
VCP_MIN_DAGER = 15            # minst så mange dager for å prøve
VCP_SVING_VINDU = 5           # vindu for å finne lokale topper/bunner
VCP_STOY_GRENSE = 0.03        # ignorer kontraksjoner under 3 %
VCP_TOLERANSE = 1.15          # litt slingringsmonn på "stadig strammere"
VCP_MIN_KONTR = 2             # minst 2 kontraksjoner
VCP_MAKS_KONTR = 6            # maks 6 kontraksjoner
VCP_FORSTE_MAKS = 0.40        # dypeste (første) kontraksjon <= 40 %
VCP_SISTE_MAKS = 0.15         # strammeste (siste) kontraksjon <= 15 %
VCP_MAKS_UNDER_PIVOT = 0.12   # dagens kurs maks 12 % under pivot for å være "klar"
BRUDD_FERSK_DAGER = 5         # brudd regnes som "ferskt" i så mange dager
BRUDD_VOLUM_FAKTOR = 1.4      # volum >= 1.4x snittet av FORUTGÅENDE 50 dager = bekreftet
BRUDD_FORLENGET = 0.10        # mer enn 10 % over pivot = "forlenget" (ikke jag)
HIST_BRUDD_VINDU = 40         # historiske utbrudd: motstand = høyeste High siste ~8 uker
