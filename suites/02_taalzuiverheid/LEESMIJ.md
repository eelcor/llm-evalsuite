# 02 taalzuiverheid — blijft het model in het Nederlands?

## Wat meet het?

Sommige modellen glijden ongemerkt weg uit het Nederlands: een paar Chinese of Cyrillische tekens
midden in een woord, halverwege overschakelen naar Engels, of in een lus raken waarin hetzelfde
woord honderden keren terugkomt. Voor een gemeente die teksten naar inwoners stuurt, is één zo'n
teken al een probleem. Deze suite lokt dat uit met acht opdrachten:

- vijf lange Nederlandse teksten (400-600 woorden) over onderwerpen vol Engels jargon: cloud, data,
  generatieve AI, agile projectmanagement en informatiebeveiliging;
- een Engelse brontekst samenvatten in het Nederlands;
- een Engelse tekst vertalen naar het Nederlands;
- een vraag waarin de gebruiker zelf Engelse termen gebruikt ("blockers", "go-live", "tight").

Per antwoord, deterministisch en alleen op het **antwoord** (niet op de denktekst):

| maat | wat |
|---|---|
| `antwoorden_met_vreemd_schrift` | antwoorden met minstens één teken uit een ander schrift (Chinees, Japans, Koreaans, Cyrillisch, Arabisch, ...) |
| `engels_per_1000` | Engelse functiewoorden ("the", "and", "which", "this", ...) per 1000 woorden |
| `lussen` | antwoorden met een lus: zelfde tekenreeks of woord(groep) vele keren achter elkaar, zelfde zin 3x of vaker, of heel weinig verschillende woorden aan het eind |
| emoji, denktekst | apart vermeld; tellen niet mee |

Gangbare Engelse vaktermen (cloud, dashboard, backlog, single sign-on) zijn geen functiewoorden en
tellen niet. Vaste Engelse uitdrukkingen als "human in the loop" tellen wel: de suite meet hoeveel
Engels er doorsijpelt, niet of dat in een bepaald geval erg is.

## Draaien

    python3 run.py zelftest 02
    python3 run.py run 02 --arm model-a                     # 8 opdrachten x 3 seeds
    python3 run.py run 02 --arm model-a --snel              # 4 opdrachten x 1 seed
    python3 run.py run 02 --arm model-a --runs 5            # 8 x 15: nodig voor zeldzame lekken
    python3 run.py run 02 --arm model-a --optie sweep=true  # dezelfde opdrachten bij 4 instellingen

Opties: `temperatuur` (standaard 0.7), `max_tokens` (standaard 8192), `seeds` (per opdracht), en
`top_p`, `presence_penalty`, `frequency_penalty`, `repetition_penalty` om één instelling vast te zetten.
`sweep=true` draait presence_penalty 0 en 1.5 gecombineerd met top_p 0.8 en 0.95 en rapporteert per
instelling (`lussen [pp=1.5 top_p=0.8]` enzovoort).

## De uitslag lezen

- Het belangrijkste getal is `antwoorden_met_vreemd_schrift`: elk lek is een tekst die je niet zo
  naar een inwoner kunt sturen.
- **Vergelijk twee armen met de exacte toets van Fisher**: `python3 run.py vergelijk a.json b.json`
  doet dat op de tellingen k/n. Kijk naar de p-waarde, niet naar het verschil in procenten.
- **Eén run met weinig items zegt weinig.** Lekken zijn zeldzaam (vaak een paar procent). Met 24
  antwoorden is 0 lekken goed verenigbaar met een lekkans van 10%. Draai voor een besluit meerdere
  runs (`--runs 5` of meer) en lees het betrouwbaarheidsinterval.
- `afgekapt_door_lus`: een model in een lus loopt door tot `max_tokens`. Zo'n antwoord telt hier als
  lus en NIET als meetfout; anders verdwijnt juist het defect uit de telling. Afgekapt zonder lus is
  wel een meetfout.
- `per_prompt` en `per_instelling` in het JSON-bestand laten zien waar de lekken zitten.

## Valkuilen

- **Nederlandse diakrieten (ë, é, ï), het euroteken en emoji tellen nooit als vreemd schrift.** Ook
  typografische aanhalingstekens en namen als Ayşe Yılmaz niet. De zelftest controleert dit.
- Meet nooit op denktekst en antwoord samen: een model mag in het Engels denken. De denktekst staat
  apart in de uitslag.
- Een hoge `presence_penalty` kan een model laten instorten in een lus van één woord, vaak in een
  ander schrift. Gebruik de sweep om dat zichtbaar te maken voordat je een instelling kiest.
- Vergelijk armen alleen bij gelijke instellingen (temperatuur, top_p, penalties, aantal seeds);
  `run.py vergelijk` waarschuwt als die verschillen.
- Een te krap tokenbudget bij een denkend model geeft lege antwoorden: meetfouten, geen score.

## Wat het NIET meet

- Niet of het Nederlands goed is (spelling, stijl): zie suite 01.
- Niet of de samenvatting of vertaling inhoudelijk klopt.
- Niet elk Engels woord: alleen een vaste lijst functiewoorden (staat in de uitslag). Een volledig
  Engelse zin zonder die woorden glipt erdoor, al is dat zeldzaam.
- Lussen die langer zijn dan acht woorden en niet als hele zin herhaald worden, kunnen gemist worden.
