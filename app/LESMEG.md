# Aksjeapp (privat Claude-side)

Prototype 2026-12-12: I dag (K2-lister), Graf (40D/VCP/H1-signaler) og Screener (TT).

- `index.html` er kilden til Claude-siden «Aksjer K2». Den leser data fra prosjektmappa
  (`aksjeapp/data/`) med `files`-capability, ikke fra dette repoet.
- Data lages med `python -m backtest.app_data <utmappe>` (ca. 15 s): `app.json` (lister fra
  `rapporter/<dato>.csv` + TT for alle aksjer) og `graf.json.gz` (2 års kurser + signaler).
- App-data legges ikke i git (2,6 MB per dag).
- Oppdateres hverdager 18:53 av en planlagt Claude-oppgave som kjører app_data.py og kopierer til prosjektmappa.
- Prisvarsler: siden lager TradingView-varsler via connectoren «TradingView MCP» (navn starter med «App »,
  fyrer én gang, push til TradingView-appen). K2-synken rører bare varsler som starter med «K2 ».
