# Porteføljebacktest: K2-signaler med ekte kostnader og 20 000 kr

Kalibreringen i `backtest/` måler snitt-R **per signal** med 0,3 % kostnad. Det sier ikke
hva en konto på 20 000 kr faktisk ville tjent, der kapitalen er begrenset (få posisjoner
samtidig) og minstekurtasjen er 29 kr per handel. Denne mappa simulerer akkurat det.

    python -m backtest.portefolje.kjor     # K2 med exit < SMA50, ulike porteføljeoppsett
    python -m backtest.portefolje.kjor2    # sammenligning av exit-regler (SMA50 / SMA150 / EMA21) + OSEBX
    python -m backtest.portefolje.robust   # Monte Carlo: 25 % av signalene droppet tilfeldig, 120 ganger (~4 min)

## Antakelser
- Signaler: K2 (40D + VCP) som i `kjor_kalibrering.py`, utbyttejusterte kurser fra kurs-data, 2017-06 → 2026-12.
- Kjøp på åpning dagen etter signal. Stopp = basebunn, maks 7 % under kjøp. Exit = stopp eller close under valgt snitt (salg neste åpning).
- Kostnad per side: max(29 kr, 0,15 %) + 0,2 % spread/slippage.
- Størrelse: risiko % av egenkapital / (kjøp − stopp), maks vekt per posisjon, min 3 000 kr per posisjon.
- Flere signaler samme dag: høyest RS først.

## Hovedfunn (18. des 2026)

| Oppsett | 2017–22 | 2023–26 | Hele perioden | MaxDD (hele) | Kost/år |
|---|---|---|---|---|---|
| K2, exit < SMA50, 5 pos | 0 % (median MC) | 15 % | 5 % | −34 % | ~2 000 kr |
| **K2, exit < SMA150, 5 pos, 1,5 % risiko** | **13 %** | **28 %** | **19 %** | **−27 %** | ~1 300 kr |
| K2, exit < SMA200, 5 pos, 1,5 % risiko | 12,5 % | 25 % | 18 % | −27 % | – |
| OSEBX (totalavkastning) | 9,6 % | 15 % | 11,9 % | −33 % | 0 |

Tallene for SMA50/150/200 er medianer fra Monte Carlo-kjøringen (`robust.py`). For SMA150 med 5 posisjoner lå
10-persentilen på 11,7 % i året, og 94 % av kjøringene slo 10 % i året.

**Tolkning**
1. K2-signalene har en reell fordel, men med exit under SMA50 spiser kurtasjen nesten alt ved 20 000 kr.
2. Å la vinnerne løpe (exit under SMA150/200) halverer antall handler, holder kostnadene nede og gir
   omtrent dobbel avkastning. SMA150 og SMA200 gir nesten like resultater, så det er et platå og ikke et
   tilfeldig toppunkt.
3. Færre, større posisjoner (2–3 stk.) var *ikke* bedre: for lite spredning gjør resultatet avhengig av flaks.
4. Største fall (−27 % median) er over målet på 20 %. Det må løses med risikostyring, ikke flere filtre.

## Forbehold (viktig)
- K2-tersklene er kalibrert på de samme dataene (2017–2026). Exit-regelen er valgt etter å ha sett resultatene.
  Alt er derfor optimistisk til det er testet fremover (papirhandel).
- Overlevelsesskjevhet: kurs-data beholder avnoterte tickere først fra des. 2026. Selskaper som er tatt av
  børs før det, mangler, så taperne er underrepresentert.
- Bare ~9,5 år og ett marked, med en sterk periode 2023–26.
- Slippage på 0,2 % per side er et anslag. Ved 0,5 % faller avkastningen merkbart, men er fortsatt positiv.
