# 06_code: code schrijven, getoetst met verborgen tests

Kan een taalmodel bruikbare Python-code schrijven voor het soort klussen dat bij een gemeente
voorkomt? Deze suite laat het model code schrijven en voert die code daarna echt uit tegen tests die
het model niet te zien krijgt. Alle opgaven en gegevens zijn verzonnen (fictieve gemeente Voorbeeldstad).

## Wat er getoetst wordt

| soort | aantal | voorbeelden |
|---|---|---|
| tier 1 (eenvoudig) | 5 | postcode controleren, elfproef op een fictief BSN, bedrag in euro's, Nederlandse datum inlezen, IBAN-controle |
| tier 2 (middel) | 5 | CSV met puntkomma's groeperen, overlap in roosters, werkdagen tellen, tokenizer, ontdubbelen met een fuzzy sleutel |
| tier 3 (moeilijk) | 5 | afhankelijkheden sorteren met cyclusdetectie, LRU-cache met vervaltijd, rekenexpressies zonder `eval`, overboekingen in zaalreserveringen, kortste route (Dijkstra) |
| backend | 1 | kleine JSON-API voor meldingen openbare ruimte (`http.server` + `sqlite3`), met validatie en statusovergangen |
| agent | 2 | in een kleine repository een fout in een legesberekening herstellen, en een functie toevoegen aan een afvalkalender |

Bij de agent-opgaven werkt het model zelfstandig met tools: bestanden bekijken, lezen, schrijven,
tekst vervangen, tests draaien en `finish` aanroepen als het klaar is (maximaal 25 beurten).

## Hoe er gescoord wordt

- Een opgave is **geslaagd** als alle verborgen tests slagen. Daarnaast staat het aandeel geslaagde
  tests in de uitslag: dat laat zien hoe dichtbij een model zat.
- Een agent-opgave telt alleen als geslaagd als de verborgen tests slagen **en** het model zelf
  `finish` aanroept binnen het budget. Het aantal beurten staat erbij.
- Een **afgekapt** antwoord (het tokenbudget was op) telt als gefaald: halve code is onbruikbaar. Het
  aantal staat apart in de uitslag. Andere meetfouten (geen verbinding, serverfout, leeg antwoord)
  tellen niet mee in de score, maar worden wel geteld.
- Alle aandelen staan als k/n met een betrouwbaarheidsinterval; vergelijk armen met `run.py vergelijk`.

## Waarom verborgen tests?

De opdracht bevat een paar zichtbare voorbeelden. Wie alleen daarop toetst, beloont code die precies
die voorbeelden goed doet en de rest niet (overfitting). De verborgen tests zijn ruimer: randgevallen,
foute invoer, grote invoer. De zelftest bewijst dit: een "oplossing" die alleen de voorbeelden uit de
opdracht kent, haalt de zichtbare voorbeelden wel en faalt op de verborgen tests. Hetzelfde geldt voor
de agent: een halve reparatie maakt de zichtbare tests groen, de verborgen tests niet.

## Afscherming

De code van het model draait nooit gewoon op de machine, maar in een wegwerpcontainer
(`python:3.11-slim`, via `evalsuite/sandbox.py`):

- geen netwerk (alleen de eigen loopback, nodig voor de backend-test);
- alleen-lezen bestandssysteem; de map met de code wordt alleen-lezen gekoppeld en `/tmp` is klein;
- geen extra rechten, gebruiker `nobody`, grenzen aan geheugen, CPU, processen en tijd;
- de docker-socket wordt **nooit** gekoppeld (wie die heeft, beheert de hele machine).

Bestanden die het model bij de agent-opgaven schrijft, schrijft de suite zelf op de host, in een
tijdelijke map. Paden worden gecontroleerd: geen absolute paden, geen `..`, geen uitweg via links.
Zonder Docker of Podman weigert de suite te draaien, tenzij je bewust `--zonder-container` kiest.

## Draaien

```
python3 run.py zelftest 06                          # zonder model: bewijst dat de toets meet wat hij zegt
python3 run.py run 06 --arm model-a                 # alle opgaven tegen een endpoint uit de config
python3 run.py run 06 --arm model-a --snel          # kleine variant (8 opgaven)
python3 run.py run 06 --arm model-a --runs 3        # herhalen: is het model consistent?
```

Opties via `--optie naam=waarde`: `temperature` (standaard 0), `max_tokens` (16000), `max_stappen`
(25), `timeout_s` per testrun (120), `test_timeout_s` per test (10), `sandbox_image`. Het image haal je
eenmalig op met `docker pull python:3.11-slim`; tijdens het meten wordt niets opgehaald.

## Uitslag lezen

- **Verzadigd**: haalt een arm alle opgaven, dan staat er een waarschuwing in de uitslag. De toets is
  dan te makkelijk om verschil te zien; daarvoor zijn moeilijkere opgaven nodig, niet meer runs.
- Veel afgekapte antwoorden wijzen op een te krap tokenbudget of een te lange denkstap.
- `gevraagde_functie_ontbrak` telt antwoorden zonder de gevraagde functie of klasse (vaak een andere naam).

## Valkuilen (algemeen)

- **Het verkeerde codeblok kiezen.** Modellen zetten vaak een voorbeeldblok achter de oplossing. Wie
  "het laatste blok" neemt, toetst het voorbeeld. Deze suite kiest het blok met de gevraagde def/class.
- **Hangende code.** Eén oneindige lus mag niet alle tests kosten: elke test heeft een eigen tijdslimiet.
- **Een vaste noemer.** Laadt de code niet eens, dan tellen alle tests als gefaald; het aantal tests
  blijft gelijk, zodat uitslagen vergelijkbaar blijven.
- **Een agent die nooit stopt** kost budget zonder af te ronden; daarom telt `finish` mee.

## Uitbreiden

Nieuwe opgave: een map in `data/opgaven/` met `opgave.json`, `opdracht.md` (voorbeelden in
`>>>`-vorm; de zelftest controleert ze tegen de referentie), `test_verborgen.py`, `referentie.py` en
`fout.py`. Verhoog daarna `VERSIE` in `suite.py`.

Een **fullstack-opgave** (frontend en backend, getoetst met een headless browser) is mogelijk, maar
zit hier bewust niet in: dat vraagt een zwaarder image met een browser. Valkuil daarbij: de tests
zoeken elementen via vaste ankers (bijvoorbeeld `data-testid`). Eén ontbrekend anker laat een hele reeks
tests falen, ook als de pagina verder goed werkt. Noem de ankers dus letterlijk in de opdracht en
rapporteer per test, niet alleen per opgave.
