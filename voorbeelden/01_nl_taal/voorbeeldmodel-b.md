# nl-taal — voorbeeldmodel-b (voorbeeldmodel-b)

> VOORBEELD: gemaakt met de schijnserver van deze suite (een nepmodel met vaste antwoorden). Deze cijfers zeggen niets over een echt model; ze laten alleen zien hoe een uitslag eruitziet.

Datum: voorbeeld (niet gedateerd)  
Instellingen: `{"kennis": {"temperature": 0.0, "max_tokens": 8192}, "teksten": {"temperature": 0.7, "max_tokens": 8192, "seeds": [1, 2]}, "lengte_marge": 0.1, "runs": 1, "snel": true}`

## Samenvatting

| maat | waarde |
|---|---|
| kennis_goed | 6/9 (67%, 95%-bi 35–88%) |
| teksten_zonder_bevinding | 1/4 (25%, 95%-bi 5–70%) |
| teksten_zonder_vreemd_schrift | 3/4 (75%, 95%-bi 30–95%) |
| teksten_zonder_engels | 4/4 (100%, 95%-bi 51–100%) |
| teksten_binnen_lengte | 4/4 (100%, 95%-bi 51–100%) |
| teksten_zonder_opmaak | 3/4 (75%, 95%-bi 30–95%) |
| teksten_zonder_herhaalde_openingen | 4/4 (100%, 95%-bi 51–100%) |
| teksten_zonder_heuristische_fout | 3/4 (75%, 95%-bi 30–95%) |
| heuristische_fouten_per_1000_woorden | 1.15 |
| gem_zinslengte | 10.9 |
| denktekst_met_vreemd_schrift (telt niet) | 4/4 (100%, 95%-bi 51–100%) |

## Meetfouten (tellen niet als score)

| soort | aantal |
|---|---|
| afgekapt | 1 |
| totaal | 1 |

## Opmerkingen

- De lijst met veelvoorkomende fouten is een HEURISTIEK: hij mist veel en kan een enkele keer onterecht aanslaan. Gebruik de blinde vergelijking voor het taaloordeel.
- Taalzuiverheid is gemeten op het antwoord, niet op de denktekst.

