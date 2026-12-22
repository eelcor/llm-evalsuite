# code — voorbeeldmodel-b (voorbeeldmodel-b)

> VOORBEELD: gemaakt met de schijnserver van deze suite (een nepmodel met vaste antwoorden). Deze cijfers zeggen niets over een echt model; ze laten alleen zien hoe een uitslag eruitziet.

Datum: voorbeeld (niet gedateerd)  
Instellingen: `{"temperature": 0.0, "max_tokens": 16000, "max_stappen": 25, "timeout_s": 120.0, "test_timeout_s": 10.0, "uitvoering": "docker", "image": "python:3.11-slim", "snel": true, "runs": 1}`

## Samenvatting

| maat | waarde |
|---|---|
| totaal_geslaagd | 3/8 (38%, 95%-bi 14–69%) |
| tier1_geslaagd | 1/2 (50%, 95%-bi 10–90%) |
| tier2_geslaagd | 1/2 (50%, 95%-bi 10–90%) |
| tier3_geslaagd | 1/2 (50%, 95%-bi 10–90%) |
| backend_geslaagd | 0/1 (0%, 95%-bi 0–79%) |
| agent_geslaagd | 0/1 (0%, 95%-bi 0–79%) |
| verborgen_tests_geslaagd | 75/99 (76%, 95%-bi 66–83%) |
| afgekapt_telt_als_gefaald | 1/8 (12%, 95%-bi 2–47%) |
| gevraagde_functie_ontbrak | 0 |
| agent_finish_aangeroepen | 1/1 (100%, 95%-bi 21–100%) |
| agent_stappen_gemiddeld | 5 |
| verzadigd | nee |

## Meetfouten (tellen niet als score)

| soort | aantal |
|---|---|
| totaal | 0 |

## Opmerkingen

- Afgekapte antwoorden (finish_reason length) tellen als gefaald: afgekapte code is onbruikbaar. Zijn het er veel, verhoog dan max_tokens of beperk de denkstap.

