# 01 nl-taal — Nederlandse taalkennis en vrij schrijven

## Wat meet het?

**Deel A, kennis (28 korte vragen).** d/t-spelling, de/het, meervoud, verkleinwoord, spreekwoorden,
synoniem/antoniem, aardrijkskunde, staatsinrichting (gemeenteraad, college van B&W, provincie,
waterschap), rekenen in woorden en redeneren met datum en tijd. Een antwoord is goed als er een
geaccepteerde vorm in staat en geen foute vorm. De lijsten zijn breed: "Leeuwarden" en "Ljouwert",
"12" en "twaalf", "ideeën" en "ideeen", "22.15 uur" en "22:15" tellen allemaal.

**Deel B, vrij schrijven (6 opdrachten x 5 seeds).** Nieuwsbericht, brief aan bewoners, korte
toelichting voor de raad, samenvatting van een gegeven alinea, uitleg aan een nieuwe collega en een
bericht voor sociale media, allemaal over verzonnen onderwerpen in Voorbeeldstad. Per tekst, zonder
taalmodel als beoordelaar:

| maat | wat |
|---|---|
| vreemd schrift | tekens uit bijv. Chinees, Cyrillisch of Arabisch schrift in het antwoord |
| Engelse functiewoorden | "the", "and", "which" en dergelijke in een Nederlandse tekst |
| lengte | binnen de gevraagde marge, met 10% speling |
| opmaak | kopjes, opsommingen, vet of tabellen terwijl lopende tekst gevraagd is |
| herhaalde zinsopeningen | twee of meer zinnen die met dezelfde drie woorden beginnen als een eerdere zin |
| heuristische fouten | een kleine lijst veelvoorkomende fouten: "hun hebben", "groter als verwacht", "ik wordt", "wordt jij", "u heb", "me fiets", "is gebeurt" |
| leesbaarheid | gemiddelde zinslengte (ter informatie) |

Taalzuiverheid wordt gemeten op het **antwoord**, niet op de denktekst. Een model mag in het Engels
denken; dat staat apart in de uitslag en telt niet mee.

## Draaien

    python3 run.py zelftest 01                       # zonder netwerk: bewijst dat de scoring klopt
    python3 run.py run 01 --arm model-a              # volledig: 28 vragen + 30 teksten
    python3 run.py run 01 --arm model-a --snel       # klein: 10 vragen + 2 opdrachten x 2 seeds
    python3 run.py run 01 --arm model-a --optie temperatuur=0.7 --optie seeds=5 --optie max_tokens=8192

Andere opties: `temperatuur_kennis` (standaard 0), `lengte_marge` (standaard 0.1). Twee armen
vergelijken: `python3 run.py vergelijk resultaten/a.json resultaten/b.json`. Blind laten beoordelen
op taal, helderheid en opdracht: `python3 run.py blind maak a.json b.json`.

## De uitslag lezen

- `kennis_goed` staat bovenaan; `kennis_per_soort` in het JSON-bestand laat zien waar de fouten zitten.
- `teksten_zonder_bevinding`: teksten zonder één van de bevindingen hierboven. Per maat staat er een
  aparte telling onder.
- Alle aandelen staan als k/n met een 95%-betrouwbaarheidsinterval. Met 30 teksten is het interval
  breed: een verschil van 2 of 3 teksten tussen armen zegt weinig. `run.py vergelijk` zet er een
  exacte toets van Fisher bij.
- Meetfouten (leeg, afgekapt, HTTP-fout, denken zonder antwoord) staan apart en tellen niet als
  score. Veel meetfouten? Verhoog `max_tokens` of zet de denkstap lager; de uitslag zegt dan weinig.

## Valkuilen

- **Temperatuur beïnvloedt taalfouten.** Een hogere temperatuur geeft meer variatie en meer fouten.
  Vergelijk armen alleen bij gelijke temperatuur en gelijk aantal seeds; de instellingen staan in de uitslag.
- **Zet de lijst met fouten nooit in de prompt.** Dan meet je of het model die lijst kan ontwijken,
  niet hoe het schrijft.
- Een veelvoorkomende valkuil bij kennisvragen is een te smalle antwoordlijst: een correct antwoord
  in een andere schrijfwijze wordt dan fout gerekend. Voeg bij nieuwe items altijd varianten toe.
- Noemt een antwoord ook een foute vorm ("de of het", "wordt, niet word"), dan telt het als fout:
  wie alle opties noemt, kiest niet. De prompt vraagt daarom om alleen het antwoord.
- Een te krap tokenbudget bij een denkend model geeft lege antwoorden. Dat is een meetfout, geen
  slechte score.

## Wat het NIET meet

- Geen volledige taalkeuring: de foutenlijst is een **heuristiek**. Hij mist de meeste fouten en kan
  heel soms onterecht aanslaan (bijvoorbeeld bij een ongewone zinsbouw). Gebruik de blinde
  paarvergelijking, liefst met menselijke beoordelaars, voor het echte taaloordeel.
- Niet of de inhoud klopt of verzonnen feiten bevat (alleen indirect via het blinde oordeel).
- Niet of een tekst geschikt is voor taalniveau B1; daarvoor is suite 04.
- Kennis buiten de 28 items: een hoge score betekent niet dat het model alles over spelling of
  staatsinrichting weet.
