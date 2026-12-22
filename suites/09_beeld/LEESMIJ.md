# 09_beeld: beeldbegrip

Haalt een taalmodel met beeldinvoer de juiste gegevens uit een plaatje? De suite stuurt vijftien zelf
getekende beelden van de fictieve gemeente Voorbeeldstad naar het endpoint, elk met 2 tot 4 korte vragen.
Het gaat om gewoon gemeentewerk: een grafiek uit een raadsvoorstel aflezen, een getal uit een tabel of
formulier halen, een stempel of bord lezen, een schema volgen.

| soort beeld | wat er gevraagd wordt |
|---|---|
| staafdiagram, lijngrafiek, cirkeldiagram | hoogste en laagste, een waarde, het jaar van de daling, percentages optellen |
| staafdiagram met een as die niet bij 0 begint | waarden van de as aflezen, plus de valkuil "meer dan twee keer zo hoog?" |
| tabel, kassabon | een cel lezen, een kolomsom, het totaal na korting |
| formulier | ingevulde velden en het aangekruiste vakje |
| bord, schuine stempels, laag contrast, dichtbedrukte pagina | tijden, kenmerken, datums, één getal tussen veel tekst |
| stroomschema, plattegrond, kalender | de pijlen volgen, wat ligt naast wat, datum en weekdag |
| bijna gelijke getallen | 12.847 of 12.874: precies aflezen |

## Hoe de score werkt
- Het model zet elk antwoord op een eigen regel: `LABEL: antwoord`. De score per beeld is het aandeel goede
  deelvragen (0, 1/3, 2/3 of 1).
- Getallen, bedragen, tijden en datums worden genormaliseerd: `1.240` = `1240`, `€ 10,62` = `10.62 euro`,
  `20.00 uur` = `20:00`, `3 mei` = `03-05-2027`.
- Noemt het model bij een vraag ook een fout-maar-plausibel antwoord ("Oosterhaven of Kanaalzone", of een
  tweede getal uit de grafiek), dan telt die deelvraag niet. Gokken levert dus niets op.
- Een antwoord zonder de gevraagde vorm scoort 0 en wordt apart geteld (`zonder_antwoordvorm`). Kijk dan in
  de items of het model het wel wist.
- Meetfouten (leeg antwoord, afgekapt, HTTP-fout) tellen niet mee in de score en staan apart.

## De uitslag lezen
- `gemiddelde_score` (0 tot 1) staat bovenaan. `beelden_volledig_goed` en `deelvragen_goed` zijn tellingen,
  zodat `run.py vergelijk` er een betrouwbaarheidsinterval en een exacte toets op zet. Per soort zie je waar
  een model zwak is.
- **Verzadigd.** Heeft een arm alles goed, dan staat er een waarschuwing: de toets is dan te makkelijk om
  modellen van elkaar te onderscheiden. "Alles goed" betekent: voeg moeilijkere beelden toe, niet: dit model
  kan alles.
- Vijftien beelden is weinig. Een verschil van een of twee beelden zegt niets; kijk naar het interval.

## Waarom alleen zelf getekende beelden
- **Geen auteursrecht**: alles is getekend door `maak_beelden.py`; er zitten geen foto's, logo's of
  bestaande documenten in.
- **Geen persoonsgegevens**: geen gezichten, handtekeningen, echte formulieren of echte adressen.
- **Geen trainingsbesmetting**: de beelden en antwoorden bestonden nergens, dus een model kan ze niet uit
  het hoofd kennen. Na publicatie kan dat veranderen; maak dan varianten (andere waarden in het script).
- **Iedereen toetst dezelfde pixels**: de PNG's worden meegeleverd, met DejaVu-lettertype en zonder
  metadata. Het script is er om ze opnieuw te maken (`python3 suites/09_beeld/maak_beelden.py`, vraagt Pillow).

## Wat het niet meet (bewust)
Foto's van de echte wereld, handschrift, gezichten en scans van echte documenten. Daarvoor zijn echte beelden
nodig, en die horen om privacy en auteursrecht niet in een deelbare suite. Wil je dat toetsen, doe dat intern
met eigen, goedgekeurd materiaal. De suite meet ook geen snelheid.

## Draaien
    python3 run.py run beeld --arm model-a [--snel] [--optie ...]

- `--snel`: vijf beelden. `--optie items=alle` of `items=id1,id2` kiest zelf.
- `--optie max_tokens=8192` (standaard). Een model met denkstap kan bij de dichtbedrukte pagina zijn budget
  opmaken; dan zie je de meetfout "afgekapt" en moet dit omhoog.
- `--optie max_beeldzijde=768` verkleint de beelden vooraf (met de standaardbibliotheek, middeling per blok),
  voor endpoints met een maximum. De meegeleverde beelden zijn al gangbaar: hooguit 1280 px.
- `--optie beeld_detail=low|high` geeft `detail` mee aan het beelddeel (als het endpoint dat kent).
- Elk beeld gaat als content-delen: eerst de tekst, dan `image_url` met `data:image/png;base64,...`.
  Ondersteunt het endpoint geen beeldinvoer, dan krijg je HTTP-fouten (meetfouten) en een opmerking.
- Let op: sommige servers verkleinen beelden zelf. Kleine letters worden dan onleesbaar; dat is een
  eigenschap van de opstelling, niet alleen van het model. Vergelijk armen met dezelfde instellingen.

## Eigen beelden toevoegen
1. Teken het beeld bij voorkeur in `maak_beelden.py`, zodat iedereen het opnieuw kan maken. Alleen verzonnen
   inhoud en **geen persoonsgegevens**; geen foto's of scans van echte stukken.
2. PNG, hooguit 1280 px, zonder metadata. Voeg in `beelden/vragen.json` een item toe met `id`, `soort`,
   `bestand`, `breedte`, `hoogte`, `vraag` en `onderdelen` (per deelvraag: `label`, `vraag`, `soort` =
   getal/tekst/code/tijd/datum, `invul`, `orakel`, `goed`, `fout`, `varianten`), plus `foute_antwoorden`.
   `sha256` is optioneel.
3. `python3 run.py zelftest 09` controleert elke PNG (handtekening, afmetingen, geen tekst-chunks) en eist dat
   perfecte antwoorden minstens 0,98 halen en de foute antwoorden samen hooguit 0,5.
4. Verhoog `VERSIE` in `suite.py`: uitslagen van verschillende versies zijn niet vergelijkbaar.
