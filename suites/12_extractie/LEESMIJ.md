# 12 Extractie

Meet hoe goed een model **entiteiten en relaties uit beleidsteksten haalt en als JSON teruggeeft**.
Dat zegt iets over de geschiktheid voor gestructureerde extractie: velden uit notities, besluiten of
brieven halen en in een vaste vorm aanleveren aan een ander systeem.

## Wat het meet

Vijf fictieve beleidsnotities van Voorbeeldstad (`data/notities/`, 400-900 woorden): een
subsidieregeling, een samenwerkingsconvenant, een uitvoeringsprogramma, een reorganisatie en een
gebiedsontwikkeling. Daarin staan personen met een functie, organisaties, regelingen, locaties, projecten
en bedragen, met naamvarianten zoals afkortingen ("ODMP") en verwijzingen ("de woningcorporatie").

Het model krijgt per notitie een vaste prompt met vaste typen (persoon, organisatie, regeling, locatie,
project) en vaste predicaten (financiert, voert_uit, valt_onder, is_verantwoordelijk_voor,
werkt_samen_met, ligt_in, vervangt) en geeft een JSON-object terug. De suite vergelijkt dat met de
gouden lijst in `data/gouden.json` (81 entiteiten, 72 relaties).

| maat | betekenis |
|---|---|
| `f1_gemiddeld` | belangrijkste maat: per notitie het gemiddelde van F1-entiteiten en F1-relaties, gemiddeld over de notities |
| `geldige_json` | aandeel antwoorden dat een geldig JSON-object is. Ongeldig = 0 voor die notitie, en apart geteld (geen meetfout) |
| `entiteit_recall` / `entiteit_precisie` | herkend op naam of alias, na normalisatie (hoofdletters, accenten, lidwoord, haakjes, functie voor de naam) |
| `entiteit_precisie_mild` | precisie waarbij een extra entiteit die wel in de tekst staat niet als fout telt |
| `type_correct` | van de herkende entiteiten: aandeel met het juiste type |
| `verzonnen_entiteiten` | namen die nergens in de brontekst voorkomen |
| `extra_entiteiten_in_bron` | namen die wel in de tekst staan maar niet in de gouden lijst |
| `dubbele_entiteiten` | een tweede naam voor een al genoemde entiteit (bijv. "Thuisgoed" naast "de woningcorporatie") |
| `relatie_recall` / `relatie_precisie` | subject, predicaat en object via aliassen; de richting telt, behalve bij werkt_samen_met |
| `predicaat_buiten_lijst` | relaties met een predicaat dat niet in de vaste lijst staat (telt als fout) |

## Draaien

    python3 run.py zelftest 12
    python3 run.py run 12 --arm NAAM [--runs 3]
    python3 run.py run 12 --arm NAAM --optie json_modus=false      # zonder response_format

`--snel` draait altijd precies een run over de vijf notities.

Standaard vraagt de suite `response_format: {"type": "json_object"}`, met `temperature` 0 en
`max_tokens` 4096 (instelbaar met `--optie`). Met `json_modus=false` vraagt de suite het alleen in de
prompt en haalt de JSON ook uit een codeblok of tussen de eerste `{` en de laatste `}`. In JSON-modus
moet het antwoord zelf geldige JSON zijn; een codeblok telt dan als ongeldig.

## Uitslag lezen

- Kijk eerst naar `geldige_json` en de meetfouten: veel ongeldige JSON of afgekapte antwoorden betekent
  dat de F1 vooral de vorm meet, niet de extractie.
- Lees recall en precisie naast elkaar. Hoge recall met lage precisie: het model neemt te veel op (kijk
  of dat `extra` of `verzonnen` is). Lage recall: het model mist entiteiten of relaties (zie `gemist` per
  item).
- `verzonnen_entiteiten` is de zwaarste fout: een naam die niet in de tekst staat.

## Valkuilen

- **Een gouden lijst is zelf een keuze.** Waar de tekst een relatie alleen impliceert (bijvoorbeeld
  dat iedereen in een convenant met iedereen samenwerkt), staat die bewust niet in de lijst. Reken een
  redelijk extra item niet te hard aan: lees precisie met verstand, en gebruik `entiteit_precisie_mild`
  en de lijsten `extra_in_bron` en `gemist` in de items.
- **Aliassen.** Herkenning loopt via de aliassen in de gouden lijst. Een schrijfwijze die daar niet
  in staat en ook niet letterlijk in de tekst voorkomt, telt als verzonnen. Kijk bij een opvallende
  telling naar de namen zelf.
- **Richting.** "Het waterschap financiert de regeling" is iets anders dan andersom; alleen
  werkt_samen_met is symmetrisch.
- **Grammatica bij json_schema.** Deze suite gebruikt `json_object` of geen modus. Een grammatica-engine
  die een `json_schema` afdwingt kan velden weglaten of een object onverwacht dichtzetten. Wie
  met een schema wil werken: toets dat eerst apart, zie suite 07 (tools en JSON).
- **Kleine aantallen.** Vijf notities per run; gebruik `--runs 3` of meer voor een vergelijking tussen
  armen, en vergelijk alleen armen met dezelfde instellingen.

## Wat het NIET meet

- Of het model de inhoud begrijpt of goed kan uitleggen; alleen of de gevraagde velden kloppen.
- Wat er daarna met de uitkomst gebeurt.
- Bedragen, datums en functies als losse velden; die staan in de tekst maar worden niet gescoord.
- Lange documenten, scans of tabellen.
