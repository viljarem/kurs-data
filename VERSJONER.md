# Versjoner

Hver del har sitt eget versjonsnummer. Versjonen står øverst i fila og i
navnet på indikatoren i TradingView («… v1.0.0»), så du ser på grafen hvilken
som er i bruk. Hver utgivelse får en git-tag (se tabellen), så en gammel
versjon alltid kan hentes fram igjen: GitHub → *Tags* → velg tag → åpne fila.
Taggene lages automatisk av Actions (`versjonstagger.yml`) når tabellen under
endres og pushes.

**Hvordan nummeret endres (MAJOR.MINOR.PATCH):**
- **MAJOR**: ny eller endret regel-logikk (f.eks. ny brudd-type, ny exit-regel).
- **MINOR**: ny tuning av terskler, dvs. nytt regelsett (K2, K3, ...).
- **PATCH**: feilretting, visning, farger, tekst. Ingen endring i signaler.

**Regelsett** (K1, K2, ...) er de kalibrerte tersklene fra én backtest-kjøring.
De står i `backtest/parametre.py`. Graf-indikatoren og screeneren skal alltid
bruke samme regelsett, ellers viser de ikke de samme signalene.

## Gjeldende

| Del | Versjon | Regelsett | Dato | Git-tag |
|---|---|---|---|---|
| `tradingview/breakout_40d_vcp.pine` (graf) | **1.0.1** | K1 | 2026-12-05 | `pine-graf-v1.0.1` |
| `tradingview/minervini_screener.pine` (Pine Screener) | **1.0.2** | K1 | 2026-12-05 | `pine-screener-v1.0.2` |
| Regelsett / kalibrering | **K1** | – | 2026-12-05 | `regelsett-K1` |
| `kursdata` (henting + kvalitet) | **1.1.0** | – | 2026-12-05 | `kursdata-v1.1.0` |

## Regelsett

### K1 · 2026-12-05
Kalibrert på Oslo Børs 2017–2026, sjekket på nytt med kurs-data (utbyttejustert).

| Regel | K1 | Utgangsverdi (Minervinis) |
|---|---|---|
| 40D volum | ≥ 3,0 × snitt 50 d | 1,4 × |
| 40D basedybde | ≤ 20 % | ingen |
| 40D trend | Close > SMA50 > SMA200 | ingen |
| 40D maks over pivot ved kjøp | 3 % | 10 % |
| VCP siste kontraksjon | ≤ 10 % | ≤ 15 % |
| VCP trend template | ≥ 6/7 | ingen |
| VCP volum | ≥ 1,4 × | 1,4 × |
| Stopp | basebunn / siste kontraksjons bunn, maks 7 % under kjøp | – |
| Exit | stopp eller close < SMA50 | – |
| Likviditet | snittomsetning 20 d ≥ 500 000 kr | samme |

Resultat (kurs-data): 40D +0,58R på 277 handler, VCP +0,31R på 574 handler.
Detaljer i `backtest/resultater/sammendrag.md`.

## Logg

- **2026-12-05** · Pine graf 1.0.1: tersklene i K1 er låst som konstanter, så
  innstillingene bare gjelder visning (fra ~35 til 12 valg). Nytt: hver handel
  tegnes fra kjøp til salg med resultat i %, åpen handel viser kjøp, stopp og
  gevinst så langt, trend template-stripe nederst (6/7 og 7/7), og tabellen
  viser antall handler, vinnrate og snitt-R for aksjen. Ingen endring i signaler.

- **2026-12-05** · Pine Screener 1.0.2: kurs og endring % i dag først. Nye
  ferdige filtre som kolonner (Intradag, Plan, Følges) og «Åpen handel % fra
  kjøp». Kolonnenavn forklarer statuskodene. Ryddet fra 42 til 16 kolonner:
  pivot, stopp, risiko og avstand vises for én «aktuell type» per aksje.
  SMA-linjer og markører er ikke lenger kolonner. K1-tersklene er låst
  (const) som i grafindikatoren, så innstillingene bare har filtre og visning.
  Ingen endring i signaler.

- **2026-12-05** · Pine Screener 1.0.1: nye kolonner 40D risiko %, og pivot og
  stopp i kroner for begge typer. TT 7/7 flyttet ut av de 10 første (bruk TT
  score = 7). Ingen endring i signaler.

- **2026-12-05** · Pine graf 1.0.0, Pine Screener 1.0.0, regelsett K1: første
  versjoner i repoet (fra prosjektmappa, verifisert mot Python).
- **2026-12-05** · kursdata 1.1.0: retter Yahoo-feil med utbytte trukket fra
  Close dagen før ex-dato. Versjon skrives til `status.json`.
- **2026-12-05** · kursdata 1.0.0: første daglige henting av Oslo Børs.
