# Backtest av 40d-brudd og VCP

Struktur: backtest/ (pakken), tester/test_backtest_vcp.py, skript/ (arbeidsskript).
Avhenger av: pandas, numpy, numba, pyarrow (+ matplotlib for grafer).
Utgangsterskler: backtest/parametre.py (kopiert fra Minervinis motor/konfig.py 5. des 2026).
Referanse-VCP for testen: backtest/referanse_vcp.py (kopi av Minervinis motor/vcp.py).
Data: kurs-data via forbered.last_priser() = kursdata.les_priser("oslo", justert=True).
Repoet er ikke lenger avhengig av Minervinis.

Kjør fra repo-roten:
    python -m backtest.kjor_kalibrering      # sweep + walk-forward + sammendrag (~40 s, 4 kjerner) -> backtest/resultater/
    pytest -q tests/test_backtest_vcp.py     # VCP-kopien (numba) = referanse_vcp.finn_vcp

Ikke-opplagt:
- Første kjøring kompilerer numba (cache=True), tar ~10 s ekstra.
- Datafeil-filter: dagsbevegelse > 3x eller < 1/3 fjerner hendelser i [i-60, i+250] (sweep.merk_datafeil).
  Med justerte kurser (splitter/utbytte) bør dette filtrere langt mindre; sjekk at resultatene ikke endres mye.
- R kappes på +10R, %-gevinst på +100 % (sweep.R_TAK, evaluer).
- Kjøp på åpning dagen etter signal, kost 0,3 % tur/retur (sim.KOST).
- Likviditet: Omsetning20 >= 500 000 kr (sweep.MIN_OMSETNING), bruker Close*Volume – med justerte kurser blir historisk omsetning annerledes.
- RS-rating regnes tverrsnittlig per dato over hele universet (forbered._rs_rating).
- Tickere med < 260 dager hoppes over.

skript/ er arbeidsskript med hardkodede stier (/tmp/data.pkl, /tmp/ev_40d.parquet, /tmp/ev_vcp.parquet):
- forbered_cache.py lager /tmp/data.pkl; ev-filene lages av signaler.brudd_hendelser(data).to_parquet(...) og vcp_hendelser.
- dagens_setups.py: åpne signaler + vaktliste for siste dag
- live_kjopstidspunkt.py: kjøp på close vs neste åpning vs intradag
- lag_grafer.py: PNG-grafer, chart(ticker, bruddato, fil, tittel)

Resultater:
- backtest/resultater/ = siste kjøring på kurs-data (6. des 2026: 40d K2 +0,63R, VCP K2 +0,41R; K1 +0,58R / +0,31R).
- backtest/resultater_2026-12-05_minervinis-data/ = første kjøring på Minervinis-data (+0,55R / +0,35R), til sammenligning.
  Færre handler i 2017 nå fordi kurs-data starter 2016-12 (mot 2016-07) og indikatorene trenger 260 dager oppvarming.
- skript/lavvolum_brudd.py: brudd uten nok volum (K2 unntatt volum) – hvor ofte kommer volum dag 1–10 og utfall. Skriver resultater/lavvolum_*.csv
