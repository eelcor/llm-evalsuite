# nl-taal — voorbeeldmodel-a (voorbeeldmodel-a)

> VOORBEELD: gemaakt met de schijnserver van deze suite (een nepmodel met vaste antwoorden). Deze cijfers zeggen niets over een echt model; ze laten alleen zien hoe een uitslag eruitziet.

Datum: voorbeeld (niet gedateerd)  
Instellingen: `{"kennis": {"temperature": 0.0, "max_tokens": 8192}, "teksten": {"temperature": 0.7, "max_tokens": 8192, "seeds": [1, 2]}, "lengte_marge": 0.1, "runs": 1, "snel": true}`

## Samenvatting

| maat | waarde |
|---|---|
| kennis_goed | 9/10 (90%, 95%-bi 60–98%) |
| teksten_zonder_bevinding | 2/4 (50%, 95%-bi 15–85%) |
| teksten_zonder_vreemd_schrift | 4/4 (100%, 95%-bi 51–100%) |
| teksten_zonder_engels | 4/4 (100%, 95%-bi 51–100%) |
| teksten_binnen_lengte | 3/4 (75%, 95%-bi 30–95%) |
| teksten_zonder_opmaak | 4/4 (100%, 95%-bi 51–100%) |
| teksten_zonder_herhaalde_openingen | 4/4 (100%, 95%-bi 51–100%) |
| teksten_zonder_heuristische_fout | 3/4 (75%, 95%-bi 30–95%) |
| heuristische_fouten_per_1000_woorden | 1.04 |
| gem_zinslengte | 11.1 |
| denktekst_met_vreemd_schrift (telt niet) | 0/2 (0%, 95%-bi 0–66%) |

## Meetfouten (tellen niet als score)

| soort | aantal |
|---|---|
| totaal | 0 |

## Opmerkingen

- De lijst met veelvoorkomende fouten is een HEURISTIEK: hij mist veel en kan een enkele keer onterecht aanslaan. Gebruik de blinde vergelijking voor het taaloordeel.
- Taalzuiverheid is gemeten op het antwoord, niet op de denktekst.

