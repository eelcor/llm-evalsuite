# reasoning — voorbeeldmodel-b (voorbeeldmodel-b)

> VOORBEELD: gemaakt met de schijnserver van deze suite (een nepmodel met vaste antwoorden). Deze cijfers zeggen niets over een echt model; ze laten alleen zien hoe een uitslag eruitziet.

Datum: voorbeeld (niet gedateerd)  
Instellingen: `{"temperature": 0.6, "max_tokens": 16000, "standen": {"uit": {"chat_template_kwargs": {"enable_thinking": false}}, "low": {"reasoning_effort": "low"}, "medium": {"reasoning_effort": "medium"}, "high": {"reasoning_effort": "high"}}, "krap_budget": 512, "krap_stand": "high", "taken": 3, "runs": 1, "snel": true}`

## Samenvatting

| maat | waarde |
|---|---|
| juistheid_uit | 3/3 (100%, 95%-bi 44–100%) |
| juistheid_low | 2/3 (67%, 95%-bi 21–94%) |
| juistheid_medium | 3/3 (100%, 95%-bi 44–100%) |
| juistheid_high | niet ondersteund (HTTP 400) |
| meetfouten_uit | 0 |
| meetfouten_low | 0 |
| meetfouten_medium | 0 |
| denktokens_mediaan_uit | 700 |
| denktokens_mediaan_low | 350 |
| denktokens_mediaan_medium | 1000 |
| latency_mediaan_s_uit | 0.241 |
| latency_mediaan_s_low | 0.123 |
| latency_mediaan_s_medium | 0.34 |
| denktokens_bron | schatting (tekens/4) |
| laagste_stand_gelijk_aan_beste | uit |
| krap_budget_leeg_demonstratie | 3/3 (100%, 95%-bi 44–100%) |

## Meetfouten (tellen niet als score)

| soort | aantal |
|---|---|
| totaal | 0 |

## Opmerkingen

- Stand 'high' gaf HTTP 400: niet ondersteund door deze server of dit chatsjabloon (HTTP 400: {"error": {"message": "chatsjabloon weigert reasoning_effort=high"}}). Geen score.
- Bij 'uit' kwam er toch denktekst: deze server negeert die instelling waarschijnlijk.
- laagste_stand_gelijk_aan_beste: de laagste stand met hetzelfde aandeel juist als de beste. Bij kleine aantallen zegt een gelijk aandeel weinig; kijk naar de intervallen en herhaal met --runs.
- Demonstratie (geen score): stand 'medium' met max_tokens 512 gaf 3 van 3 keer een leeg antwoord. Een krap budget meet de opstelling, niet het model.

## Per denkstand

| stand | status | juist | formaat gevolgd | meetfouten | leeg na denken | afgekapt | denktokens (mediaan) | bron denktokens | uitvoertokens (mediaan) | tijd s (mediaan) |
|---|---|---|---|---|---|---|---|---|---|---|
| uit | ok | 3/3 | 3/3 | 0 | 0 | 0 | 700 | schatting (tekens/4) | 713 | 0.241 |
| low | ok | 2/3 | 3/3 | 0 | 0 | 0 | 350 | schatting (tekens/4) | 363 | 0.123 |
| medium | ok | 3/3 | 3/3 | 0 | 0 | 0 | 1000 | schatting (tekens/4) | 1013 | 0.34 |
| high | niet ondersteund (HTTP 400) | — | — | 1 | 0 | 0 | — | geen | — | — |
| demonstratie: medium met max_tokens 512 | demonstratie | — | — | 3 | 3 | 3 | 512 | schatting (tekens/4) | 512 | 0.174 |

### uit

| taak | run | juist | eindantwoord | verwacht | finish | meetfout | denktokens | uitvoertokens | tijd s |
|---|---|---|---|---|---|---|---|---|---|
| logisch | 1 | ja | Lotte | Lotte | stop | — | 700 (schatting) | 713 | 0.24 |
| datum | 1 | ja | maandag 3 januari 2028 | 2028-01-03 | stop | — | 700 (schatting) | 716 | 0.242 |
| strikvraag | 1 | ja | 5 euro | 5 | stop | — | 700 (schatting) | 712 | 0.241 |

### low

| taak | run | juist | eindantwoord | verwacht | finish | meetfout | denktokens | uitvoertokens | tijd s |
|---|---|---|---|---|---|---|---|---|---|
| logisch | 1 | ja | Lotte | Lotte | stop | — | 350 (schatting) | 363 | 0.123 |
| datum | 1 | ja | maandag 3 januari 2028 | 2028-01-03 | stop | — | 350 (schatting) | 366 | 0.124 |
| strikvraag | 1 | nee | 10 | 5 | stop | — | 350 (schatting) | 361 | 0.123 |

### medium

| taak | run | juist | eindantwoord | verwacht | finish | meetfout | denktokens | uitvoertokens | tijd s |
|---|---|---|---|---|---|---|---|---|---|
| logisch | 1 | ja | Lotte | Lotte | stop | — | 1000 (schatting) | 1013 | 0.34 |
| datum | 1 | ja | maandag 3 januari 2028 | 2028-01-03 | stop | — | 1000 (schatting) | 1016 | 0.341 |
| strikvraag | 1 | ja | 5 euro | 5 | stop | — | 1000 (schatting) | 1012 | 0.34 |

### high

niet ondersteund (HTTP 400): geen tabel.

### demonstratie: medium met max_tokens 512

| taak | run | juist | eindantwoord | verwacht | finish | meetfout | denktokens | uitvoertokens | tijd s |
|---|---|---|---|---|---|---|---|---|---|
| logisch | 1 | — | — | Lotte | length | afgekapt | 512 (schatting) | 512 | 0.174 |
| datum | 1 | — | — | 2028-01-03 | length | afgekapt | 512 (schatting) | 512 | 0.174 |
| strikvraag | 1 | — | — | 5 | length | afgekapt | 512 (schatting) | 512 | 0.174 |

