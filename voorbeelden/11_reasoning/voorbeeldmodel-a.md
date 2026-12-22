# reasoning — voorbeeldmodel-a (voorbeeldmodel-a)

> VOORBEELD: gemaakt met de schijnserver van deze suite (een nepmodel met vaste antwoorden). Deze cijfers zeggen niets over een echt model; ze laten alleen zien hoe een uitslag eruitziet.

Datum: voorbeeld (niet gedateerd)  
Instellingen: `{"temperature": 0.6, "max_tokens": 16000, "standen": {"uit": {"chat_template_kwargs": {"enable_thinking": false}}, "low": {"reasoning_effort": "low"}, "medium": {"reasoning_effort": "medium"}, "high": {"reasoning_effort": "high"}}, "krap_budget": 512, "krap_stand": "high", "taken": 3, "runs": 1, "snel": true}`

## Samenvatting

| maat | waarde |
|---|---|
| juistheid_uit | 1/3 (33%, 95%-bi 6–79%) |
| juistheid_low | 2/3 (67%, 95%-bi 21–94%) |
| juistheid_medium | 3/3 (100%, 95%-bi 44–100%) |
| juistheid_high | 3/3 (100%, 95%-bi 44–100%) |
| meetfouten_uit | 0 |
| meetfouten_low | 0 |
| meetfouten_medium | 0 |
| meetfouten_high | 0 |
| denktokens_mediaan_uit | 0 |
| denktokens_mediaan_low | 450 |
| denktokens_mediaan_medium | 1200 |
| denktokens_mediaan_high | 3100 |
| latency_mediaan_s_uit | 0.007 |
| latency_mediaan_s_low | 0.157 |
| latency_mediaan_s_medium | 0.408 |
| latency_mediaan_s_high | 1.04 |
| denktokens_bron | gemeten (usage.reasoning_tokens) |
| laagste_stand_gelijk_aan_beste | medium |
| krap_budget_leeg_demonstratie | 3/3 (100%, 95%-bi 44–100%) |

## Meetfouten (tellen niet als score)

| soort | aantal |
|---|---|
| totaal | 0 |

## Opmerkingen

- laagste_stand_gelijk_aan_beste: de laagste stand met hetzelfde aandeel juist als de beste. Bij kleine aantallen zegt een gelijk aandeel weinig; kijk naar de intervallen en herhaal met --runs.
- Demonstratie (geen score): stand 'high' met max_tokens 512 gaf 3 van 3 keer een leeg antwoord. Een krap budget meet de opstelling, niet het model.

## Per denkstand

| stand | status | juist | formaat gevolgd | meetfouten | leeg na denken | afgekapt | denktokens (mediaan) | bron denktokens | uitvoertokens (mediaan) | tijd s (mediaan) |
|---|---|---|---|---|---|---|---|---|---|---|
| uit | ok | 1/3 | 3/3 | 0 | 0 | 0 | 0 | gemeten (usage.reasoning_tokens) | 13 | 0.007 |
| low | ok | 2/3 | 3/3 | 0 | 0 | 0 | 450 | gemeten (usage.reasoning_tokens) | 463 | 0.157 |
| medium | ok | 3/3 | 3/3 | 0 | 0 | 0 | 1200 | gemeten (usage.reasoning_tokens) | 1213 | 0.408 |
| high | ok | 3/3 | 3/3 | 0 | 0 | 0 | 3100 | gemeten (usage.reasoning_tokens) | 3113 | 1.041 |
| demonstratie: high met max_tokens 512 | demonstratie | — | — | 3 | 3 | 3 | 512 | gemeten (usage.reasoning_tokens) | 512 | 0.174 |

### uit

| taak | run | juist | eindantwoord | verwacht | finish | meetfout | denktokens | uitvoertokens | tijd s |
|---|---|---|---|---|---|---|---|---|---|
| logisch | 1 | ja | Lotte | Lotte | stop | — | 0 | 13 | 0.007 |
| datum | 1 | nee | 1 januari 2028 | 2028-01-03 | stop | — | 0 | 14 | 0.007 |
| strikvraag | 1 | nee | 10 | 5 | stop | — | 0 | 11 | 0.006 |

### low

| taak | run | juist | eindantwoord | verwacht | finish | meetfout | denktokens | uitvoertokens | tijd s |
|---|---|---|---|---|---|---|---|---|---|
| logisch | 1 | ja | Lotte | Lotte | stop | — | 450 | 463 | 0.156 |
| datum | 1 | nee | 1 januari 2028 | 2028-01-03 | stop | — | 450 | 464 | 0.158 |
| strikvraag | 1 | ja | 5 euro | 5 | stop | — | 450 | 462 | 0.157 |

### medium

| taak | run | juist | eindantwoord | verwacht | finish | meetfout | denktokens | uitvoertokens | tijd s |
|---|---|---|---|---|---|---|---|---|---|
| logisch | 1 | ja | Lotte | Lotte | stop | — | 1200 | 1213 | 0.407 |
| datum | 1 | ja | maandag 3 januari 2028 | 2028-01-03 | stop | — | 1200 | 1216 | 0.409 |
| strikvraag | 1 | ja | 5 euro | 5 | stop | — | 1200 | 1212 | 0.408 |

### high

| taak | run | juist | eindantwoord | verwacht | finish | meetfout | denktokens | uitvoertokens | tijd s |
|---|---|---|---|---|---|---|---|---|---|
| logisch | 1 | ja | Lotte | Lotte | stop | — | 3100 | 3113 | 1.04 |
| datum | 1 | ja | maandag 3 januari 2028 | 2028-01-03 | stop | — | 3100 | 3116 | 1.042 |
| strikvraag | 1 | ja | 5 euro | 5 | stop | — | 3100 | 3112 | 1.041 |

### demonstratie: high met max_tokens 512

| taak | run | juist | eindantwoord | verwacht | finish | meetfout | denktokens | uitvoertokens | tijd s |
|---|---|---|---|---|---|---|---|---|---|
| logisch | 1 | — | — | Lotte | length | afgekapt | 512 | 512 | 0.174 |
| datum | 1 | — | — | 2028-01-03 | length | afgekapt | 512 | 512 | 0.174 |
| strikvraag | 1 | — | — | 5 | length | afgekapt | 512 | 512 | 0.174 |

