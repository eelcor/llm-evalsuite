# doorvoer — voorbeeldmodel-a (voorbeeldmodel-a)

> VOORBEELD: gemaakt met de schijnserver van deze suite (een nepmodel met vaste antwoorden). Deze cijfers zeggen niets over een echt model; ze laten alleen zien hoe een uitslag eruitziet.

Datum: voorbeeld (niet gedateerd)  
Instellingen: `{"temperature": 0.7, "max_tokens": 400, "stream": true, "ignore_eos": false, "niveaus": [1, 4], "max_gelijktijdig": 32, "runs_per_niveau": 2, "golven": 1, "min_verzoeken": 2, "opwarmen": 1, "prompts": 18, "prefill_lengtes": [2000], "onderdelen": ["decode", "prefill", "verdringing", "stress"]}`

## Samenvatting

| maat | waarde |
|---|---|
| doorvoer_c1_tok_s | 403 |
| doorvoer_c4_tok_s | 1.400 |
| ttft_p50_alleen_c1_s | 0.122 |
| decode_per_verzoek_alleen_c1_tok_s | 462 |
| ttft_p50_onder_last_c4_s | 0.136 |
| decode_per_verzoek_onder_last_c4_tok_s | 431 |
| prefill_2k_tok_s | 5.959 |
| cv_doorvoer_c1 | 0.001 |
| cv_doorvoer_c4 | 0.001 |
| max_tokens_gehaald | 12/12 (100%, 95%-bi 76–100%) |
| kv_piek_pct | 22 |
| wachtend_piek | 0 |
| decode_tijdens_prefill_verhouding | 1.02 |
| stress_afgebroken_bij_c | niet afgebroken |
| meetfouten | 0 |

## Meetfouten (tellen niet als score)

| soort | aantal |
|---|---|
| totaal | 0 |

