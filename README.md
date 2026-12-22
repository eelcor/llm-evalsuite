# llm-evalsuite

Werklasttests voor **lokale taalmodellen** bij een gemeente. Je toetst een model dat je zelf draait (op een
eigen server of in een eigen cloudomgeving) op het soort werk waarvoor je het wilt inzetten: Nederlandse
teksten schrijven, verslagen maken, herschrijven naar B1, gegevens uit beleidsstukken halen, code schrijven,
tools aanroepen, lange documenten lezen, beelden begrijpen. Daarnaast meet je snelheid en capaciteit.

Alle testdata is **verzonnen**. De teksten spelen zich af in de fictieve gemeente Voorbeeldstad, met fictieve
personen, organisaties en regelingen. Er zit geen echte vergadering, geen echt dossier en geen bestaand
document in.

> **Kort gezegd:** meten vóór geloven. Een demo, een ranglijst op internet of een indruk na vijf vragen
> zegt weinig over hoe een model zich gedraagt op jouw werk, met jouw server en jouw instellingen.

---

## Voor wie is dit?

- **Beleid en management.** Je wilt een onderbouwde keuze maken tussen modellen, of weten of een nieuw model
  beter is dan het huidige. Lees de paragrafen *Wat meten de suites?*, *Hoe lees je een uitslag?* en *Valkuilen*.
- **IT en beheer.** Je draait de tests, beheert de server en wilt weten wat een update of andere instelling
  doet. Lees ook *Snel starten*, *Veiligheid* en de `LEESMIJ.md` in elke suitemap.

## Wanneer gebruik je het?

- **Modelkeuze:** twee of meer modellen naast elkaar, met dezelfde instellingen.
- **Regressietoets:** na een update van het model, de serversoftware of de instellingen draai je dezelfde suites
  opnieuw en vergelijk je met de vorige uitslag.
- **Instellingen kiezen:** bijvoorbeeld welke denkstand (reasoning) nodig is, of welke temperatuur.
- **Capaciteit plannen:** hoeveel gelijktijdige gebruikers de server aankan, en hoe snel het dan nog is.

---

## Wat meten de suites?

| suite | wat het meet | soort meting | let op |
|---|---|---|---|
| `00_rook` | werkt het endpoint: tekst, denkstap gescheiden, streaming, code, tools, JSON | snel, eerst draaien | |
| `01_nl_taal` | kennis van Nederlandse taal en samenleving; kwaliteit van vrije teksten | deterministisch + blind oordeel | |
| `02_taalzuiverheid` | blijft het model in het Nederlands (geen vreemd schrift, geen Engels, geen lussen) | deterministisch | |
| `03_verslag` | verslag maken van een vergadertranscript met spraakherkenningsfouten | deterministisch + blind oordeel | lang transcript |
| `04_b1` | herschrijven naar taalniveau B1 met behoud van feiten | deterministisch + blind oordeel | |
| `05_instructievastheid_perspectief` | regels, toon en perspectief volhouden; schoon antwoorden na toolgebruik | deterministisch + blind oordeel | |
| `06_code` | code schrijven, getoetst met verborgen tests in een afgeschermde container | deterministisch | Docker of Podman nodig |
| `07_tools_json` | toolaanroepen en gestructureerde uitvoer (JSON, schema's) | deterministisch | toetst ook de server |
| `08_lange_context` | een feit terugvinden in een heel lang document | deterministisch | **draait alleen**, kan lang duren |
| `09_beeld` | grafieken, tabellen en tekst in beeld lezen | deterministisch | alleen voor modellen met beeld |
| `10_doorvoer` | snelheid, gelijktijdige gebruikers, verwerkingstijd van lange invoer | meting | **draait alleen** |
| `11_reasoning` | effect van denkstanden op juistheid, tijd en tokens | deterministisch | |
| `12_extractie` | entiteiten en relaties uit beleidsteksten halen als JSON | deterministisch | |

**Deterministisch** betekent: de score komt uit vaste regels (komt dit feit voor, klopt dit getal, slaagt deze
test), niet uit de mening van een ander taalmodel. Bij teksten waar regels tekortschieten, zet de suite een
**blind oordeel** ernaast (zie verderop). Elke suitemap heeft een eigen `LEESMIJ.md` met details.

---

## Snel starten

**Nodig:** Python 3.10 of nieuwer (alleen de standaardbibliotheek, niets te installeren), een
OpenAI-compatibel endpoint (bijvoorbeeld vLLM, de server van llama.cpp, Ollama of een andere server die
`/v1/chat/completions` aanbiedt), en voor `06_code` Docker of Podman met het image `python:3.11-slim`.

```bash
git clone <deze repository> llm-evalsuite && cd llm-evalsuite
```

**1. Eerst de zelftest.** Die bewijst zonder netwerk en zonder model dat elke suite meet wat hij belooft (zie
*Hoe weet je dat de tests zelf kloppen?*).

```bash
python3 run.py zelftest
```

**2. Endpoint instellen.** Voor één model kan het met env-variabelen:

```bash
export EVAL_BASE_URL=http://localhost:8000/v1 EVAL_MODEL=naam-van-het-model
```

Voor meerdere modellen (armen) kopieer je `config.voorbeeld.json` naar `config.lokaal.json` en vul je die in.
Dat bestand staat in `.gitignore`. Zet sleutels **niet** in dat bestand: `sleutel_env` is de *naam* van een
env-variabele waarin de sleutel staat.

**3. Rooktest, dan de rest.**

```bash
python3 run.py run rook --arm standaard
```

```bash
python3 run.py run alle --arm model-a --runs 3
```

`alle` draait alle suites behalve `08_lange_context` en `10_doorvoer`; die draai je apart, op een rustig moment:

```bash
python3 run.py run lange_context --arm model-a
```

Handige opties: `--snel` (kleine variant om te proberen), `--runs N` (herhalingen), `--max-parallel N`
(gelijktijdige verzoeken), `--optie naam=waarde` (suite-specifiek, zie de `LEESMIJ.md` van de suite).
Uitslagen komen in `resultaten/` als JSON en als leesbare markdown.

**4. Vergelijken.**

```bash
python3 run.py vergelijk resultaten/verslag-model-a-*.json resultaten/verslag-model-b-*.json
```

Voorbeelden van uitslagen staan in `voorbeelden/`. Die zijn gemaakt met een **nepmodel** en zeggen niets over
echte modellen; ze laten alleen zien hoe een uitslag eruitziet.

---

## Hoe lees je een uitslag?

**Aandelen met een interval.** Een score staat als `17/20 (85%, 95%-bi 64–95%)`. Het tweede deel is het
95%-betrouwbaarheidsinterval: bij 20 opgaven kan een ‘echte’ 85% ook 64% of 95% zijn. Twee modellen met 80% en
85% op 20 opgaven verschillen dus niet aantoonbaar.

**Vergelijken.** `run.py vergelijk` zet twee uitslagen naast elkaar met het verschil in procentpunten en een
p-waarde van de exacte toets van Fisher. Vuistregel: een p boven 0,05 betekent dat het verschil ook toeval kan
zijn. Een p onder 0,05 betekent niet dat het verschil groot of belangrijk is.

**Meetfouten.** Een leeg antwoord, een afgekapt antwoord of een serverfout telt **niet** als score, maar staat
apart onder *Meetfouten*. Dat zegt iets over de opstelling (te weinig tokens, een denkstap die het budget
opeet, een server die weigert). Veel meetfouten betekent: eerst de opstelling verbeteren, dan pas
conclusies trekken.

**Instellingen.** Elke uitslag legt de gebruikte instellingen vast (temperatuur, maximale lengte, enzovoort).
`vergelijk` waarschuwt als die tussen de armen verschillen: dan meet je (ook) de instelling.

**Verzadigd.** Haalt een model alles, dan staat er een waarschuwing. De toets is dan te makkelijk om verschil
te zien; je hebt moeilijkere opgaven nodig.

### Blind oordeel

Voor teksten (verslagen, B1, vrije teksten) is een telling van feiten niet genoeg: een langer verslag noemt
meer feiten, maar is daarom niet beter. Daarom kun je een **blinde paarvergelijking** maken:

```bash
python3 run.py blind maak resultaten/verslag-model-a-....json resultaten/verslag-model-b-....json
```

Dat maakt per opdracht een pakket met de twee teksten als *Tekst X* en *Tekst Y*, zonder modelnamen. Elk paar
komt twee keer voor, met X en Y omgedraaid; zo zie je of een beoordelaar vooral op positie kiest. De sleutel
(wie is X?) staat in een apart bestand dat de beoordelaar **niet** krijgt.

- **Door mensen:** geef collega's alleen de `pakket-*.md`-bestanden en laat ze per pakket een oordeel invullen
  volgens `oordeel-SJABLOON.json`. Dit is de beste toets, zeker met mensen uit de doelgroep.
- **Door een taalmodel:** zet een `beoordelaar` in de config en draai `run.py blind beoordeel <map>`.
  Zo'n oordeel heet in elk rapport **MODELOORDEEL**: het is geen meting, en als de beoordelaar hetzelfde model is
  als een van de armen, is het oordeel circulair (het model beoordeelt zichzelf).

Daarna telt `run.py blind tel <map>` de oordelen terug naar de armen.

---

## Werkwijze: zo meet je eerlijk

1. **Gelijke instellingen per arm.** Zelfde temperatuur, zelfde maximale lengte, zelfde denkstand, zelfde
   systeemprompt. Anders meet je de instelling in plaats van het model.
2. **Eén wijziging tegelijk.** Vergelijk je een nieuw model, verander dan niet tegelijk de serversoftware.
3. **Meerdere runs.** Taalmodellen geven bij elke run iets anders. Draai minstens drie runs en kijk naar de
   spreiding. Twee runs zijn alleen een eerste indicatie.
4. **A-B-A bij snelheid.** Meet A, dan B, dan nog eens A. Is A de tweede keer anders, dan is je meting niet stabiel.
5. **Niet optellen wat niet onafhankelijk is.** Runs met dezelfde seed zijn geen nieuwe waarnemingen.
6. **Eén casus kan misleiden.** Eén vergadering of één document zegt weinig. Test meerdere gevallen voordat je beslist.
7. **Deterministisch eerst, oordeel ernaast.** Laat een modeloordeel nooit de enige maat zijn.

---

## Valkuilen

Valkuilen die bij het testen van lokale modellen vaak voorkomen. De suites vangen ze waar dat kan.

**Opstelling en instellingen**
- **Denkstap eet het budget op.** Een model dat eerst ‘denkt’, kan alle tokens daaraan opmaken en dan een leeg
  antwoord geven. Gebruik ruime `max_tokens`. Een leeg antwoord is een meetfout, geen slecht antwoord.
- **Denktekst en antwoord apart houden.** Een model kan in het Engels denken en in het Nederlands antwoorden.
  Meet je de taal op de samengeplakte tekst, dan meet je de denkstap.
- **Temperatuur doet ertoe.** Een hogere temperatuur geeft meer variatie en vaak meer taalfouten. Gebruik de
  aanbevolen waarde van de modelmaker en dezelfde waarde voor alle armen.
- **Te hoge herhalingsstraf.** Een hoge `presence_penalty` kan een model laten ontsporen, tot een lus van één
  woord in een vreemd schrift toe.
- **Controleer of een opvallend patroon niet uit je eigen prompt komt.** Komt dezelfde formulering in alle
  antwoorden terug, kijk dan eerst naar je prompt of script.

**Scoren**
- **Antwoordlijsten breed maken.** Een goed antwoord in een andere schrijfwijze (de Friese plaatsnaam, cijfers in
  plaats van woorden) mag niet fout gerekend worden.
- **Diakrieten zijn geen vreemd schrift.** ‘Één’, ‘café’, het euroteken en emoji horen niet bij taallekkage.
- **Een feitentelling beloont lengte.** Zet de lengte ernaast en gebruik een blind oordeel.
- **Zet de fouten die je zoekt nooit in de prompt.** Dan train je het model op de toets.
- **Afgekapte code telt als gefaald.** Kies uit een antwoord het codeblok met de gevraagde functie, niet een
  voorbeeldblok dat erna komt.
- **Een toets die iedereen haalt, meet niets.** Bij 100% heb je moeilijkere opgaven nodig.

**Server en software**
- **Niet alles is het model.** Sommige servers verwerken toolaanroepen anders in een stream dan zonder stream,
  vooral bij parameters die meerdere typen toestaan. Sommige grammatica-engines behandelen JSON-objecten zonder
  `additionalProperties` als gesloten en negeren `strict: false`. Een schema dat strenger is dan de prompt, laat
  het model dan stil velden weglaten. Suite `07_tools_json` meldt dit apart als servereigenschap.
- **Eerste verzoek na een herstart is traag.** Warm de server op en gooi die metingen weg.

**Snelheid meten**
- **Varieer de prompts.** Eén herhaalde prompt bij temperatuur 0 maakt technieken als speculatieve decodering
  veel sneller dan in echt gebruik.
- **Vaste uitvoerlengte.** Metingen met verschillende `max_tokens` zijn niet vergelijkbaar. Korte uitvoer bij
  één gebruiker meet vooral de opstarttijd.
- **Meet ‘alleen’ en ‘onder last’ apart.** Een model dat alleen snel is, kan bij twintig gebruikers traag worden.
- **Stilvallen tijdens lange invoer.** Terwijl de server een lange prompt verwerkt, kunnen lopende antwoorden
  stilvallen. Het gemiddelde of de mediaan van de tijd tussen tokens verbergt dat; tel de tokens in dat venster.
- **Draai lange-context- en snelheidstests alleen.** Ander verkeer vertekent de tijden en kan het geheugen
  van de server laten vollopen. Het slot in deze suite beschermt alleen tegen runs uit dezelfde map.

**Beelden**
- **Ook de toets moet getoetst worden.** De beeldsuite controleert dat een perfect antwoord bijna alles haalt
  en een plausibel fout antwoord niet.

---

## Hoe weet je dat de tests zelf kloppen?

Elke suite heeft een **zelftest** (`python3 run.py zelftest`). Die draait de suite tegen een **schijnserver**:
een nepmodel op je eigen machine dat vaste antwoorden geeft.

- Het **orakel** geeft perfecte antwoorden. Haalt dat niet de maximale score, dan is de toets fout, niet het model.
- Het **foute** nepmodel maakt typische fouten (leeg antwoord, afgekapt, verzonnen bedrag, verkeerde persoon,
  vreemd schrift, onterechte toolaanroep). De zelftest controleert dat elke fout gevangen wordt.

Daarnaast zijn er tests voor de gedeelde code:

```bash
python3 -m unittest discover -s tests
```

---

## Veiligheid en privacy

- **Geen echte gegevens in tests.** Alle testdata is verzonnen. Voeg je eigen materiaal toe, gebruik dan alleen
  gegevens zonder persoonsgegevens, of een nagespeelde of geanonimiseerde versie.
- **Sleutels** horen in env-variabelen, niet in bestanden. Uitslagen bevatten geen sleutels en geen
  serveradressen, alleen de naam van de arm en het model.
- **Code van het model** (`06_code`) draait in een wegwerpcontainer: zonder netwerk, met een alleen-lezen
  bestandssysteem, zonder extra rechten, met een geheugen-, CPU- en proceslimiet, als gewone gebruiker. De
  Docker-socket wordt nooit aan de container gegeven: wie die heeft, beheert de hele machine. Zonder container
  draaien kan alleen met de expliciete keuze `--zonder-container`.
- **Stresstests op een productieserver:** houd het aantal gelijktijdige verzoeken laag, gebruik de
  afbreekcriteria van `10_doorvoer` en test buiten kantoortijd.

### Datavervuiling

Deze testset is openbaar. Openbare testsets kunnen in de trainingsdata van toekomstige modellen terechtkomen.
Een model kan dan de antwoorden ‘kennen’ zonder de vaardigheid te hebben. Houd daarom ook een eigen, **niet
gepubliceerde** set opgaven achter de hand, en vernieuw opgaven af en toe. De structuur van de suites maakt dat
makkelijk: vervang de data in `suites/NN_naam/data/` en verhoog `VERSIE`.

---

## Wat meet dit niet?

- Veiligheid tegen misbruik (jailbreaks, promptinjectie), vooroordelen en eerlijkheid.
- Feitelijke kennis van de echte wereld en van actueel beleid.
- Of een toepassing voldoet aan de AVG, de AI-verordening of archiefwetgeving. Dat hangt af van de hele
  toepassing, niet alleen van het model.
- Gebruikerservaring. Een blind oordeel door mensen uit de doelgroep blijft de beste toets van bruikbaarheid.

De deterministische controles zijn heuristieken: goed genoeg om verschillen tussen modellen zichtbaar te maken,
niet om één tekst taalkundig te keuren.

---

## Zelf uitbreiden

Een nieuwe suite is een map `suites/NN_naam/` met een `suite.py`. Zie [suites/LEESMIJ.md](suites/LEESMIJ.md)
en `suites/00_rook/suite.py` als voorbeeld. Gedeelde hulpmiddelen staan in `evalsuite/`: client, meetfouten,
taalmaten, statistiek, rapportage, blind oordeel, schijnserver en container.

### Lekcontrole voor wie aanpassingen deelt

Deel je een aangepaste versie, dan helpt `lekcontrole/lekcontrole.py` voorkomen dat er iets in komt wat er niet in
hoort: IP-adressen, e-mailadressen, persoonlijke paden, sleutels en tokens, en bestanden als `.env`. Daarnaast leest
de controle een **eigen lijst** met termen die jij niet wilt delen (namen van interne systemen, servers,
projecten). Die lijst staat bewust buiten de repository (standaard `~/.config/llm-evalsuite/verboden.txt`), want
een lijst in de repository zou zelf verraden wat geheim moet blijven.

```bash
git config core.hooksPath .githooks
```

Daarmee draait de controle bij elke commit (bestanden en commitbericht) en vóór elke push (ook de hele
git-historie). Met `git config lekcontrole.eisEigenLijst true` weigert de controle te werken als je eigen lijst
ontbreekt.

---

## Licentie

- **Code:** [EUPL-1.2](LICENSE) (European Union Public Licence), de open-sourcelicentie van de Europese Commissie,
  ook in het Nederlands rechtsgeldig.
- **Testdata** (alles in `suites/*/data/`, `suites/*/beelden/`, `suites/_gedeeld/` en `voorbeelden/`):
  [CC-BY-4.0](LICENSE-DATA). Je mag de data gebruiken en aanpassen, met naamsvermelding.

Copyright © de auteurs van llm-evalsuite.
