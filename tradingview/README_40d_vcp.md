# TradingView-skript

## `breakout_40d_vcp.pine` – Breakout 40D-base & VCP (Pine v6)

Port av `motor/vcp.py` til en TradingView-indikator.

**Bruk:** Pine Editor → lim inn → *Add to chart*. Dagsgraf.

| Type | Farge | Hvordan det vises |
|---|---|---|
| 40D-brudd | cyan | «40D»-merke under baren + boks rundt de 40 dagene før bruddet (topp = motstand, bunn = stopp) |
| VCP-brudd | fiolett | «VCP»-merke + sikksakk over kontraksjonene + pivotlinje. Svak farge (av som standard) = kryss som ikke er signal |
| Handel | prikket linje kjøp → salg | Resultat i % ved salget (grønn/rød), tooltip viser pris, dager og R. Åpen handel: kjøpslinje, stopp og gevinst så langt |
| Trend template | stripe nederst | Lys grønn = 6/7 (VCP-kravet), grønn = 7/7 |
| Begge samme dag | fiolett | «VCP+40D» |
| Brudd uten nok volum | gul, «⚠ lavt volum» over baren | Alle K2-krav unntatt volumet. Ikke kjøpssignal. Følges i 5 dager med gul stiplet pivotlinje og tekst (dag x/5, volum mot krav). Kommer volumet dag 1–5 med close 0–3 % over pivot: gult «✓ volum»-merke = manuell kjøpskandidat |
| Pågående setup | stiplet linje | Pivot/motstand og stopp forlenget til høyre, med pris og risiko % |

Tabellen viser status per type (*Setup – venter*, *Ferskt brudd*, *Over pivot – grunn*, f.eks. «Over pivot – mangler volum» når kursen er over pivot uten å være kjøpssignal, *Forlenget – ikke jag*, *Falt under pivot*), åpen posisjon, trend template og historikk for aksjen (antall handler, vinnrate, snitt-R).

### Innstillinger
Alt er visning; signalene er låst til K2.
- **Brudd-typer:** 40D-base / VCP. Slår av alt typen tegner.
- **Vis på grafen:** handler (kjøp → salg), brudd uten nok volum (Pågående + historikk / Bare pågående / Av),
  setups som venter på brudd, SMA50 (salgslinjen), trend template-stripe.
- **Tabell:** vis og plassering. **Live:** projiser dagens volum. **Farger:** 40D, VCP, uten volum, stopp.

### Brudd uten nok volum – hvorfor 5 dager
Backtest 2017–2026 (`backtest/skript/lavvolum_brudd.py`, kjøp på close, samme stopp/exit som K2):
| | 40D | VCP |
|---|---|---|
| Fullt K2-brudd | +0,68R (246) | +0,45R (430) |
| Uten volum, kjøpt bruddagen | +0,29R (1130) | +0,21R (926) |
| Uten volum, volum kom dag 1–5, kjøpt den dagen | **+0,61R (97)** | +0,29R (197), dag 1: +0,40R (95) |
| Volum kom dag 6–10 | −0,09R (35) | +0,45R (41, støy) |
| Andel som får volum innen dag 5 | 4 % | 15 % |
| Andel som har falt under pivot innen dag 5 | 55 % | 54 % |

«Marginalt under» (≥ 80 % av kravet på bruddagen) ga 40D +0,43R (126), men bare +0,16R etter 2022, så det er ikke
nok alene. Sent volum innen 5 dager er det som teller. Etter dag 5 forsvinner effekten for 40D.

### Pine Screener
De ti første plottene er laget som screener-kolonner (vises ikke på grafen):
`Setup (1=40D 2=VCP 3=begge)`, `VCP status`, `40D status`, `VCP % under pivot`, `VCP kontraksjoner`,
`VCP siste kontraksjon %`, `VCP risiko %`, `Trend template (0–7)`, `40D % under motstand`, `RVol`.
Statuskoder: 0 ingen · 1 setup · 2 ferskt brudd (signal) · 3 over pivot, ikke signal (grunn i tabellen) · 4 forlenget · 5 falt under pivot.
Varsler: 40D-brudd, VCP-brudd, ny VCP-setup, ny 40D-setup, brudd uten nok volum, volum kom etter brudd.
Pine Screener regner bare på de siste 500 barene, noe som holder for 120 d VCP-vindu.

### Terskler (kalibrert, regelsett K2)
Tersklene er låste konstanter øverst i fila. Innstillingene i TradingView gjelder bare visning.
Standardverdiene kommer fra backtesten på Oslo Børs 2017–2026 (se prosjektets `backtest/`). Repo-verdien står i tooltip.

| Regel | Kalibrert | Repo |
|---|---|---|
| 40D volum | ≥ 3,0 × snitt 50 d | 1,4 × |
| 40D basedybde | ≤ 20 % | ingen |
| Trend (begge) | trend template ≥ 6/7 | ingen |
| Maks over pivot ved kjøp (begge) | 3 % | 10 % (forlenget) |
| VCP siste kontraksjon | ≤ 10 % | ≤ 15 % |
| VCP stopp | siste kontraksjons bunn | basens bunn |
| Stopp maks under kjøp | 7 % | ingen |
| Exit | stopp eller close < SMA50 | – |
| Likviditet | snittomsetning 20 d ≥ 500 000 | samme |

Ikke testet: «setup innen 5 % under motstand» og «vis status i 20 dager» (bare visning).

### Verifisert mot Python
Pine-logikken er speilet bar for bar i Python og sammenlignet med `finn_vcp` / `historiske_brudd`
på 40 tilfeldige Oslo-tickere: VCP 2559/2559 like (pivot, stopp, antall kontraksjoner),
40D-brudd 490/493 like (avvikene er helt i starten av historikken der 50-dagers volumsnitt mangler).

De kalibrerte reglene ble også speilet i Python med backtestens konvensjoner (kjøp/salg på åpning dagen etter,
0,3 % kost, R kappet på 10): 40D 295 handler / +0,50R og VCP 593 / +0,32R, mot backtestens 299 / +0,55R og 603 / +0,35R.
Resten av avviket skyldes trolig backtestens filter for datafeil. I Pine brukes close på bruddagen som kjøpskurs.

### Live-brudd (børsen åpen, dagsgraf)
Dagens volum er ufullstendig før close. Indikatoren projiserer dagsvolumet: volum så langt / normal andel av
dagsvolumet som er handlet ved dette klokkeslettet. Andelen måles per aksje fra 5-minuttersdata de siste 20 dagene
(`request.security_lower_tf`), fordi Oslo har U-formet volumkurve (mye ved åpning og i sluttauksjonen).
Tidspunktet tas fra siste 5-min-bar, så forsinkede kurser håndteres automatisk.
Live-brudd vises med ⏳ og svak farge til dagen er lukket. Første 30 min gir ingen live-signal (GJETNING).
Varsler: velg «Once per bar» for live, «Once per bar close» for bekreftet.
Backtest: kjøp på close +0,65R, kjøp intradag ved pivot +0,53R når dagens endelige volum blir ≥ 3×, intradag uten
volumkrav +0,27R. 41 % av intradagbrudd lukker under pivot igjen. Selve prognosen er ikke testet (ingen intradagdata).
