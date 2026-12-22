# Vergelijking: reasoning

> VOORBEELD: gemaakt met de schijnserver van deze suite (een nepmodel met vaste antwoorden). Deze cijfers zeggen niets over een echt model; ze laten alleen zien hoe een uitslag eruitziet.

| maat | voorbeeldmodel-a | voorbeeldmodel-b | Δ (B−A) | p (Fisher) |
|---|---|---|---|---|
| juistheid_uit | 1/3 (33%, 95%-bi 6–79%) | 3/3 (100%, 95%-bi 44–100%) | +67 pp | 0.4 |
| juistheid_low | 2/3 (67%, 95%-bi 21–94%) | 2/3 (67%, 95%-bi 21–94%) | +0 pp | 1.0 |
| juistheid_medium | 3/3 (100%, 95%-bi 44–100%) | 3/3 (100%, 95%-bi 44–100%) | +0 pp | 1.0 |
| juistheid_high | 3/3 (100%, 95%-bi 44–100%) | niet ondersteund (HTTP 400) |  |  |
| meetfouten_uit | 0 | 0 | +0 |  |
| meetfouten_low | 0 | 0 | +0 |  |
| meetfouten_medium | 0 | 0 | +0 |  |
| meetfouten_high | 0 | — |  |  |
| denktokens_mediaan_uit | 0 | 700 | +700 |  |
| denktokens_mediaan_low | 450 | 350 | -100 |  |
| denktokens_mediaan_medium | 1200 | 1000 | -200 |  |
| denktokens_mediaan_high | 3100 | — |  |  |
| latency_mediaan_s_uit | 0.007 | 0.241 | +0.234 |  |
| latency_mediaan_s_low | 0.157 | 0.123 | -0.034 |  |
| latency_mediaan_s_medium | 0.408 | 0.34 | -0.068 |  |
| latency_mediaan_s_high | 1.04 | — |  |  |
| denktokens_bron | gemeten (usage.reasoning_tokens) | schatting (tekens/4) |  |  |
| laagste_stand_gelijk_aan_beste | medium | uit |  |  |
| krap_budget_leeg_demonstratie | 3/3 (100%, 95%-bi 44–100%) | 3/3 (100%, 95%-bi 44–100%) | +0 pp | 1.0 |

Meetfouten (totaal): voorbeeldmodel-a 0, voorbeeldmodel-b 0

