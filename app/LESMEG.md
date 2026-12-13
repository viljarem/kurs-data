# Aksjeapp (privat Claude-side)

Prototype 2026-12-12: I dag (K2-lister), Graf (40D/VCP/H1-signaler) og Screener (TT).

- `index.html` er kilden til Claude-siden «Aksjer K2». Den leser data fra prosjektmappa
  (`aksjeapp/data/`) med `files`-capability, ikke fra dette repoet.
- Data lages med `python -m backtest.app_data <utmappe>` (ca. 15 s): `app.json` (lister fra
  `rapporter/<dato>.csv` + TT for alle aksjer) og `graf.json.gz` (2 års kurser + signaler).
- App-data legges ikke i git (2,6 MB per dag).
- Oppdateres hverdager 18:53 av en planlagt Claude-oppgave som kjører app_data.py og kopierer til prosjektmappa.
- Prisvarsler: siden lagrer varsler i fanen «Varsler» i Handelslogg-arket (Google Sheets-connector).
  Apps Script i arket (app/varsler/Varsler.gs) sjekker hvert 5. min i børstiden mot Yahoo og sender push via ntfy.
  Det ekte ntfy-emnet står bare i prosjektmappa, ikke i dette offentlige repoet. Ingen TradingView-avhengighet.
- Graf: Highcharts Stock 12.6.2 (jsdelivr) med tegneverktøy; tegninger lagres per aksje i artifact-db (tegninger/<TICKER>).
