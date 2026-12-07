# K3-dev – utviklingsmodell (startet 2026-12-07)

K2 er produksjon og endres ikke (Pine 1.1.0, daglig rapport, `backtest/parametre.py`).
K3-dev ligger kun i `backtest/k3dev/` på egen gren.

## Mål
Tydelige signaler med bedre risk/reward enn K2. Ikke SEPA-tillegg (cheat-entry, RS-linje,
delvis salg) – nye ideer.

## Testprotokoll (fastsatt før søket)
1. **Oppdagelse**: kun Oslo 2017–2022 (IS). Alle ideer og terskler velges her.
2. **Holdout**: Oslo 2023–2026 (OOS), kjøres først når kandidatene er låst.
3. **Uavhengig test**: Nasdaq Stockholm 2017–2026 (hele perioden, aldri brukt i søket).
4. En kandidat godtas bare hvis den slår K2 på **både** Oslo OOS og Stockholm,
   målt i snitt-R per handel og i porteføljesimulering (fast risiko per handel, maks 25 % per posisjon),
   og ikke med vesentlig færre handler enn K2.
5. Samme forbehold som K2: overlevelsesskjevhet (kun dagens tickere), kost 0,3 % tur/retur,
   kjøp på åpning dagen etter signal, R kappet på +10R, hendelser nær datafeil (>3x på én dag) fjernet.

## Baseline K2 (samme rammeverk, én posisjon per ticker)
| | Oslo alle | Oslo IS 17–22 | Oslo OOS 23– | Stockholm |
|---|---|---|---|---|
| 40D | +0,63R (237) | +0,66R | +0,61R | +0,13R (444) |
| VCP | +0,43R (419) | +0,04R | +0,72R | +0,08R (816) |
| Begge | +0,50R (580) | +0,23R | +0,70R | +0,11R (1125) |

Median risiko er 7 %: stoppen er nesten alltid 7 %-taket, ikke basebunnen.

## Funn i oppdagelsesdata (Oslo 2017–2022)
- Volatilitetssammentrekning før brudd («squeeze»), målt enkelt som ATR10/ATR50 dagen før
  brudd, er den sterkeste nye egenskapen: ≤ 0,75 gir +0,55R eller bedre i nesten alle volumgrupper,
  jevn gradient (0,70 → 0,85), positiv 5–6 av 6 år. Ingen sving-/kontraksjonsopptelling trengs.
- Exit: chandelier (selg når close < høyeste close siden kjøp − 5 × ATR14, ingen SMA50-regel)
  omtrent dobler snitt-R mot K2-exit for både K2 og squeeze. EMA21/SMA20, tidsstopp,
  break-even, mål på 3R og stopp på bruddagens bunn var like gode eller dårligere.
- Overrasket: RS > 90 og aksjer > 15 % over SMA50 er de svakeste bruddene i Oslo. Ikke brukt som regel
  (ingen klar forklaring, risiko for tilpasning), men følges opp.

## Låste kandidater (skrevet ned FØR holdout og Stockholm ble kjørt)
Felles: brudd = close over 40d-motstand (n = 40) eller VCP-pivot, maks 3 % over pivot,
omsetning ≥ 500k, stopp = max(basebunn/siste kontraksjon, inngang − 7 %).
| ID | Inngang | Exit |
|---|---|---|
| C1 | K2 (uendret) | chandelier 5 × ATR |
| C2 | Squeeze: ATR10/ATR50 ≤ 0,80, volum ≥ 1,4×, TT ≥ 5 | K2 (SMA50) |
| C3 | Squeeze som C2 | chandelier 5 × ATR |
| C4 | Squeeze (C2) ELLER K2-40D | chandelier 5 × ATR |
| C5 | Squeeze med ATR-ratio ≤ 0,75 | chandelier 5 × ATR |
| C6 | Squeeze uten volumkrav | chandelier 5 × ATR |
