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
