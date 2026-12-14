# Aksjeapp (privat Claude-side)

Prototype 2026-12-12: I dag (K2-lister), Graf (40D/VCP/H1-signaler) og Screener (TT).

- `index.html` er kilden til Claude-siden «Aksjer K2». Den leser data fra prosjektmappa
  (`aksjeapp/data/`) med `files`-capability, ikke fra dette repoet.
- Data lages med `python -m backtest.app_data <utmappe>` (ca. 15 s): `app.json` (lister fra
  `rapporter/<dato>.csv` + TT for alle aksjer) og `graf.json.gz` (2 års kurser + signaler).
- App-data legges ikke i git (2,6 MB per dag).
- Oppdateres hverdager 18:53 av en planlagt Claude-oppgave som kjører app_data.py og kopierer til prosjektmappa.
- Handelslogg, portefølje og prisvarsler lagres i sidens egen database (artifact-db: handler/<id>,
  innstillinger/konto, varsler/<id>). Ingen Google- eller TradingView-avhengighet. Loggen kan lastes ned som Excel.
- Prisvarsler: `.github/workflows/varsler.yml` kjører `varsler/sjekk.py` hvert 5. min i børstiden, leser
  kryptert varselliste (`aktive.enc`) fra grenen `varsler-data`, sjekker mot Yahoo og sender push via ntfy.sh.
  Utløste skrives til `utlost.json` på samme gren. En Claude-oppgave synker databasen <-> grenen hver time.
  Hemmeligheter: NTFY_EMNE og VARSLER_NOKKEL. `app/varsler/Varsler.gs` (Google-varianten) er utgått.
- Graf: Highcharts Stock 12.6.2 (jsdelivr) med tegneverktøy; tegninger lagres per aksje i artifact-db (tegninger/<TICKER>).
