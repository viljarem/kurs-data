# Modell M1: walk-forward-testet utbruddsmodell (18. des 2026)

## Regler for 2027 (Oslo Børs, ASK)
Valgt av walk-forward med alle data til og med 2026. Velges på nytt hvert årsskifte med `walkforward.py`.

| Del | Regel |
|---|---|
| Univers | Oslo Børs, Expand og Growth. Omsetning 20 d ≥ 500 000 kr |
| Kjøpssignal A (40D) | Close bryter over høyeste High siste 40 dager. Volum ≥ 2,0 × snitt 50 d. Basedybde ≤ 20 %. Close maks 3 % over pivot. Trend template ≥ 6/7 |
| Kjøpssignal B (VCP) | Siste kontraksjon ≤ 10 %. Volum ≥ 1,4 ×. Close maks 3 % over pivot. Trend template ≥ 6/7 |
| Kjøp | Åpning dagen etter signal. Flere signaler samme dag: høyest RS først |
| Stopp | Basebunn (VCP: siste kontraksjons bunn), maks 7 % under kjøp |
| Salg | Stopp treffes, eller close under **SMA100** → selg neste åpning |
| Størrelse | Risiko 1,5 % av konto per handel, maks 30 % i én aksje, min 3 000 kr, **maks 6 posisjoner** |
| Ledig kontant | Står i OSEBX-indeksfond (ingen kurtasje) og selges ved behov |

## Walk-forward-resultat (ren out-of-sample, én sammenhengende konto fra 20 000 kr)
Hvert år er parametrene valgt kun fra årene før. 192 kombinasjoner vurdert hvert år.

| | Periode | CAGR | Monte Carlo median (p10) | MaxDD | 20 000 → | Indeksfond samme periode |
|---|---|---|---|---|---|---|
| Oslo | 2020–2026 | 39 % | 33 % (27 %) | −30 % | 201 600 | 11,8 % |
| Stockholm | 2019–2026 | 20 % | 16 % (12 %) | −35 % | 87 400 | 12,5 % (OMXS30 ~10 %) |

Oslo år for år: 17 %, 71 %, 27 %, 48 %, 33 %, 25 %, 60 %. Stockholm: 30 %, 23 %, 27 %, −15 %, 11 %, 43 %, 31 %, 21 %.

Det samme mønsteret ble valgt i begge markeder: salg under SMA50 er klart dårligst, lange trendexits (SMA100–200) best,
begge signaltyper sammen best, og fond for ledig kontant bedre.

## Hvor mye kan vi stole på dette?
- **Stockholm er det ærligste tallet** (~16–20 %/år): grunnreglene (40-dagers base, 20 % dybde, 3 % over pivot, VCP ≤ 10 %)
  ble laget på Oslo-data, så Oslo-walk-forwarden er delvis forurenset. Planlegg etter **15–20 %/år**, ikke 39 %.
- Overlevelsesskjevhet i begge markeder (avnoterte aksjer mangler) trekker tallene opp.
- **Fall på 30–35 % har skjedd i testen og vil skje igjen.** Målet om maks −20 % nås ikke med denne modellen ved 20 000 kr.
- Bare 6–8 testår. 2022 i Stockholm (−15 %) viser hvordan et dårlig år ser ut.

## Filer
`walkforward.py` (parametervalg per år), `wf_ekte.py` (én ekte konto), `resultater/` (valg per år, kurver, handler).
