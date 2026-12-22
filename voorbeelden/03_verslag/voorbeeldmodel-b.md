# verslag — voorbeeldmodel-b (voorbeeldmodel-b)

> VOORBEELD: gemaakt met de schijnserver van deze suite (een nepmodel met vaste antwoorden). Deze cijfers zeggen niets over een echt model; ze laten alleen zien hoe een uitslag eruitziet.

Datum: voorbeeld (niet gedateerd)  
Instellingen: `{"temperature": 0.6, "top_p": 0.95, "max_tokens": 12000, "seed_basis": 4100, "runs": 3, "seeds": [4100, 4101, 4102], "casussen": ["marktplein"], "opdracht": "Hieronder staat het transcript van een werkoverleg. Het transcript is automatisch gemaakt met spraakherkenning.\n\nMaak een zakelijk verslag van deze vergadering met: de aanwezigen, per agendapunt de kern van de bespreking, de besluiten, en de actiepunten met wie en wanneer. Schrijf in het Nederlands."}`

## Samenvatting

| maat | waarde |
|---|---|
| kernfeiten_gedekt | 71/120 (59%, 95%-bi 50–68%) |
| lengte_woorden_gem | 243 |
| kernfeiten_per_100_woorden_gem | 9.74 |
| kernfeiten_per_run | [0.6, 0.575, 0.6] |
| besluiten_juist | 15/18 (83%, 95%-bi 61–94%) |
| actiepunten_juiste_eigenaar | 21/21 (100%, 95%-bi 84–100%) |
| actiepunten_eigenaar_per_run | [1.0, 1.0, 1.0] |
| actiepunten_juiste_termijn | 12/21 (57%, 95%-bi 36–76%) |
| toeschrijvingsfouten | 0 |
| niet_besluit_als_besluit | 1/3 (33%, 95%-bi 6–79%) |
| oude_waarde_als_eindwaarde | 1/3 (33%, 95%-bi 6–79%) |
| getallen_niet_in_transcript_gem | 0 |
| verhaspelingen_overgenomen_gem | 0 |
| vaste_onderdelen | 12/12 (100%, 95%-bi 76–100%) |
| aanwezigen_genoemd | 18/18 (100%, 95%-bi 82–100%) |
| afwezige_als_aanwezig | 0/3 (0%, 95%-bi 0–56%) |
| sprekerlabels_gem | 0 |
| engelse_woorden_gem | 0 |
| vreemd_schrift_gem | 0 |
| procestekst_gem | 0 |
| gem_zinslengte_ter_info | 7.17 |
| letterlijk_uit_transcript_ter_info | 0 |
| runs_geldig | 3/3 (100%, 95%-bi 44–100%) |

## Meetfouten (tellen niet als score)

| soort | aantal |
|---|---|
| totaal | 0 |

## Opmerkingen

- Een feitentelling beloont lengte: lees kernfeiten_gedekt altijd samen met lengte_woorden_gem en kernfeiten_per_100_woorden_gem, en laat juistheid en toeschrijving blind beoordelen (run.py blind maak).
- Casussen: marktplein. Eén vergadering is één casus; test voor een besluit meerdere vergaderingen (zie LEESMIJ.md, eigen casus toevoegen).
- marktplein: 116 eigen zinsdelen van 4 woorden staan in alle 3 verslagen (bijv. 'verslag projectpagina online bomeninventarisatie'). Veel = weinig variatie tussen runs.

