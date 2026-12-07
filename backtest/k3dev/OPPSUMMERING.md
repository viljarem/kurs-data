# K3-dev – oppsummering av økten 2026-12-07

K2 (Pine 1.1.0, daglig rapport, parametre.py) er IKKE endret. All K3-kode ligger i `backtest/k3dev/` på grenen
`claude/project-thread-pgslam` i kurs-data (ikke main). Detaljer per runde: RESULTAT.md. Protokoll: PLAN.md.

## Det som holdt
**P3 «squeeze-brudd»**: close over 40d-high, ATR10/ATR50 ≤ 0,9 dagen før, volum ≥ 1,4×, TT ≥ 5, RS ≤ 90,
maks 5 % over pivot, stopp basebunn/7 %, exit chandelier (close < høyeste close − 5 × ATR14).
- Per handel Oslo: +0,95R (K2 +0,50R), positiv 10 av 10 år. Stockholm (aldri brukt i tuning): +0,46R (K2 +0,11R).
- K2 + P3 i samme portefølje, ærlig walk-forward 2020–26: 26,4 %/år, maks fall −19 %. K2 alene: 21,7 %/år, −20 %.
  Slår K2 i 4 av 7 år. Tunet på hele perioden ser det ut som 33–35 %/år; omtrent halvparten av det er tilpasning.

## Det som ikke holdt
Gap opp, power play, pullback, momentum-rotasjon, pyramidering, større risiko, filtre mot stopp-tap, indeksfilter,
sektor (korrelasjonsklynger), Stockbee momentum burst, «tenning» før brudd, RS 95–100-brudd (HUNT/CRNA-typen).
Bred chandelier-exit er bedre enn SMA50 per handel, men ikke i K2+P3-porteføljen. For K2 alene: 18,9 → 22 %/år.

## Vurdering
Forbedringen (~+5 prosentpoeng/år, samme fall) er reell nok til å følge videre, men ikke sterk nok til å gjøre permanent:
7 år walk-forward, slår K2 bare 4 av 7, og 2022 står for mye. Anbefaling: behold K2 som produksjon. Neste steg, hvis ønsket:
logg P3-signaler fram i tid (papirhandel) i 3–6 mnd før et demo-Pine-script vurderes.

## Kjøre på nytt (fra repo-roten)
Stockholm-data: `git archive origin/claude/project-thread-bmg9a6 data/stockholm | tar -x -C /tmp/sthlm`.
`PYTHONPATH=. python -m backtest.k3dev.kjor_test` (runde 1), `.optimaliser` (runde 2), `.runde3`, `.wf_portefolje`
(ærlig portefølje-WF), `.nye_typer`, `.rotasjon`, `.runde5_tenning`, `.runde5_exit`, `.sektor`. Øvrige runde*-filer: `python backtest/k3dev/<fil>.py`.
