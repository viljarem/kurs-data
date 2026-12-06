# kurs-data

Daglige kurser (OHLCV) per børs, hentet automatisk fra Yahoo Finance etter
børsslutt av GitHub Actions og lagret i dette repoet. Første børs er Oslo Børs
(Oslo Børs + Euronext Expand + Euronext Growth). Data brukes av backtest,
screening og daglig rapport.

## Bruk

```python
from kursdata import les_priser

df = les_priser("oslo")                     # alle tickere, ~10 år
df = les_priser("oslo", fra="2020-01-01", tickere=["EQNR.OL", "NHY.OL"])
df = les_priser("oslo", justert=True)       # også utbyttejustert
```

Formatet er langt: én rad per `Date, Ticker` med `Open, High, Low, Close,
Volume, Dividends, Splits`. Samme form som `data/priser.parquet` i Minervinis,
pluss utbytte og splitt.

**Prisjustering.** Lagrede priser er kun splittjustert, ikke utbyttejustert.
Det er det samme som TradingView viser som standard, så pivoter og brudd i
Python stemmer med det du ser på grafen. `justert=True` gir utbyttejusterte
priser (som Yahoo `auto_adjust` og Minervinis), regnet ut fra `Dividends`.

## Daglig rapport

Etter hver vellykket datahenting lager Actions `rapporter/YYYY-MM-DD.md` (lesbar)
og `rapporter/YYYY-MM-DD.csv` (én rad per kandidat) med gjeldende regelsett (K2) på ujusterte
kurser: kjøpbare ferske brudd, salgssignaler, åpne posisjoner og vaktliste.
Kjør manuelt med `python -m backtest.daglig_rapport rapporter`.

## Mapper

```
data/oslo/priser/2026-12.parquet   kurser, én fil per måned
data/oslo/tickere.csv              tickerregister: navn, ISIN, marked, aktiv, først/sist sett
data/oslo/ekstra.txt               egne ekstra tickere
data/oslo/utelukk.txt              tickere som aldri hentes
data/oslo/status.json              oppsummering av siste kjøring
data/oslo/kvalitet_logg.csv        alt som er fjernet eller rettet, med dato og grunn
```

Én fil per måned gjør at roboten bare skriver inneværende måned hver dag, så
repoet vokser med noen hundre kB om dagen i stedet for 15+ MB.

## Daglig jobb

`.github/workflows/daglig.yml` kjører hverdager. Første forsøk ca. 17:40 norsk
tid, deretter backup hver time til ca. 22:40. Vakta (`kursdata/vakt.py`)
stopper videre forsøk når dagens data er komplett. Manuell kjøring: fanen
*Actions*, velg *Daglig kursdata* og trykk *Run workflow*. Feltet *full* henter
hele historikken på nytt for de tickerne du skriver inn (eller `alle`).

Hver kjøring:

1. **Tickerlista** hentes fra Euronext. Nye noteringer legges til og får 10 års
   historikk. Avnoterte tickere får `aktiv=0`, men historikken beholdes, så
   backtester ikke får overlevelsesskjevhet fra nå av. Svarer ikke Euronext,
   brukes registeret uendret.
2. **Kjente tickere** hentes for siste måned. Overlappen mot lagrede data brukes
   som kontroll (se under).
3. **Kvalitetssjekker** (terskler i `kursdata/konfig.py`):

| Sjekk | Regel | Hvorfor |
|---|---|---|
| Ugyldige rader | Close mangler eller ≤ 0, helgedatoer, framtidige datoer | Yahoo-støy |
| Ufullstendig dag | Dagens bar droppes hvis kjørt før 16:45 | Børsen stenger 16:20, auksjon til ~16:25 |
| Utbyttefeil | Close dagen før ex-dato ligger under Low med omtrent utbyttet: utbyttet legges tilbake | Yahoo-feil på Oslo-aksjer. 429 tilfeller 2016–2026 (f.eks. 2020.OL 15.04.2024: C 152,2 mot riktig ~170). Gir ellers falske brudd ned og feil pivoter |
| OHLC | High/Low settes til maks/min av O, H, L, C. Manglende O/H/L fylles med Close | Yahoo leverer av og til High < Close |
| Bad ticks | Endring ≥ +50 % eller ≤ −33 % som reverserer til innenfor 10 % neste dag, fjernes | Fanger feil som CRNA ×27 (2023) og IDEX ×3,9 (2024). 14 slike i 10 års Oslo-data |
| Endret historikk | Avviker lagret Close > 0,5 % fra Yahoo på overlappende dager, hentes hele historikken på nytt | Splitter og spleiser justerer all historikk bakover |
| Dekning | Andel tickere som handlet siste 5 dager og har bar i dag. Under 80 %: avbryt uten å skrive. Under 98 %: lagre, men prøv igjen senere | 2017–2026: median 100 %, 1-persentil 99,3 %. 4. des 2026 kl. 17 manglet 8 % hos Yahoo |
| Stille tickere | Aktive tickere uten bar på 5 handelsdager listes i status.json | Suspenderte og illikvide aksjer |

Alt som fjernes eller rettes logges i `kvalitet_logg.csv`. Feiler en kjøring,
sender GitHub e-post til repo-eieren.

## Ny børs

Legg til en `Bors(...)` i `kursdata/konfig.py` (tidssone, stengetid,
tickerkilde) og børsens kode i `matrix.bors` i workflowen. Euronext-børser
(Paris, Amsterdam, Brussel, Lisboa, Dublin, Milano) bruker samme tickerkilde med
andre MIC-koder. Andre børser trenger en ny funksjon i `univers.KILDER`.

## Andre mapper

- `tradingview/` – Pine-scripts: graf-indikator for 40D- og VCP-brudd, og Pine Screener med Minervini trend template.
- `backtest/` – kalibrering av bruddreglene på disse dataene. Se `backtest/LESMEG.md`.
  Kjør `python -m backtest.kjor_kalibrering` (~40 s, krever numba).

## Utvikling

```
pip install -r requirements.txt
pytest -q tests                      # uten nett, med syntetiske data
python -m kursdata.oppdater oslo     # ekte kjøring (krever tilgang til Yahoo og Euronext)
```
