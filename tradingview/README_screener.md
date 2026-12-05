# TradingView: Minervini Screener (Pine v6) · v1.0.1

`minervini_screener.pine` er én indikator som brukes både på chart og i **Pine Screener** (krever Premium).

## Bruk
1. Pine Editor → lim inn → *Lagre* → *Legg til chart* (sjekk at den kompilerer).
2. Stjernemerk scriptet (favoritt), åpne **Pine Screener**, velg watchlist med Oslo-aksjer, tidsramme **1D**, velg «MV Screener».
3. Filtrer på kolonnene under. Pine Screener regner bare på de siste 500 dagene – nok for SMA200 og 52 uker.

## Kolonner
De 10 første legges automatisk inn i Pine Screener (rekkefølgen under). Resten kan legges til manuelt.

| # | Kolonne | Betydning |
|---|---|---|
| 1 | TT score (0-7) | Minervini trend template. 7 = alle kriterier oppfylt |
| 2 | Setup | 1 = 40D, 2 = VCP, 3 = begge |
| 3–4 | VCP status, 40D status | 0 ingen · 1 setup · 2 ferskt brudd (kjøpssignal) · 3 svakt brudd, ikke signal · 4 forlenget · 5 falt under pivot |
| 5 | RS vektet avk. % | 0,4·3m + 0,2·6m + 0,2·9m + 0,2·12m. Sorter for å rangere mot børsen |
| 6 | Likvid | Snitt omsetning 20 d ≥ 0,5 MNOK |
| 7–8 | VCP % under pivot, 40D % under motstand | Hvor langt kursen er fra bruddnivået |
| 9–10 | VCP risiko %, 40D risiko % | Fra kjøp ved pivot ned til stopp. Bruk til posisjonsstørrelse: beløp du tåler å tape / risiko % |
| ekstra | VCP pivot (kr), VCP stopp (kr), 40D pivot (kr), 40D stopp (kr) | Ved åpen handel: handelens pivot og stopp. Ellers: pågående setup |
| ekstra | TT 7/7, K1–K7, 52u-avstander, omsetning, RVol, VCP-detaljer, dager siden brudd | |

Stopp = max(basebunn, pivot × 0,93), samme som backtesten (VCP: siste kontraksjons bunn).

Eksempelfiltre: *TT score = 7*, *Likvid = 1*, *VCP status = 1* (klare VCP-er i trend), eller *40D status = 2* (ferske 40D-signaler).

## Felles logikk med grafindikatoren
40D- og VCP-logikk, farger og statuskoder er de samme som i `breakout_40d_vcp.pine` (verifisert bar for bar mot `motor/vcp.py`). Markører/linjer er derfor **av** som standard her; bruk 40D/VCP-indikatoren på chartet, og denne til screening og trend template.

## Kalibrerte standardverdier (fra backtest-tråden, samme som grafindikatoren)
- 40D: volum ≥ 3,0x snitt 50 d, basedybde ≤ 20 %, Close > SMA50 > SMA200, signal bare hvis close ≤ 3 % over pivot.
- VCP: siste kontraksjon ≤ 10 %, trend template ≥ 6/7, volum ≥ 1,4x, stopp = siste kontraksjons bunn.
- Begge: omsetning 20 d ≥ 0,5 MNOK, stopp = max(basebunn, kjøp × 0,93), én åpen handel per type (exit ved Low ≤ stopp eller close < SMA50).

## Live-brudd i løpet av dagen
Mens børsen er åpen projiseres dagens volum (volum så langt / normal andel handlet på klokkeslettet, fra 5-min-data). Samme metode som grafindikatoren. Kolonnen «Live – ubekreftet» = 1 betyr at status kan endre seg før close. Ingen signal de første 30 min (GJETNING).

## Antakelser (ikke testet)
- 40D-setup: kurs maks 5 % under motstand.
- Brudd-status vises i 20 dager.
- Python-RS er persentil (1–99), her rå vektet avkastning.
