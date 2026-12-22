# 04 b1 — ambtelijke brieven herschrijven naar taalniveau B1

## Wat meet het?

Kan een model een ambtelijke brief herschrijven naar eenvoudig Nederlands (taalniveau B1) zonder
dat er feiten verloren gaan of bijkomen? De suite gebruikt zes verzonnen brieven van de gemeente
Voorbeeldstad (150-350 woorden): wijziging afvalinzameling, besluit op een subsidieaanvraag,
uitnodiging informatieavond, parkeervergunning, tegemoetkoming energiekosten en aankondiging van
werkzaamheden. Elke brief heeft 10 tot 14 kernfeiten: bedragen, data, tijden, termijnen, adressen,
fictieve telefoonnummers en aantallen.

Het model krijgt één eenvoudige instructie ("Herschrijf deze tekst in eenvoudig Nederlands op
taalniveau B1. Alle feiten moeten blijven kloppen.") en precies één aanroep per brief per run. Zo
meet je wat het model zelf in één keer doet.

| onderdeel | eis |
|---|---|
| gemiddelde zinslengte | hoogstens 12 woorden |
| langste zin | hoogstens 20 woorden |
| lijdende vorm | in hoogstens 10% van de zinnen |
| ambtelijke woorden | geen enkele uit een lijst van ruim 70 woorden en vormen (inzake, derhalve, teneinde, indien, middels, ten behoeve van, u dient, ...) |
| kernfeiten | alle kernfeiten staan er nog in |
| verzonnen getallen | geen getal (in cijfers) dat niet in de bron staat |

**Geslaagd** = de vier poortonderdelen + alle kernfeiten + geen verzonnen getallen. Per onderdeel
staat ook het slagingsaandeel in de uitslag, en de lengteverhouding tot de bron (ter informatie).

Wat telt als "hetzelfde feit" (bewuste keuzes): een datum telt bij dag + maand, in woorden
("15 maart") of in cijfers ("15-3", "15-03-2027"); het jaartal alleen als het bij het kernfeit
hoort. "19.30 uur", "19:30" en "19.30" zijn gelijk, "17 uur" telt voor "17.00". Een tijd in woorden
("half acht") telt alleen waar dat bij het feit staat. Aantallen mogen als cijfer of telwoord
("drie"). Telefoonnummers met of zonder spaties. Nummering van een lijst telt niet als verzonnen
getal. Een korte losse regel zonder punt (een kopje) telt als eigen zin.

## Draaien

    python3 run.py zelftest 04
    python3 run.py run 04 --arm model-a                 # 6 brieven
    python3 run.py run 04 --arm model-a --runs 5        # 6 brieven x 5 runs (seed per run)
    python3 run.py run 04 --arm model-a --snel          # 3 brieven

Opties: `temperatuur` (standaard 0.3), `max_tokens` (standaard 8192), `teksten=alle` (ook bij
`--snel`), en de grenzen `max_gem_zinslengte`, `max_langste_zin`, `max_lijdend_aandeel`. Blind laten
beoordelen op juistheid, begrijpelijkheid, toon en volledigheid: `python3 run.py blind maak a.json b.json`
(de beoordelaar krijgt de brontekst erbij).

## De uitslag lezen

- `geslaagd` staat bovenaan. Daaronder zie je per onderdeel waar het misgaat: vaak is het niet de
  zinslengte maar een vergeten termijn of een "indien" die blijft staan.
- `kernfeiten_behouden` telt over alle feiten samen; `kernfeiten_ontbreken` per item in het JSON-bestand
  noemt welke feiten weg zijn, `verzonnen_getallen` welke getallen erbij kwamen.
- Met zes brieven per run is het betrouwbaarheidsinterval breed. Draai voor een vergelijking
  meerdere runs en vergelijk met `python3 run.py vergelijk a.json b.json` (exacte toets van Fisher).
- Meetfouten (leeg, afgekapt, HTTP-fout) tellen niet mee in de score en staan apart.

## Valkuilen

- **De poort is een heuristiek.** De herkenning van de lijdende vorm mist gevallen ("er wordt
  gebeld" zonder voltooid deelwoord) en kan een enkele keer onterecht aanslaan. Korte zinnen maken een
  tekst niet vanzelf begrijpelijk, en een tekst met één lange zin kan prima leesbaar zijn.
- **Een oordeel door mensen uit de doelgroep blijft de echte toets.** Laat een selectie van de
  teksten lezen door inwoners voor wie B1 bedoeld is, of door een taalcoach.
- Zet de lijst met ambtelijke woorden niet in de prompt: dan meet je of het model een lijst kan
  ontwijken, niet of het eenvoudig schrijft.
- Een verzonnen feit in woorden ("vijf werkdagen" waar de bron niets zegt) wordt niet als verzonnen
  getal geteld; alleen getallen in cijfers. Een gewijzigd kernfeit wordt wel gevangen, omdat het
  oorspronkelijke feit dan ontbreekt.
- Een bedrag in woorden ("vijftig cent" voor € 0,50) telt alleen als die vorm bij het feit staat.
- Vergelijk armen bij gelijke temperatuur; de instellingen staan in de uitslag.

## Wat het NIET meet

- Niet of de tekst echt begrijpelijk is voor de doelgroep, of de toon goed is, of de volgorde
  logisch is: daarvoor is de blinde vergelijking en, beter nog, een leestest met mensen.
- Niet of feiten zonder getal kloppen (wie moet wat doen, welke voorwaarden gelden), behalve de
  tekstfeiten die in de lijst staan (adressen, dagen, kenmerk).
- Niet hoe het model presteert als onderdeel van een groter systeem: dit is één losse aanroep per brief.
