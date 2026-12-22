# lange-context — voorbeeldmodel-b (voorbeeldmodel-b)

> VOORBEELD: gemaakt met de schijnserver van deze suite (een nepmodel met vaste antwoorden). Deze cijfers zeggen niets over een echt model; ze laten alleen zien hoe een uitslag eruitziet.

Datum: voorbeeld (niet gedateerd)  
Instellingen: `{"temperature": 0, "max_tokens": 200, "denken_uit": {"chat_template_kwargs": {"enable_thinking": false}}, "lengtes": [4000, 16000], "dieptes": [10, 50, 90], "varianten": ["enkel", "twee", "afleider"], "marge_dekking": 0.1, "seed_hooiberg": 2027, "seed_naalden": 0}`

## Samenvatting

| maat | waarde |
|---|---|
| geslaagd | 14/18 (78%, 95%-bi 55–91%) |
| geslaagd_4k | 9/9 (100%, 95%-bi 70–100%) |
| geslaagd_16k | 5/9 (56%, 95%-bi 27–81%) |
| geslaagd_diepte_10pct | 5/6 (83%, 95%-bi 44–97%) |
| geslaagd_diepte_50pct | 4/6 (67%, 95%-bi 30–90%) |
| geslaagd_diepte_90pct | 5/6 (83%, 95%-bi 44–97%) |
| geslaagd_enkel | 5/6 (83%, 95%-bi 44–97%) |
| geslaagd_twee | 6/6 (100%, 95%-bi 61–100%) |
| geslaagd_afleider | 3/6 (50%, 95%-bi 19–81%) |
| langste_lengte_100pct | 4000 |
| afleider_gekozen | 3 |
| dekking_binnen_10pct | 18/18 (100%, 95%-bi 82–100%) |
| tijd_totaal_s | 6.4 |
| tijd_per_verzoek_16k_s | 0.562 |

## Meetfouten (tellen niet als score)

| soort | aantal |
|---|---|
| totaal | 0 |

