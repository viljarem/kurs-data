# TradingView: Minervini Screener (Pine v6) · v1.0.2

`minervini_screener.pine` er én indikator som brukes både på chart og i **Pine Screener** (krever Premium).

## Bruk
1. Pine Editor → lim inn → *Lagre* → *Legg til chart* (sjekk at den kompilerer).
2. Stjernemerk scriptet (favoritt), åpne **Pine Screener**, velg watchlist med Oslo-aksjer, tidsramme **1D**, velg «MV Screener».
3. Filtrer på kolonnene under. Pine Screener regner bare på de siste 500 dagene – nok for SMA200 og 52 uker.

## Ferdige filtre (sett kolonnen = 1)
| Filter | Når | Hva den finner |
|---|---|---|
| **Intradag** | Mens børsen er åpen | Setup maks 3 % under pivot (GJETNING), ferskt brudd i dag eller i går, eller et VCP-kryss i dag der volumet ikke har nådd kravet ennå (kan bli signal før close). Kun likvide aksjer. |
| **Plan** | Før åpning / etter close | Alt du trenger for å planlegge dagen: alle setups (status 1), ferske kjøpssignaler (status 2) og åpne handler. Kun likvide aksjer. |
| **Følges** | Hele tiden | Åpne handler etter reglene: brudd er tatt, og verken stopp (Low ≤ stopp) eller close < SMA50 har slått inn. Se «Åpen handel % fra kjøp» og stopp-kolonnene. |

Tips: sorter Intradag-lista på «VCP % under pivot» / «40D % under motstand» (minst først), og Plan-lista på «TT score».

Kjøps- og exitreglene bak status 2 og «Følges» er backtestet (regelsett K1). Grensen 3 % for «nær pivot» i Intradag og 5 % for 40D-setup er gjetninger.

## Kolonner
De 10 første legges automatisk inn i Pine Screener. Resten legger du til selv (knappen øverst til høyre i tabellen).

| # | Kolonne | Betydning |
|---|---|---|
| 1 | Kurs | Siste kurs (live mens børsen er åpen) |
| 2 | Endring % i dag | Mot gårsdagens close |
| 3–5 | Intradag, Plan, Følges | Ferdige filtre, se over |
| 6 | VCP status | **0** ingen · **1** setup: gyldig VCP, kurs maks 12 % under pivot, TT ≥ 6/7 · **2** ferskt brudd = kjøpssignal (volum ≥ 1,4x, TT ≥ 6/7, likvid), maks 5 dager gammelt og maks 10 % over pivot · **3** svakt brudd: kryss over pivot som feiler volum/TT/likviditet, ikke signal · **4** forlenget: mer enn 10 % over pivot eller eldre enn 5 dager · **5** falt tilbake under pivot (innen 20 dager) |
| 7 | 40D status | **0** ingen · **1** setup: kurs maks 5 % under 40-dagers motstand, base ≤ 20 % dyp, Close > SMA50 > SMA200 · **2** ferskt brudd = kjøpssignal (volum ≥ 3x, close maks 3 % over pivot) · **4** forlenget · **5** falt under pivot. (3 brukes ikke for 40D.) |
| 8 | TT score | Minervini trend template, antall av 7 kriterier. 7 = full trend |
| 9–10 | VCP % under pivot, 40D % under motstand | Avstand til bruddnivået. Negativ = over |
| 11–12 | VCP/40D risiko % | Fra kjøp ved pivot ned til stopp. Posisjonsstørrelse = beløp du tåler å tape / risiko % |
| 13 | RS vektet avk. % | 0,4·3m + 0,2·6m + 0,2·9m + 0,2·12m. Sorter for å rangere mot børsen |
| 14 | Setup | 1 = 40D, 2 = VCP, 3 = begge |
| 15 | Likvid | Snitt omsetning 20 d ≥ 0,5 MNOK |
| 16 | Åpen handel % fra kjøp | Kurs mot kjøp (close på bruddagen). VCP vises hvis begge typer er åpne |
| 17–20 | VCP/40D pivot og stopp (kr) | Ved åpen handel: handelens nivåer. Ellers: pågående setup |
| ekstra | TT 7/7, 52u-avstander, omsetning, RVol, Live, K1–K7, VCP-detaljer, åpen handel per type, dager siden brudd | |

SMA-linjene vises ikke lenger som kolonner. På chartet er de av som standard (bruk grafindikatoren).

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
