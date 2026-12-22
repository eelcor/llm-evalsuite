# 03_verslag: vergaderverslag uit een automatisch transcript

## Wat het meet

Kan een taalmodel uit een transcript van spraakherkenning een zakelijk verslag maken dat klopt? De casus is
een fictief projectoverleg van gemeente Voorbeeldstad (herinrichting Marktplein, groene daken): 6 deelnemers,
ruim 5.500 gesproken woorden, ongeveer 50 minuten. Sprekers zijn alleen labels (SPREKER_A..F); wie wie is,
blijkt uit het gesprek. Het transcript bevat de gewone fouten van spraakherkenning: verhaspelde namen en vaktermen,
stopwoorden, afgebroken woorden, door elkaar praten en onverstaanbare stukken. De opdracht aan het model is één
gewone vraag om een verslag met aanwezigen, bespreking per agendapunt, besluiten en actiepunten.

De gouden standaard (`data/gouden.json`) bevat 40 kernfeiten, 6 besluiten, 7 actiepunten (wat, wie, wanneer),
11 verhaspelde vormen, een correctie later in het gesprek (40 wordt 45 parkeerplaatsen), een voorstel waarover
**niet** is besloten en een punt waarover men het oneens blijft. Alles wordt per verslag deterministisch geteld:

| maat | betekenis |
|---|---|
| `kernfeiten_gedekt` | aandeel kernfeiten in het verslag (belangrijkste maat, altijd naast de lengte lezen) |
| `lengte_woorden_gem`, `kernfeiten_per_100_woorden_gem` | lengte en feitendichtheid |
| `besluiten_juist` | besluiten die als besluit in het verslag staan |
| `actiepunten_juiste_eigenaar` / `_termijn`, `toeschrijvingsfouten` | actiepunt bij de juiste persoon en met de juiste datum; fout = bij een andere aanwezige |
| `niet_besluit_als_besluit` | het voorstel dat niet is besloten, staat toch als besluit |
| `oude_waarde_als_eindwaarde` | de gecorrigeerde waarde staat in de oude vorm |
| `getallen_niet_in_transcript_gem` | getallen in het verslag die niet in het transcript staan (verzonnen of zelf uitgerekend) |
| `verhaspelingen_overgenomen_gem` | fouten van spraakherkenning letterlijk overgenomen |
| `vaste_onderdelen`, `aanwezigen_genoemd`, `afwezige_als_aanwezig`, `sprekerlabels_gem` | vorm en aanwezigen |
| `engelse_woorden_gem`, `vreemd_schrift_gem`, `procestekst_gem` | taalzuiverheid en tekst over het eigen werkproces |
| `..._ter_info` | zinslengte en letterlijke overname uit het transcript: alleen ter informatie |

## Draaien

```
python3 run.py zelftest 03                                  # zonder netwerk: bewijst dat de scoring klopt
python3 run.py run 03 --arm model-a --runs 3                # elke run een andere seed
python3 run.py run 03 --arm model-b --runs 3
python3 run.py vergelijk resultaten/verslag-model-a-*.json resultaten/verslag-model-b-*.json
python3 run.py blind maak resultaten/verslag-model-a-<datum>.json resultaten/verslag-model-b-<datum>.json
```

Opties: `--optie temperature=0.6`, `top_p=0.95`, `max_tokens=12000`, `seed=4100`, `runs=N`. `--snel` doet één run op
de hoofdcasus. De opdracht met transcript is ongeveer 10.000 tot 11.000 tokens; met `max_tokens=12000` heeft het
endpoint dus minstens 24.000 tokens context nodig. Denkende modellen hebben dat budget echt nodig.

## Uitslag lezen

- **Een feitentelling beloont lengte.** Een verslag dat twee keer zo lang is, haalt makkelijk meer feiten. Lees
  `kernfeiten_gedekt` daarom altijd samen met de lengte en de dichtheid, en laat juistheid, toeschrijving en taal
  blind beoordelen (`run.py blind maak`). De beoordelaar krijgt het transcript als bron en moet elk verzinsel en elke
  verkeerde toeschrijving letterlijk citeren. Een oordeel van een taalmodel heet altijd MODELOORDEEL.
- Voor een gemeente wegen fouten zwaarder dan weglatingen: een actiepunt bij de verkeerde persoon, een besluit dat
  niet genomen is of een verouderd getal komt zo in de stukken. Bekijk bij elke fout het citaat in de items.
- `getallen_niet_in_transcript` kan ook een correct uitgerekend getal zijn (een percentage of een som). Kijk naar de lijst.
- Meetfouten (leeg of afgekapt antwoord, serverfout) tellen niet als score. Veel meetfouten: verhoog `max_tokens` of de context.
- De lijsten per run (`kernfeiten_per_run`) tonen de spreiding tussen runs. Bij een kleine n zegt een verschil weinig.

## Valkuilen

- **Eén casus kan misleiden.** Een model kan toevallig goed of slecht passen bij deze ene vergadering. Test voor een
  besluit meerdere vergaderingen: andere soorten overleg, lengtes, aantallen sprekers en geluidskwaliteit.
- **Terugkerende formulering.** Staat dezelfde zin in alle verslagen? Controleer of hij niet uit je eigen opdracht
  komt. De uitslag meldt zinsdelen die in elk verslag staan en of ze uit de opdracht komen.
- **Zeg het antwoord niet voor.** Zet nooit namen bij sprekerlabels of de juiste vorm van verhaspelde woorden in de
  opdracht: dan meet je je prompt, niet het model.
- De scoring is heuristiek: toeschrijving per zin, tabelrij of groepskop. Bij ongebruikelijke opmaak kan een eigenaar
  als 'geen' tellen. Kijk bij twijfel in de items en in het blinde oordeel.

## Eigen casus toevoegen

Maak `data/casussen/<naam>/` met `transcript.txt` (regels `[uu:mm:ss] SPREKER_X: tekst`) en `gouden.json` met
dezelfde opbouw als `data/gouden.json`. De suite pakt de map automatisch mee (niet met `--snel`). Gebruik een nagespeeld
of zorgvuldig geanonimiseerd transcript, nooit een opname met echte persoonsgegevens. Laat een tweede persoon de
gouden standaard nalopen, schrijf een perfect verslag en controleer dat dat de maximale score haalt voordat je
modellen vergelijkt. Verhoog daarna `VERSIE` in `suite.py`.

## Wat het NIET meet

- De spraakherkenning zelf: het transcript is gegeven.
- Huisstijl, toon en of de lengte past bij de lezer.
- Getallen in woorden en verzonnen besluiten of acties buiten de gouden lijst: alleen het blinde oordeel ziet die.
- Of een verslag geschikt is om te delen (privacy, gevoeligheid). Snelheid en doorvoer meet een andere suite.
