# verslag — voorbeeldmodel-a (voorbeeldmodel-a)

> VOORBEELD: gemaakt met de schijnserver van deze suite (een nepmodel met vaste antwoorden). Deze cijfers zeggen niets over een echt model; ze laten alleen zien hoe een uitslag eruitziet.

Datum: voorbeeld (niet gedateerd)  
Instellingen: `{"temperature": 0.6, "top_p": 0.95, "max_tokens": 12000, "seed_basis": 4100, "runs": 3, "seeds": [4100, 4101, 4102], "casussen": ["marktplein"], "opdracht": "Hieronder staat het transcript van een werkoverleg. Het transcript is automatisch gemaakt met spraakherkenning.\n\nMaak een zakelijk verslag van deze vergadering met: de aanwezigen, per agendapunt de kern van de bespreking, de besluiten, en de actiepunten met wie en wanneer. Schrijf in het Nederlands."}`

## Samenvatting

| maat | waarde |
|---|---|
| kernfeiten_gedekt | 110/120 (92%, 95%-bi 85–95%) |
| lengte_woorden_gem | 1.067 |
| kernfeiten_per_100_woorden_gem | 3.44 |
| kernfeiten_per_run | [0.925, 0.9, 0.925] |
| besluiten_juist | 18/18 (100%, 95%-bi 82–100%) |
| actiepunten_juiste_eigenaar | 19/21 (90%, 95%-bi 71–97%) |
| actiepunten_eigenaar_per_run | [0.857, 1.0, 0.857] |
| actiepunten_juiste_termijn | 21/21 (100%, 95%-bi 84–100%) |
| toeschrijvingsfouten | 2 |
| niet_besluit_als_besluit | 0/3 (0%, 95%-bi 0–56%) |
| oude_waarde_als_eindwaarde | 0/3 (0%, 95%-bi 0–56%) |
| getallen_niet_in_transcript_gem | 1 |
| verhaspelingen_overgenomen_gem | 2.67 |
| vaste_onderdelen | 12/12 (100%, 95%-bi 76–100%) |
| aanwezigen_genoemd | 18/18 (100%, 95%-bi 82–100%) |
| afwezige_als_aanwezig | 0/3 (0%, 95%-bi 0–56%) |
| sprekerlabels_gem | 0 |
| engelse_woorden_gem | 0 |
| vreemd_schrift_gem | 0 |
| procestekst_gem | 0.333 |
| gem_zinslengte_ter_info | 16.7 |
| letterlijk_uit_transcript_ter_info | 0.014 |
| runs_geldig | 3/3 (100%, 95%-bi 44–100%) |

## Meetfouten (tellen niet als score)

| soort | aantal |
|---|---|
| totaal | 0 |

## Opmerkingen

- Een feitentelling beloont lengte: lees kernfeiten_gedekt altijd samen met lengte_woorden_gem en kernfeiten_per_100_woorden_gem, en laat juistheid en toeschrijving blind beoordelen (run.py blind maak).
- Casussen: marktplein. Eén vergadering is één casus; test voor een besluit meerdere vergaderingen (zie LEESMIJ.md, eigen casus toevoegen).
- marktplein: 717 eigen zinsdelen van 4 woorden staan in alle 3 verslagen (bijv. 'projectoverleg herinrichting marktplein gehouden'). Veel = weinig variatie tussen runs.

