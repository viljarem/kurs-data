/**
 * Prisvarsler for Aksjer K2 – sjekker fanen «Varsler» hvert 5. minutt i børstiden
 * og sender push til telefonen via ntfy (appen «ntfy», abonner på emnet under).
 *
 * Oppsett (én gang):
 *   1. Utvidelser → Apps Script i Handelslogg-arket, lim inn hele denne filen, lagre.
 *   2. Velg funksjonen «oppsett» øverst og trykk Kjør. Godta tilgangene Google spør om.
 *      Du får en testmelding på telefonen hvis ntfy-appen abonnerer på emnet.
 *
 * Kurs: Yahoo Finance (samme kilde som kurs-data), kan være forsinket opptil ca. 15 min.
 */
const NTFY_EMNE = '<HEMMELIG-EMNE>';   // hemmelig emne: den som kjenner navnet, kan lese varslene
const FANE = 'Varsler';

function oppsett() {
  ScriptApp.getProjectTriggers().filter(t => t.getHandlerFunction() === 'sjekkVarsler').forEach(t => ScriptApp.deleteTrigger(t));
  ScriptApp.newTrigger('sjekkVarsler').timeBased().everyMinutes(5).create();
  push_('Aksjer K2', 'Prisvarsler er satt opp. Du får melding her når et varsel slår ut.', 'white_check_mark');
}

function sjekkVarsler() {
  const naa = new Date();
  const tz = 'Europe/Oslo';
  const dag = Number(Utilities.formatDate(naa, tz, 'u'));        // 1 = mandag … 7 = søndag
  const hhmm = Number(Utilities.formatDate(naa, tz, 'HHmm'));
  if (dag > 5 || hhmm < 900 || hhmm > 1635) return;               // bare i børstiden

  const ark = SpreadsheetApp.getActive().getSheetByName(FANE);
  const rader = ark.getDataRange().getValues();
  const aktive = [];
  for (let i = 1; i < rader.length; i++) {
    const [id, aksje, retning, pris, status] = rader[i];
    if (status === 'aktiv' && aksje && Number(pris) > 0) aktive.push({rad: i + 1, aksje: String(aksje).trim().toUpperCase(), retning, pris: Number(pris), notat: rader[i][8]});
  }
  if (!aktive.length) return;

  const kurser = {};
  [...new Set(aktive.map(v => v.aksje))].forEach(a => { kurser[a] = kurs_(a); });

  aktive.forEach(v => {
    const k = kurser[v.aksje];
    if (k == null) return;
    const truffet = v.retning === 'under' ? k <= v.pris : k >= v.pris;
    if (!truffet) return;
    const tekst = `${v.aksje} ${v.retning === 'under' ? 'under' : 'over'} ${fmt_(v.pris)} (kurs ${fmt_(k)})` + (v.notat ? ` – ${v.notat}` : '');
    push_(`Prisvarsel ${v.aksje}`, tekst, v.retning === 'under' ? 'small_red_triangle_down' : 'small_red_triangle');
    ark.getRange(v.rad, 5, 1, 4).setValues([['utløst', ark.getRange(v.rad, 6).getValue(), Utilities.formatDate(naa, tz, 'yyyy-MM-dd HH:mm'), k]]);
  });
}

function kurs_(aksje) {
  const url = 'https://query1.finance.yahoo.com/v8/finance/chart/' + encodeURIComponent(aksje) + '.OL?interval=1m&range=1d';
  try {
    const r = UrlFetchApp.fetch(url, {muteHttpExceptions: true, headers: {'User-Agent': 'Mozilla/5.0'}});
    if (r.getResponseCode() !== 200) return null;
    const m = JSON.parse(r.getContentText()).chart.result[0].meta;
    return typeof m.regularMarketPrice === 'number' ? m.regularMarketPrice : null;
  } catch (e) { return null; }
}

function push_(tittel, tekst, tag) {
  UrlFetchApp.fetch('https://ntfy.sh/' + NTFY_EMNE, {
    method: 'post', payload: tekst, muteHttpExceptions: true,
    headers: {'Title': tittel, 'Tags': tag, 'Priority': 'high'}
  });
}

function fmt_(x) { return Number(x).toFixed(2).replace('.', ','); }
