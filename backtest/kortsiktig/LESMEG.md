# Kortsiktig trading / daytrading (18. des 2026)

`test_kortsiktig.py`: brutto snittavkastning per handel for daytrading (åpning→slutt), over natten og RSI2-swing,
på Oslo (likvide, > 10 M/dag) og 100 store amerikanske aksjer, 2015–2026 (daglige OHLC).
`gap_oslo.py`: kontroll av «kjøp åpningsfall» på Oslo (per år, likviditet, åpningskurs mot TradingView).
`gap_konto.py`: samme strategi som ekte konto på 20 000 kr, fast regel + walk-forward.

| Strategi (brutto per handel) | Oslo | USA |
|---|---|---|
| Alle dager åpning→slutt | −0,08 % | +0,03 % |
| Gap ned ≥ 4 %, kjøp åpning→slutt | +0,90 % | +0,31 % |
| Gap opp ≥ 3 %, kjøp åpning→slutt | −0,76 % | +0,02 % |
| Over natten etter fall ≥ 3 % | +0,14 % | +0,09 % |
| RSI2 < 10 i opptrend, 1–10 dager | +0,33 % | +0,45 % |

Kostnad per handel for en konto på 20 000 kr: ~0,5–0,7 % (Oslo), ~0,35–0,85 % (USA, avhengig av valutaveksling).

**Konklusjon:** Bare «gap ned ≥ 4 %» på Oslo har en snittfordel over kostnadene, og den er positiv hvert år. Men snittet
drives av mange små og ekstreme aksjer. Som ekte konto (1–2 handler per dag, hele kontoen i spill) gir den −15 til −45 %
per år og fall på 50–97 % i alle varianter. Walk-forward ga 19 %/år, men med −72 % fall og ett ekstremår (2026, delvis
datafeil). Daytrading er ikke levedyktig med denne kontostørrelsen og disse kostnadene.
Ekte intradagstrategier (f.eks. åpningsintervall-brudd) kan ikke testes ordentlig uten betalte minuttdata.
