# doorvoer — voorbeeldmodel-b (voorbeeldmodel-b)

> VOORBEELD: gemaakt met de schijnserver van deze suite (een nepmodel met vaste antwoorden). Deze cijfers zeggen niets over een echt model; ze laten alleen zien hoe een uitslag eruitziet.

Datum: voorbeeld (niet gedateerd)  
Instellingen: `{"temperature": 0.7, "max_tokens": 400, "stream": true, "ignore_eos": false, "niveaus": [1, 4], "max_gelijktijdig": 32, "runs_per_niveau": 2, "golven": 1, "min_verzoeken": 2, "opwarmen": 1, "prompts": 18, "prefill_lengtes": [2000], "onderdelen": ["decode", "prefill", "verdringing", "stress"]}`

## Samenvatting

| maat | waarde |
|---|---|
| doorvoer_c1_tok_s | 322 |
| doorvoer_c4_tok_s | 829 |
| ttft_p50_alleen_c1_s | 0.253 |
| decode_per_verzoek_alleen_c1_tok_s | 406 |
| ttft_p50_onder_last_c4_s | 0.313 |
| decode_per_verzoek_onder_last_c4_tok_s | 346 |
| prefill_2k_tok_s | 3.486 |
| cv_doorvoer_c1 | 0 |
| cv_doorvoer_c4 | 0.065 |
| max_tokens_gehaald | 10/12 (83%, 95%-bi 55–95%) |
| kv_piek_pct | 22 |
| wachtend_piek | 0 |
| decode_tijdens_prefill_verhouding | 0.054 |
| stress_afgebroken_bij_c | 6 |
| meetfouten | 0 |

## Meetfouten (tellen niet als score)

| soort | aantal |
|---|---|
| totaal | 0 |

## Opmerkingen

- Stresstest afgebroken bij 6 gelijktijdige verzoeken: serverfout (HTTP 5xx of verbroken verbinding).

