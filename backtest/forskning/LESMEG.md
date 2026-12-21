# Handelsmodell for Oslo Børs – to bein på én konto

*Oppdatert 21.12.2026. Alt er testet på historiske kurser til og med 18.12.2026, med 100 000 kr i startkapital
og Nordnets Mini-kurtasje (0,15 %, minst 29 kr per handel). Ingen ordre sendes fra denne koden.*

## Kort oppsummert

Modellen har gitt pluss i alle testene, men **hvor mye avhenger av hvor godt limitordrene blir fylt i
virkeligheten**. Derfor oppgis tre tall, ikke ett:

| Test (konto på 100 000 kr, faste poster) | Snitt per år | Verste år | År med pluss | Største nedtur |
|---|---|---|---|---|
| Faste regler, vanlige fyllingsantakelser, 2005–2026 | +17,4 % | −5,3 % | 21 av 22 | −21 % |
| Walk-forward: reglene for hvert år valgt bare på årene før, 2010–2026 (seks varianter) | +11 til +16 % | −3,8 til +0,3 % | 15–17 av 17 | −19 til −20 % |
| Faste regler, strengeste fyllingstest, 2005–2026 | +10,4 % | −11,3 % | 19 av 22 | −24 % |

![Resultat per år](resultater/aarsresultat.png)

- **Realistisk forventning: omtrent 10–14 % per år**, med nedturer på 20–25 % underveis og ett tapsår i ny og ne.
  Kontrollen mot kurser gjennom dagen (se «Det svakeste punktet») tyder på at 70–90 % av testgevinsten lar seg hente.
- **Ingen garanti.** Tallene er fra en test på historiske kurser. De viktigste forbeholdene står nederst.
- Med 50 000 kr blir resultatet klart dårligere (+10,9 % per år i grunntilfellet) fordi minstekurtasjen spiser av
  de små trendpostene. 100 000 kr eller mer anbefales.
- Neste steg er en prøveperiode med små, ekte ordre for å måle om limitordrene fylles slik testen forutsetter.

## Reglene

Felles for begge bein: aksjer på Oslo Børs med median dagsomsetning på minst 1 mill. kr (siste 20 dager),
kurs minst 1 kr, daglig svingning (ATR20 / kurs) høyst 10 % og minst 260 dagers kurshistorikk.
Ingen post er større enn 3 % av aksjens dagsomsetning.

### Bein M – tilbakefall (80 % av kontoen: inntil 4 poster à 20 %)

Kjøper sterke aksjer som har falt brått, med limitordre et godt stykke under dagens kurs, og selger på første sprett.

1. **Kandidat i kveld:** sluttkurs over 200-dagers snitt, og enten RSI(2) under 10 eller fall på minst 6 % på tre dager.
2. **Rekkefølge:** sterkeste aksje først (relativ styrke, RS: avkastning siste 3/6/9/12 måneder vektet 40/20/20/20 %,
   rangert 1–99 blant alle aksjene). Det legges inn ordre for så mange som det er ledige plasser til.
3. **Kjøp:** limitordre på sluttkurs minus 1 × ATR(20). Ordren gjelder bare neste dag og skal ligge inne før åpning.
   Ikke fylt = strøket; ny vurdering neste kveld.
4. **Salg:** fra dagen etter kjøp ligger en salgslimit på gårsdagens 5-dagers snitt (flyttes hver kveld).
   Er posten ikke solgt innen 10 handelsdager, selges den i sluttauksjonen den tiende dagen.
5. **Ingen stop-loss.** Det er testet og gjør resultatet dårligere (kursen snur ofte rett etter stoppen).
   Risikoen styres med poststørrelsen og med at 80 % av kontoen ellers står i kontanter.

Typisk: ca. 60 handler i året, 69 % med gevinst, snitt +1,2 % per handel etter kostnader, holdt i 4 dager (median).

### Bein T – trend (20 % av kontoen: inntil 4 poster à 5 %)

Kjøper brudd i ledende aksjer og holder dem så lenge trenden varer. Få handler treffer, men de som treffer er store.

1. **Signal i kveld:** sluttkursen går for første gang over høyeste kurs de siste 40 dagene, aksjen oppfyller minst
   6 av 7 punkter i trendmalen, og RS er minst 70.
2. **Markedsfilter:** nye trendkjøp bare når OBX-indeksen ligger på eller over sitt 50-dagers snitt.
3. **Kjøp:** på åpning neste dag. Sterkeste aksje (høyest RS) først når det er flere signaler.
4. **Stopp:** den høyeste av 40-dagers bunn og 7 % under kjøpskurs.
5. **Salg:** sluttkurs under 150-dagers snitt → selg på åpning neste dag.

Trendmalen: (1) kurs over 150- og 200-dagers snitt, (2) 150-dagers over 200-dagers, (3) 200-dagers snitt stigende
siste måned, (4) 50 > 150 > 200, (5) kurs over 50-dagers snitt, (6) kurs minst 30 % over 52-ukers bunn,
(7) kurs høyst 25 % under 52-ukers topp.

Typisk: ca. 10 handler i året, 31 % med gevinst, snitt +8 % per handel (median −7 %, beste +277 %), holdt i 5 uker (median).
Postene er små med vilje: enkeltaksjer kan falle 70–90 % over natten, rett forbi stoppen.

### Tre manuelle regler

- **Kurstrinn:** rund kjøpslimiter *opp* og salgslimiter *ned* til nærmeste gyldige kurstrinn. Da er ordren sikkert fylt
  hver gang testen regner den som fylt.
- **Utbytte:** stå over tilbakefallsordre i aksjer som går ex utbytte neste dag (kursfallet er ikke et tilbakefall).
- **Enten-eller-nyheter:** stå over aksjer som venter på studieresultat, dom, refinansiering eller lignende.
  Det er der fallene på 50–90 % kommer fra.

## Slik brukes den

```bash
pip install -r requirements.txt joblib

# Hver kveld etter børsslutt (--hent laster ned ferske kurser, tar et par minutter)
python -m backtest.forskning.kveld --hent --konto 100000 --posisjoner backtest/forskning/posisjoner.csv --lagre
# Neste kveld: hva sier modellen om gårsdagens ordre? Sammenlign med det Nordnet faktisk fylte.
python -m backtest.forskning.kveld --etterkontroll
```

`posisjoner.csv` fører du selv inntil Nordnet-koblingen er på plass (se `posisjoner_eksempel.csv`).
Kveldsrutinen skriver ut markedstilstand, salgsordre for åpne poster, nye kjøpslimiter og nye trendkjøp.
På 25 tilfeldige historiske datoer ga den nøyaktig de samme kandidatene som testen (96 av 96 tilbakefallskandidater).

Slik gjentas testene (data lagres i `/tmp/forskning`, resultater i `backtest/forskning/resultater/`):

```bash
python -m backtest.forskning.hent_data oslo indekser   # kurser 2000–i dag (Yahoo) + indekser
python -m backtest.forskning.kjerne oslo               # trendhendelser
python -m backtest.forskning.korte oslo                # tilbakefallskandidater
python -m backtest.forskning.modell familie            # hver regelkombinasjon for seg
python -m backtest.forskning.modell wf                 # walk-forward
python -m backtest.forskning.modell robust             # følsomhet, Monte Carlo, kontostørrelser
python -m backtest.forskning.modell rutenett           # alle 972 regelkombinasjoner
python -m backtest.forskning.fyllkontroll hent         # kurser gjennom dagen
python -m backtest.forskning.fyllkontroll              # ville limitordrene blitt fylt?
python -m backtest.forskning.figur                     # figuren over
```

## Resultater

Kostnader i alle tall: kurtasje 0,15 % (minst 29 kr), kursglidning 0,07–0,5 % per vei etter aksjens omsetning på
alle markedsordre og auksjonshandler, salgssum tilgjengelig først dagen etter. «Fast konto» betyr at postene regnes
av 100 000 kr hele veien (gevinsten tas ut); «rentes rente» betyr at kontoen vokser, men med taket på 3 % av
aksjens dagsomsetning per post.

### Standardmodellen år for år (prosent av en fast konto på 100 000 kr)

| 2005 | 2006 | 2007 | 2008 | 2009 | 2010 | 2011 | 2012 | 2013 | 2014 | 2015 |
|---|---|---|---|---|---|---|---|---|---|---|
| +30,2 | +18,2 | +16,8 | +3,0 | +27,5 | +19,9 | +3,5 | +8,7 | +30,2 | +19,6 | −5,3 |

| 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|---|---|
| +16,9 | +8,5 | +10,2 | +16,3 | +25,1 | +39,5 | +22,1 | +6,9 | +23,2 | +7,3 | +34,6 |

Med rentes rente: 15,0 % per år (100 000 kr → ca. 2,2 mill. kr), største nedtur −20,4 % (januar–mars 2020, ny topp etter
åtte måneder). Åtte nedturer på over 10 % på 22 år; den lengste tok 16 måneder fra topp til ny topp.
Første halvdel (2005–2015) 16,3 % per år, andre halvdel (2016–2026) 13,8 %.
Rullerende 12-månedersperioder på fast konto: pluss i 94 %, den dårligste −10,0 %.

### Walk-forward 2010–2026

For hvert år velges reglene som gjorde det best i årene før (alle tidligere år eller de fem siste, tre ulike mål).
Året selv er aldri med i valget.

| Regler velges blant | Per år (rentes rente) | Største nedtur | År med pluss | Verste år | Fast konto: snitt per år |
|---|---|---|---|---|---|
| Kjernen: 3 × 27 kombinasjoner, seks valgmåter | 11,1–14,5 % | −18,4 til −18,9 % | 88–94 % | −0,6 til −7,0 % | 11,3–15,6 % |
| Hele familien: 36 × 27 kombinasjoner, seks valgmåter | 8,3–11,7 % | −18,2 til −42,5 % | 71–94 % | −2,9 til −21,4 % | 8,6–14,5 % |
| Standardmodellen uten omvalg | 15,9 % | −19,0 % | 94 % | −2,9 % | 16,9 % |

Alle rullerende treårsperioder ga pluss i kjernen. «Kjernen» er de tre valgene som ga minst nedtur i hver eneste krise
(2011, 2015, 2018, 2020, 2022): limit minst 1 ATR under sluttkurs, salg på første sprett, sterkeste aksje først.
Uten dem kan regelvalget lande på varianter som tapte over 30 % i mars 2020 – derfor er de låst.

### Alle regelkombinasjoner (2005–2026, rentes rente)

| Utvalg | Antall | Per år: median (lavest–høyest) | Nedtur: median (verst) | Pluss i begge halvdeler |
|---|---|---|---|---|
| Alle kombinasjoner | 972 | 11,3 % (5,4–15,5) | −25,7 % (−41,2) | 100 % |
| Kjernen | 81 | 14,4 % (10,8–15,5) | −19,0 % (−21,1) | 100 % |
| Kjernen, bare tilbakefall (4 × 25 %) | 3 | 13,6 % (10,5–14,3) | −19,3 % (−20,7) | 100 % |
| Kjernen, bare trend (8 × 12,5 %) | 27 | 15,4 % (9,3–17,5) | −29,9 % (−36,4) | 100 % |
| Kjernen, 60 % tilbakefall / 40 % trend (8 × 5 %) | 81 | 15,6 % (11,4–18,2) | −19,7 % (−23,2) | 100 % |

Ingen av de 972 kombinasjonene tapte penger, verken i første eller andre halvdel. Mer trend gir litt høyere
avkastning og større nedturer; bare trend gir tapsår i mer enn hvert fjerde år.

### Følsomhet (standardmodellen, 2005–2026, rentes rente; grunntilfellet er 15,0 % per år og −20,4 %)

| Endring | Per år | Største nedtur | År med pluss |
|---|---|---|---|
| Start i 2008 / 2011 / 2014 / 2017 / 2020 / 2022 | 15,5 / 16,1 / 17,2 / 21,3 / 26,0 / 22,1 % | −12,7 til −19,6 % | 92–100 % |
| Dobbel / tredobbel kursglidning | 13,2 / 10,7 % | −20,4 % | 91 / 82 % |
| Kurtasje 0,30 %, minst 49 kr | 12,5 % | −20,6 % | 91 % |
| Bare aksjer med omsetning ≥ 3 / 5 / 10 mill. kr per dag | 14,9 / 11,7 / 11,1 % | −21,2 / −23,8 / −21,7 % | 95 / 77 / 86 % |
| Uten de 1 % / 5 % beste handlene | 13,0 / 9,2 % | −20,4 / −24,7 % | 91 / 77 % |
| Bare tilbakefallsbeinet / bare trendbeinet | 12,6 / 3,8 % | −17,1 / −9,0 % | 91 / 68 % |
| Monte Carlo: 25 % tilfeldige signaler borte, 300 kjøringer | 12,4–15,4 % (5–95 %) | −17,4 til −25,8 % | alle kjøringer i pluss |
| **Limiten må brytes med 0,3 / 0,5 / 1,0 % for å fylles** | 11,4 / 8,3 / 6,3 % | −20,2 / −30,4 / −21,8 % | 86 / 68 / 73 % |
| **Kjøp aldri til bedre kurs enn limiten** | 13,5 % | −23,6 % | 95 % |
| **… og limiten må brytes med 0,3 / 0,5 %** | 9,8 / 6,7 % | −22,5 / −30,3 % | 82 / 64 % |
| **Verken kjøp eller salg til bedre kurs enn limiten** | 9,9 % | −26,2 % | 77 % |

Fast konto etter størrelse (snitt per år): 50 000 kr +10,9 %, 100 000 kr +17,4 %, 200 000 kr +17,8 %,
500 000 kr +16,8 %, 1 mill. kr +15,0 %.

### Samme tilbakefallsregel i andre markeder (brutto per fylt handel, ingen tilpasning)

| Marked | Handler | Snitt | Treff | 2005–2015 | 2016–2026 |
|---|---|---|---|---|---|
| Oslo | 3 840 | +1,90 % | 75 % | +1,92 % | +1,89 % |
| Stockholm | 7 578 | +1,13 % | 71 % | +1,47 % | +0,88 % |
| København | 2 801 | +1,26 % | 73 % | +1,50 % | +1,00 % |
| Helsinki | 2 352 | +0,82 % | 69 % | +1,10 % | +0,56 % |
| USA | 46 749 | +0,78 % | 68 % | +1,00 % | +0,66 % |

Effekten finnes i alle fem markeder og begge tiår. Den er sterkest i Oslo og har blitt svakere de andre stedene.
Det er et varsel om at den kan krympe i Oslo også.

## Det svakeste punktet: blir limitordrene fylt?

Testen på dagskurser regner en kjøpslimit som fylt når dagens laveste kurs gikk under limiten. De beste handlene er
nettopp de der kursen så vidt var nedom og snudde – og det er de det er mest usikkert om vi får. Dette er kontrollert
på tre måter:

**1. Kurser gjennom dagen (timeskurser januar 2024–desember 2026, 701 fylte ordre i testen):**

| Hva kursene gjennom dagen viser | Andel av ordrene | Snitt per handel | Andel av gevinsten |
|---|---|---|---|
| Minst hele ordren ble omsatt under limiten (målt volum) | 86 % | +1,4 % | 68 % |
| Aksjen åpnet under limiten (fylt i åpningsauksjonen), ellers lite volum | 3 % | +3,8 % | 7 % |
| Under limiten bare i dagens første time, der volumtall mangler | 8 % | +4,5 % | 20 % |
| Mindre enn ordren omsatt under limiten | 2 % | +2,9 % | 3 % |
| Kursen var ikke under limiten gjennom dagen i det hele tatt | 1 % | +3,5 % | 2 % |

Når bare den delen av hver ordre som det faktisk var volum til regnes med, står 84–93 % av testgevinsten igjen
(avhengig av hvor strengt volumkravet settes). Regnes i tillegg alle kjøp i åpningsauksjonen til limitkursen i stedet
for åpningskursen, står 68–74 % igjen.

**2. Stikkprøver mot TradingView** (første time, der Yahoo mangler volum): Thor Medical 7.4.2025, Kid 8.4.2025,
SATS 23.12.2025, Vow 18.11.2026 og Oncoinvent 23.9.2026 hadde rikelig omsetning under limiten. poLight 26.9.2025 var
på grensen. Norske Skog 19.2.2026 åpnet på 20,00 med bare ca. 1 700 aksjer omsatt det første kvarteret og gikk rett
opp 4 % – der ville vi i beste fall fått en liten del av ordren, mens testen regner fullt kjøp og +6 %.

**3. Strenge varianter av hele testen** (de fire nederste linjene i følsomhetstabellen). Selv når ordrene bare fylles
etter at kursen har gått 0,3 % gjennom limiten og aldri til bedre kurs enn limiten, gir modellen 9,8 % per år.

Konklusjon: de fleste kjøpene er reelle, men en del av de aller beste er det ikke. Derfor er forventningen satt til
10–14 % per år, ikke 17 %. Prøveperioden skal måle nettopp dette (`kveld --lagre` og `kveld --etterkontroll`).

## Testet og forkastet

- **Ren dagshandel** (åpningsbrudd, momentum, reversering, gap; timeskurser tre år, Oslo og USA): alle varianter
  taper etter kostnader på ca. 0,4 % per handel.
- **Gap-handel og korte hold (5–20 dager) etter brudd:** ingen holdbar fordel.
- **Eksplosjonsdager, flagg, dobbel bunn:** ingen holdbar fordel som inngang alene.
- **Higher highs/higher lows og VCP:** fungerer som trendinngang, men ikke bedre enn enkelt 40-dagers brudd.
- **USA:** svakere effekt, valutaveksling 0,25 % per vei og minstekurtasje 49 kr spiser det meste.
- **I tilbakefallsbeinet:** stop-loss på 15 %, størrelse etter svingning, «brems» når kontoen faller, maks én ny ordre
  per dag og markedsfiltre – alt ga dårligere eller ikke bedre forhold mellom avkastning og nedtur.
- **I trendbeinet:** trege markedsfiltre (200-dagers snitt, markedsbredde) hjalp ikke; det raske (OBX over 50-dagers) gjorde.

## Datafeil som ble funnet og rettet underveis

- Yahoos justerte kurser inneholdt utbytter som aldri er betalt (kunstige kursfall). Rettet – men de lagrede
  kursene i `data/` i dette repoet bruker samme justering og kan ha de samme feilene.
- Dager uten omsetning, gale åpnings- og bunnkurser og dobbeltførte aksjer (A/B, navnebytter) er renset bort.
- Rensingen fjernet først også *ekte* kollapser (f.eks. Ultimovacs 7.3.2024 fra 1 188 til 87 kr, bekreftet mot
  TradingView). Det skjulte reelle tap og er rettet: krakk etter et kjøp teller nå som tap.
- Hovedindeksen OSEBX lå i aksjelisten og ble behandlet som en aksje (én handel på 22 år). Fjernet.
- Kontoen fikk først vokse inn i aksjer den var for stor for. Rettet med taket på 3 % av dagsomsetningen.

## Forbehold

1. **Historisk test, ingen garanti.** Reglene er funnet på de samme årene som de er testet på. Walk-forward
   og 972 kombinasjoner demper faren for tilfeldige treff, men fjerner den ikke.
2. **Fylling av limitordre** (se over) er den største usikkerheten.
3. **Avnoterte selskaper mangler** i Yahoos data (konkurser, oppkjøp). Det gjør historikken litt for pen.
4. **Fordelen ligger delvis i små aksjer.** Med bare aksjer over 5 mill. kr i dagsomsetning faller resultatet til
   ca. 12 % per år og hvert fjerde–femte år gir tap. Modellen tåler ikke store beløp.
5. **Krakk:** i mars 2020 falt kontoen 20 % på sju uker. Slik vil skje igjen.
6. **Enkeltaksjer kan kollapse.** Verste tilbakefallshandel i testen var −49 % (Endúr 2017); med 20 % av kontoen
   i posten er det −10 % på kontoen på én handel.
7. **Fordelen kan krympe** når flere handler på samme måte, slik den har gjort i Sverige, Danmark, Finland og USA.
8. **Kostnadene er Nordnets priser slik de sto i desember 2026** (Mini 0,15 %/29 kr). Sjekk prislisten.
9. **Skatt er ikke regnet med.** På aksjesparekonto utsettes skatten til uttak.

## Demokonto (papirhandel fram til Nordnet-koblingen er klar)

`demo.py` fører en tenkt konto på 100 000 kr dag for dag etter modellens regler, startet 21.12.2026.
Hver kveld sjekkes gårsdagens ordre mot dagens faktiske kurser (fylt/ikke fylt), salg føres, og nye ordre lages.
Alt lagres i `backtest/forskning/demo/`: `logg.csv` (hver kjøp, salg og ordre som ikke ble fylt), `poster.csv`,
`ordre.csv` (ordre for neste dag) og `dag.csv` (kontoverdi per dag). En planlagt oppgave kjører dette hverdager etter børsslutt.

```bash
python -m backtest.forskning.hent_data oslo indekser && python -m backtest.forskning.demo
```

Demokontoen bruker samme fyllingsregel som testen (laveste kurs under limiten), så den måler om modellen
treffer framover, ikke om Nordnet ville fylt ordren. Det siste må måles med ekte ordre.

## Veien videre

1. **Prøveperiode (2–3 måneder):** kjør kveldsrutinen hver kveld og legg inn ordrene med små beløp. Før inn hva som
   faktisk ble fylt. Målet er å se om minst 8 av 10 av modellens kjøp også blir kjøp hos Nordnet, til omtrent samme kurs.
2. **Full størrelse** hvis fyllingen holder. Følg reglene uten unntak; vurder modellen på nytt hvis kontoen faller
   mer enn 25 % fra toppen (verre enn alt testen har vist).
3. **Automatisering** når Nordnets MCP-kobling er klar: kveldsrutinen lager allerede ordrelisten; koblingen trenger
   bare å legge inn og stryke ordre. Tvilstilfeller (utbytte, enten-eller-nyheter) bør fortsatt avgjøres manuelt.

## Filer

| Fil | Innhold |
|---|---|
| `modell.py` | Reglene (M_STD, T_STD, STR), walk-forward, rutenett og følsomhetstester |
| `kveld.py` | Kveldsrutinen: morgendagens ordreliste og etterkontroll |
| `konto.py` | Kontosimulatoren (to bein, kontantreserve, kurtasje, kursglidning, omsetningstak) |
| `korte.py`, `kjerne.py` | Tilbakefallskandidater og trendhendelser fra dagskurser |
| `fyllkontroll.py` | Kontroll av limitfyll mot kurser gjennom dagen |
| `hent_data.py`, `hent_intradag.py` | Nedlasting og rensing av kurser |
| `studie.py`, `intradag.py` | Hendelsesstudien og dagshandelstestene (forkastet) |
| `figur.py` | Figuren over |
| `resultater/` | Alle tabeller som CSV, hver handel i standardmodellen og walk-forward, kontokurver |
