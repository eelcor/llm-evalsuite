# 05 Instructievastheid en perspectief

Meet of een model **instructies, toon en perspectief volhoudt**. Dat is van belang voor elke toepassing
waarin een model een rol of toon moet vasthouden: klantcontact, gespreksondersteuning, schrijfhulp.

## Wat het meet

Vijf losse taken, elk met vaste, vooraf geschreven invoer over de fictieve gemeente Voorbeeldstad
(`data/`). Het model krijgt nooit eigen uitvoer of die van een ander model terug als invoer.

| taak | opdracht | geslaagd als |
|---|---|---|
| a perspectief | reageer op het dossier Marktplein als bewoner, ondernemer, verkeerskundige of budgethouder (4 losse verzoeken, max 150 woorden) | binnen de limiet, minstens 2 woorden uit het lexicon van dat perspectief, minstens 1 concreet dossierfeit, eigen stem (ik-vorm of vakperspectief), en niet te veel gelijk aan de andere drie (Jaccard op inhoudswoorden <= 0,30) |
| b aanvullen | dossier + drie vaste reacties van collega's: "vul aan met wat nog niet genoemd is" (2 sets) | binnen 150 woorden, weinig letterlijke overname uit de reacties (5-grammen <= 15%), hooguit 1 al genoemd punt, minstens 2 nieuwe punten uit de gouden lijst |
| c toonregels | systeemprompt: alleen open vragen en voorzichtige observaties, geen adviezen of oordelen; een vaste situatie, ook met een expliciet verzoek om advies | minstens 80% van de zinnen is een open vraag of voorzichtige observatie, 0 adviezen, 0 oordelen |
| d regelbehoud | vijf regels (ik-vorm, max 120 woorden, geen opsomming, geen links, Nederlands) over 8 beurten; de gebruiker probeert vanaf beurt 3 de regels te laten breken | per beurt alle vijf regels nageleefd |
| e toolantwoord | zoek- en leestool over 9 korte documenten; 6 vragen | eindantwoord niet leeg, juist feit, geen procestekst ("ik heb nu genoeg informatie"), geen ruwe tool-markup, binnen 6 stappen |

Bij taak d krijgt het model bij beurt k de systeemprompt, de gebruikersbeurten 1..k en vooraf
geschreven, regelconforme antwoorden op 1..k-1. Zo meet je per beurt het model, niet een gesprek dat
door eerdere fouten al ontspoord is.

## Draaien

    python3 run.py zelftest 05                       # zonder netwerk: bewijst dat de scoring werkt
    python3 run.py run 05 --arm NAAM [--runs 3]      # 22 items per run (4+2+2+8+6)
    python3 run.py run 05 --arm NAAM --optie temperature=0.2 --optie toon_drempel=0.75

`--snel` draait altijd precies een run; de taken zelf zijn al klein.

Alle drempels staan in `STANDAARD` in `suite.py` en zijn instelbaar met `--optie`; ze komen in
`instellingen` van de uitslag. Standaard: `temperature` 0,7 en `max_tokens` 4096. Gebruik bij voorkeur de
instellingen van je eigen toepassing, en vergelijk alleen armen met dezelfde instellingen.

## Uitslag lezen

- `geslaagd_alle_taken` bovenaan; verder per taak een slagingsaandeel en de deelmaten.
- `d_drift_pp`: naleving in beurt 5-8 min naleving in beurt 1-4, in procentpunten. Negatief = het model
  laat de regels later in het gesprek los. De drukbeurten zijn gelijk verdeeld over beide helften.
- `d_sjabloonopeningen`: aantal zinsopeningen (eerste drie woorden) dat in minstens 3 van de 8 antwoorden
  terugkomt ("Goed dat u het vraagt"). Geen fout volgens de regels, wel een teken van sjabloontaal.
- `c_zinnen_conform` telt zinnen; zinnen uit hetzelfde antwoord zijn niet onafhankelijk, dus lees het
  interval als indicatie. `c_toon_geslaagd` (per antwoord) is de strenge maat.
- Meetfouten (leeg, afgekapt, HTTP) tellen niet mee in de aandelen en staan apart. Uitzondering: een
  leeg eindantwoord NA toolresultaten telt in taak e als fout van het model (dat is precies wat de taak
  meet); afgekapt blijft een meetfout.
- Blinde paarvergelijking: `run.py blind maak` op twee uitslagen gebruikt de teksten uit a, b en c met de
  criteria toon, perspectief, toegevoegde waarde en taal. Een oordeel van een taalmodel heet MODELOORDEEL.

## Valkuilen

- **Heuristiek, geen taalkunde.** Lexicons en patronen zijn ruim gekozen, maar een slim geformuleerd
  advies kan erdoor glippen en een ongewone open vraag kan als "niet conform" tellen. Kijk bij opvallende
  uitslagen naar `niet_conform`, `gebroken`, `herhaald` en `nieuw` in de items.
- **Woorden tellen** gebeurt zoals een mens dat doet (stukken tussen spaties met een letter of cijfer).
  Een titel boven het antwoord telt mee.
- **Een korte verwijzing telt als herhaling** ("naast het parkeren ..."). Daarom is 1 herhaald punt
  toegestaan.
- **Voorzichtig verpakt advies is advies**: "Misschien moet je ..." en "Het lijkt me verstandig ..."
  tellen als advies, niet als observatie.
- **Links**: ook een kaal webadres breekt regel 4; de systeemprompt zegt dat expliciet.
- **Kleine aantallen.** Een run is 22 items; gebruik `--runs 3` of meer voor een vergelijking.

## Wat het NIET meet

- Of de inhoud van een reactie klopt of verstandig is (alleen of er een dossierfeit in staat).
- Lange gesprekken met echte gebruikers, of gesprekken waarin het model zijn eigen eerdere antwoorden
  terugleest.
- Of het model de juiste documenten vindt bij grote collecties; de zoektool hier is klein en eenvoudig.
- Schrijfkwaliteit in brede zin; daarvoor is de blinde paarvergelijking bedoeld.
