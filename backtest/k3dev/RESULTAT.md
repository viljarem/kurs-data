# K3-dev – første runde (2026-12-07)

Protokoll og låste kandidater: PLAN.md. Kjør: `PYTHONPATH=. python -m backtest.k3dev.kjor_test`
og `... -m backtest.k3dev.kjor_portefolje` (krever Stockholm-data i /tmp/sthlm, se data.py).

## Per handel (snitt-R, én posisjon per ticker, antall i parentes)
| Kandidat | Oslo IS 17–22 | Oslo OOS 23–26 | Stockholm 17–26 |
|---|---|---|---|
| K2 (produksjon) | +0,23 (241) | +0,70 (339) | +0,11 (1125) |
| C1 K2 + chandelier | +0,43 | +1,23 | +0,18 |
| C2 Squeeze, K2-exit | +0,65 (117) | +0,52 (105) | **+0,40** (468) |
| C3 Squeeze + chandelier | +1,11 (105) | +0,91 (99) | **+0,58** (460) |
| C4 Squeeze ∪ K2-40D + chandelier | +0,99 | +1,15 | +0,33 |
| C5 Squeeze 0,75 + chandelier | +1,42 | +0,61 | +0,69 |
| C6 Squeeze uten volum + chandelier | +0,79 | +0,67 | +0,48 |

## Portefølje (50k, 1,25 % risiko, maks 5 pos., uten bytter), CAGR / maks DD
| Kandidat | Oslo 2018–26 | Oslo OOS 2023–26 | Sthlm 2018–26 |
|---|---|---|---|
| Indeks | 11,5 % / −33 % | 16,1 % / −12 % | 8,4 % / −35 % |
| K2 | 18,9 % / −20 % | 20,4 % / −15 % | 4,3 % / −47 % |
| C2 Squeeze, K2-exit | 16,9 % / −14 % | 16,1 % / −14 % | **13,8 % / −21 %** |
| C3 Squeeze + chandelier | 19,2 % / −21 % | 14,2 % / −19 % | 12,9 % / −40 % |
| C4 Squeeze ∪ K2-40D + chand. | 34,8 % / −21 % | 39,1 % / −13 % | 6,2 % / −51 % |

C2 er bare investert ~55 % av tiden (K2 ~75–85 %), så avkastning per krone i markedet er klart høyest.

## Konklusjon
- **Squeeze-brudd (ATR10/ATR50 ≤ 0,80 dagen før brudd) er det mest robuste nye funnet.**
  Bedre enn K2 per handel i Oslo IS og i Stockholm (uavhengig, +0,40R mot +0,11R, SE ≈ 0,11),
  og den eneste regelen som gir en brukbar portefølje i Stockholm (13,8 %/år, DD halvert).
  I Oslo OOS 2023–26 er den omtrent lik K2 per handel (+0,52R mot +0,70R) og litt svakere i portefølje.
- **Chandelier-exit (5 × ATR) øker R per handel, men ikke porteføljeavkastningen**, og gir større DD
  i Stockholm. Forkastet som generell exit.
- **Ingen kandidat besto hele kravet** (slå K2 både i Oslo OOS og Stockholm, per handel OG portefølje).
  C3 besto per handel, C2 besto i Stockholm og på risiko, C4 bare i Oslo.
- K2 ∪ Squeeze (utforskende, ikke låst): Oslo 21,5 %/−16 %, men Stockholm 3 %/−51 %. K2-signalene
  drar Stockholm ned.

## Neste steg (forslag)
1. Squeeze som kjerne i K3: test høyere risiko per handel (færre signaler, mer ledig kapital).
2. Fremtidstest: logg squeeze-signaler i den daglige rapporten fra nå av (ren ut-av-utvalg-test).
3. Følge opp: RS > 90 og > 15 % over SMA50 er svakeste brudd i Oslo IS.

---
# Runde 2 – kun Oslo (Viljar 2026-12-07: Oslo er primærmarkedet, Stockholm droppes)

Søk: 4 brudd-typer (40d n=20/40/60, VCP) × volum × TT × close-posisjon × ATR-ratio × maks over pivot ×
avstand til SMA50 × RS-tak × basedybde × 8 exits ≈ 61 000 kombinasjoner (`optimaliser.py`).
Walk-forward: velg på år < Y, mål på år Y, 2020–2026.

**Walk-forward (ærlig tall):** beste kombinasjon valgt kun på tidligere år ga **+1,17R per handel
utenfor utvalg 2020–26** (146 handler, positiv alle 7 år). K2 samme år: +0,56R.
Valget var nesten likt hvert år: 40d n=40, ATR10/ATR50 ≤ 0,8, TT ≥ 5, RS ≤ 90, chandelier 5×ATR.

## K3-dev kandidat (P3)
| Regel | K3-dev P3 | K2 40D |
|---|---|---|
| Brudd | close over høyeste high siste 40 dager | samme |
| Squeeze | ATR10/ATR50 ≤ 0,90 dagen før | – |
| Volum | ≥ 1,4 × snitt 50 d | ≥ 3,0 × |
| Trend | TT ≥ 5 | TT ≥ 6 |
| Ikke strukket | RS ≤ 90, maks 5 % over pivot | maks 3 % over pivot, base ≤ 20 % |
| Stopp | basebunn, maks 7 % | samme |
| Exit | close < høyeste close siden kjøp − 5 × ATR14 | close < SMA50 |

| Oslo 2017–26 | Per handel | Vinnende år | Portefølje 2018–26 | 2023–26 |
|---|---|---|---|---|
| K2 (40D+VCP) | +0,50R (580) | 9/10 | 18,9 %/år, DD −20 % | 20,4 %/år |
| P3 | +0,95R (338) | 10/10 | 30,6 %/år, DD −19 % | 34,0 %/år |
| P4 (P3 uten volumkrav) | +0,81R (641) | 9/10 | 28,7 %/år, DD −23 % | 25,9 %/år |
| P1 (WF-valget, ATR ≤ 0,8) | +1,16R (142) | 9/10 | 17,4 %/år, DD −21 % | 13,6 %/år |

År for år (portefølje startet 1. jan hvert år) slår P3 K2 i 5 av 9 år. 2022 (+65 % mot +10 %) står for mye
av forspranget, 2024 og 2025 var K2 klart bedre. P1 har best R per handel, men for få signaler (~15/år)
til å holde porteføljen investert.

**Forbehold:** P3-tersklene ble valgt etter å ha sett hele perioden; walk-forward-tallet (+1,17R) er
det ærlige ut-av-utvalg-målet. Overlevelsesskjevhet, kost 0,3 %, åpning dagen etter signal som før.

---
# Runde 3 – kutte stopp-tap og jevnere portefølje (Oslo, 2026-12-07)

Nye valg rundt P3 (`runde3.py`): close høyt i dagens spenn, OSEBX over SMA50/SMA200, maks ATR % (gap-risiko),
maks dagsbevegelse på bruddagen, og exit-varianter (chandelier 4/5/6, mislykket brudd 3 d, break-even 2R,
tidsstopp, stopp 5/10 %). Sektordata finnes ikke i kurs-data.

**Walk-forward 2020–26:** +1,27–1,30R per handel utenfor utvalg (runde 2: +1,17R). Liten forbedring.

**Per handel (hele perioden, P3 = +0,99R, 43 % vinn):**
- Hjelper litt: close i øvre 25 % av dagens spenn (+1,08R), bruddag ≤ 4 % (+1,16R, 46 % vinn).
- Hjelper ikke: indeksfilter (OSEBX > SMA50/200), maks ATR %.
- Gjør det verre: tidlig «mislykket brudd»-exit (+0,74R), break-even ved 2R (+0,87R), strammere stopp 5 % (+0,85R),
  chandelier 4 (+0,73R). Stopp-tapene er prisen for de store vinnerne; å kutte dem kutter også vinnerne.
- Filtrene gir færre signaler og **dårligere portefølje** (P5/P6 20–21 %/år mot P3 30,6 %).

**Portefølje – K2 + P3 sammen er klart best** (K2-signaler med SMA50-exit, P3-signaler med chandelier 5,
maks 5 pos., 1,25 % risiko, uten bytter):
| Oslo 2018–26 | CAGR | Maks DD | Positive år |
|---|---|---|---|
| OSEBX | 11,5 % | −33 % | 6/9 |
| K2 | 18,9 % | −20 % | 9/9 |
| P3 | 30,6 % | −19 % | 8/9 |
| **K2 + P3** | **32–33 %** | **−17 til −20 %** | **9/9** |

Robust på tvers av rekkefølge (P3 eller K2 først), 5 eller 6 posisjoner, med/uten bytter: 31,6–34,8 %/år.
Med P3 først: slår K2 alene 7 av 9 år (ikke 2023, 2024). År (P3 først, uten bytter):
2018 +10, 2019 +33, 2020 +19, 2021 +36, 2022 +74, 2023 +26, 2024 +61, 2025 +24, 2026 +27 %.

**Forbehold:** P3 ble valgt med hele perioden kjent; kombinasjonen er ikke walk-forward-testet på porteføljenivå.

---
# Ærlig test av K2 + P3 på data den ikke er tunet på (2026-12-07)

`wf_portefolje.py`: for hvert år 2020–2026 velges P3-reglene kun på årene før, og brukes på det året.
Én sammenhengende portefølje 2020–26 (maks 5 pos., 1,25 % risiko, uten bytter).

| Oslo 2020–26 | CAGR | Maks DD | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|---|
| OSEBX | 12,7 % | −33 % | +4 | +25 | −2 | +9 | +9 | +16 | +26 |
| K2 | 21,7 % | −20 % | +11 | +23 | +10 | +35 | +68 | +22 | +16 |
| P3 walk-forward | 24,0 % | −13 % | +9 | +43 | +32 | +21 | +44 | +13 | +4 |
| **K2 + P3 walk-forward** | **26,4 %** | **−19 %** | +14 | +34 | +50 | +17 | +52 | +36 | +15 |
| K2 + P3 tunet på alt | 35,1 % | −23 % | | | | | | | |

- Ærlig gevinst: ~+5 prosentpoeng/år over K2, samme fall. Omtrent halvparten av forspranget i runde 3 var tilpasning.
- Slår K2 i 4 av 7 år (2020, 2021, 2022, 2025). Taper 2023 og 2024, likt 2026.
- Reglene som ble valgt var stabile 2022–2025 (ATR ≤ 0,8, vol ≥ 1,4, TT ≥ 5, RS ≤ 90, chandelier 5).
- NB: K2 er selv tunet på 2017–2026, så K2-tallene er også optimistiske; sammenligningen er om noe til K2s fordel.

Kontroll Stockholm 2018–26 (fast regel, ingen tuning der): P3 alene +0,46R/handel (K2 +0,11R), portefølje
9,6 %/år DD −31 % (OMXSPI 8,5 %/−35 %). K2 + P3: 8,1 %/år DD −48 % – K2-signalene drar ned i Sverige.

---
# Runde 4 – helt nye ideer (Oslo, 2026-12-07). Konklusjon: ingen er markant bedre.

| Idé | Resultat |
|---|---|
| Gap opp med volum (`nye_typer.py`) | −0,2 til +0,2R per handel. Ingen edge. |
| Power play (+50 % på 50 d, stramt flagg) | ~0R, få signaler, svak 2023–. Ingen edge. |
| Pullback til EMA21 i sterk trend (TT=7) | +0,27–0,32R (chandelier 5), stabilt, men tredjedel av P3 (+0,95R). |
| Momentum-rotasjon, 150 varianter (`rotasjon.py`) | Beste i ettertid 44 %/år, men DD −40 til −60 %. Walk-forward 2020–26: 18–28 %/år, og **−2,5 %/år uten 2026** (ett år med HUNT +1900 %). Forkastet. |
| Pyramidering i K2+P3 (`runde4_pyramide.py`) | 23–32 %/år mot 33 % uten, større DD. Forkastet. |
| Større risiko på P3 enn K2 (`runde4_storrelse.py`) | 35–40 %/år, men DD −22 til −26 % – samme risikojusterte resultat, bare mer gir. |

Squeeze-bruddet (P3) er fortsatt den eneste nye ideen med ekte edge. K2 + P3 (ærlig walk-forward 26,4 %/år, DD −19 %)
er beste kandidat. Videre markant forbedring krever trolig nye data (kvartalstall/resultatdatoer, intradag, sektor)
eller et større univers; Oslo har ~270 aksjer og gir få gode signaler.

---
# Runde 5 – store vinnere, exit, sektor, Stockbee (Oslo, 2026-12-07)

**HUNT og CRNA før bruddene:** begge hadde en «tenning» (CRNA +115 % på 25× volum i okt. 2025, HUNT 3–4× volum
i sept. 2025), så 2–4 mnd konsolidering med tørt volum (0,2–0,6× snitt) og fallende ATR, deretter brudd med RS 97–99.
K2 og P3 tok ingen av dem: P3 krever RS ≤ 90, K2-40D krever 3× volum og maks 3 % over pivot (HUNTs brudd i feb. 2026
skjedde på 0,3–0,9× volum).

**Gir mønsteret for mye støy?** Ja. Alle 40d-brudd med TT ≥ 5 (chandelier 5):
| RS ved brudd | n | Snitt R | Vinn | Andel som dobler seg innen 6 mnd |
|---|---|---|---|---|
| ≤ 70 | 1291 | +0,98 | 49 % | 1,1 % |
| 80–90 | 1583 | +0,41 | 32 % | 1,7 % |
| 95–100 | 714 | +0,06 | 22 % | 5,9 % |
RS 95–100 gir 5× større sjanse for en dobling, men så mange bom at snittet er ≈ 0R. Brudd etter en «tenning»
(volum ≥ 5–10×, +8–15 %) er SVAKERE enn uten (+0,35R mot +0,55R). Hindsight: vinnerne ser like ut som mange tapere før de går.

**Exit (`runde5_exit.py`):** bred chandelier (5–8 × ATR) slår SMA50 per handel i alle sett, både 2017–22 og 2023–26
(K2: +0,50R → +0,9–1,2R). «chand6, strammes til 3 ATR etter +5R» er mest robust (P3: verste år +0,37R).
Men i porteføljen (`runde5_exit_portefolje.py`) gir dagens kombinasjon (K2 m/SMA50, P3 m/chand5) fortsatt best:
33,3 %/år. Bredere exit binder kapitalen lenger, så færre handler: K2+P3 begge chand6>3@5 26 %, begge chand8 22 %.
K2 ALENE blir bedre med ny exit (18,9 → 22,0 %/år, samme DD).

**Sektor (`sektor.py`, `sektor_bredde.py`):** sektorer laget fra kurskorrelasjon (laks, olje, bank, shipping, offshore …,
ny inndeling hvert år uten framtidsdata). Verken sterk sektormomentum eller «mange i gruppen bryter ut» gir bedre brudd;
sterk sektor var svakest 2017–22. Ingen edge.

**Stockbee momentum burst** (+4 % på økende volum etter rolig dag, hold 3–5 dager): −0,1R per handel, 2 av 10 år positive.
Ingen edge i Oslo etter kost.

---
# K2-vinnere: hva har de til felles? (2026-12-07, `k2_vinnere.py`, `k2_spisset.py`)

Alle K2-handler i Oslo, delt i solide vinnere (≥ 2R), middels og tapere (≤ −0,5R). Kjennetegn ved signalet
(17 egenskaper) ble funnet på 2023–26 (70 vinnere av 381) og sjekket på 2017–22.

**De fleste kjennetegnene snur mellom periodene.** I 2023–26 hadde 40D-vinnerne høyere volum, høyere RS,
dypere base, mer avstand til SMA50 og sterkere 3 mnd mot OSEBX. I 2017–22 var det motsatt. Det er markedsregime, ikke en regel.

**Fire kjennetegn var like i begge periodene:**
- 40D: pivot nær 52-ukers topp (≥ 96 %) – brudd under gir ~0R.
- Begge: opp/ned-volum siste 50 d > 1,5 (mye volum på oppdager FØR bruddet) er svakest – aksjen er allerede «kjøpt opp».
- VCP: brudd på > 3× volum er svakest (klimaks heller enn start).
- 40D: rolig bruddag og mindre aksjer var bedre (ikke brukt, svakere forklaring).

**K2 med de tre første som filter («spisset»):**
| Oslo | n | Snitt R | 2017–22 | 2023–26 | Vinn | Positive år | Portefølje 2018–26 |
|---|---|---|---|---|---|---|---|
| K2 | 580 | +0,50 | +0,23 | +0,70 | 41 % | 9/10 | 18,9 %/år, DD −20 % |
| K2 spisset | 375 | +0,72 | +0,41 | +0,95 | 46 % | 10/10 | 20,1 %/år, DD −16 % |
Stockholm-kontroll: ingen endring per handel (+0,12R mot +0,11R), litt mindre fall (−34 % mot −47 %).
Forbehold: filtrene er valgt fordi de holdt i begge periodene, så det finnes ingen ren holdout. Liten, men jevn forbedring.

---
# Nye kjennetegn for K2-vinnere (2026-12-07, `k2_vinnere2.py`, `k2_vinnere2_portefolje.py`)

**Stage / trendalder:** sene trender er svakere i begge perioder. SMA200 har steget > ~390 d: 40D +0,07R / −0,13R,
VCP +0,54R / −0,62R (2023–26 / 2017–22). VCP fra 4. base eller senere: +0,39R / −0,25R. Base-nummer for 40D: ikke stabilt.
**Volumtørke 5–10 d før brudd:** IKKE stabilt for 40D (snur mellom periodene). For VCP er det motsatt av teorien:
høyt volum siste 5 d før brudd var best i begge perioder.
**Gap ved kjøp:** åpning under signaldagens close var best i begge perioder (40D +1,24R / +1,41R); gap > +1 % svakest.
**Etter kjøp:** sterkest skille av alt. Close under pivot dag 3: −0,19R / −0,44R (40D), −0,27R / −0,58R (VCP).
Over pivot dag 3: +0,89R / +1,08R og +1,08R / +0,33R.

**Som regler i porteføljen (Oslo 2018–26, CAGR / maks DD):**
| Regel | 2018–22 | 2023–26 | 2018–26 |
|---|---|---|---|
| K2 | 18,4 % | 20,4 % | 18,9 % / −20 % |
| Ikke sen trend (SMA200 opp ≤ 390 d) | 17,1 % | 18,0 % | 17,6 % / **−15 %** |
| Ikke kjøp ved gap > +1 % | 13,7 % | 26,6 % | 18,9 % / −17 % |
| Selg dag 3 hvis close < pivot | 15,5 % | 13,2 % | 14,1 % / −21 % |
| Selg dag 5 hvis close < inngang | 13,8 % | 21,3 % | 16,8 % / −21 % |
| Alle tre (trend, gap, dag 3) | 13,3 % | 24,1 % | 18,0 % / −14 % |

Konklusjon: tidlig salg ved svak start gjør det VERRE, selv om tapene ofte ser slik ut. En del av de svake startene
blir store vinnere senere, og stoppen på 7 % gjør allerede jobben. Sen-trend-filteret senker fallet (−15 % mot −20 %) for
litt lavere avkastning. Ingen av reglene gir en klar forbedring.

---
# AksjeJournal-pivot (siste svingtopp) mot 40-dagers topp (2026-12-08, `svingpivot.py`)

Svingtopp = High ≥ høyeste High de 10 dagene før, ikke overgått de 5 dagene etter (kjent først 5 dager etter toppen).
Droppes ved base > 35 % eller topp eldre enn 1 år. Byttet inn i K2-40D og P3, alle andre regler uendret (tersklene er
tunet på 40-dagers toppen, så testen er om noe i favør av dagens pivot).

| Per handel (Oslo) | n | Snitt R | 2017–22 | 2023–26 | Vinn |
|---|---|---|---|---|---|
| K2-40D, 40-dagers topp | 237 | +0,63 | +0,66 | +0,61 | 46 % |
| K2-40D, svingtopp | 209 | +0,53 | +0,48 | +0,57 | 41 % |
| P3, 40-dagers topp | 338 | +0,95 | +0,77 | +1,13 | 42 % |
| P3, svingtopp | 309 | +0,98 | +0,85 | +1,12 | 39 % |

| Portefølje (CAGR / maks DD) | 2018–22 | 2023–26 | 2018–26 |
|---|---|---|---|
| K2 i dag | 18,8 % | 19,8 % | 18,9 % / −20 % |
| K2 med svingtopp | 14,6 % | 31,2 % | 21,4 % / −24 % |
| K2 + P3 i dag | 33,6 % | 36,7 % | 33,3 % / −20 % |
| K2 + P3 med svingtopp | 19,3 % | 41,1 % | 26,4 % / −22 % |

Konklusjon: ikke bedre. Per handel er svingtoppen svakere for 40D og lik for P3. I porteføljen snur resultatet mellom
periodene (dårligere 2018–22, bedre 2023–26) og fallet blir større. Forskjellen i porteføljen skyldes mest hvilke handler
som får plass, ikke en bedre regel.
