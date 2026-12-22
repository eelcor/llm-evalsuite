# Vergelijking: doorvoer

> VOORBEELD: gemaakt met de schijnserver van deze suite (een nepmodel met vaste antwoorden). Deze cijfers zeggen niets over een echt model; ze laten alleen zien hoe een uitslag eruitziet.

| maat | voorbeeldmodel-a | voorbeeldmodel-b | Δ (B−A) | p (Fisher) |
|---|---|---|---|---|
| doorvoer_c1_tok_s | 403 | 322 | -81.4 |  |
| doorvoer_c4_tok_s | 1.400 | 829 | -571 |  |
| ttft_p50_alleen_c1_s | 0.122 | 0.253 | +0.131 |  |
| decode_per_verzoek_alleen_c1_tok_s | 462 | 406 | -55.8 |  |
| ttft_p50_onder_last_c4_s | 0.136 | 0.313 | +0.177 |  |
| decode_per_verzoek_onder_last_c4_tok_s | 431 | 346 | -84.6 |  |
| prefill_2k_tok_s | 5.959 | 3.486 | -2.47e+03 |  |
| cv_doorvoer_c1 | 0.001 | 0 | -0.001 |  |
| cv_doorvoer_c4 | 0.001 | 0.065 | +0.064 |  |
| max_tokens_gehaald | 12/12 (100%, 95%-bi 76–100%) | 10/12 (83%, 95%-bi 55–95%) | -17 pp | 0.4783 |
| kv_piek_pct | 22 | 22 | +0 |  |
| wachtend_piek | 0 | 0 | +0 |  |
| decode_tijdens_prefill_verhouding | 1.02 | 0.054 | -0.966 |  |
| stress_afgebroken_bij_c | niet afgebroken | 6 |  |  |
| meetfouten | 0 | 0 | +0 |  |

Meetfouten (totaal): voorbeeldmodel-a 0, voorbeeldmodel-b 0

